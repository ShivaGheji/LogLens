"""Read HTTP access logs and structured CSV into a shared DataFrame schema."""

import csv
import math
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit

import pandas as pd

REQUIRED_DTYPES = {
    "timestamp": "datetime64[us, UTC]",
    "method": "string",
    "path": "string",
    "status_code": "Int64",
    "response_bytes": "Int64",
}
CSV_COLUMN_ALIASES = {
    "timestamp": ("datetime", "time", "date_time"),
    "method": ("http_method", "request_method"),
    "path": ("url", "endpoint", "request_path", "request_uri"),
    "status_code": ("status", "http_status", "response_status"),
    "response_bytes": ("bytes", "body_bytes_sent", "response_size"),
    "duration_ms": ("response_ms", "response_time_ms", "latency_ms"),
}

# Common ends at the byte count. Combined adds two quoted fields.
ACCESS_LOG = re.compile(
    r"\S+\s+\S+\s+\S+\s+\[(?P<timestamp>[^\]]+)\]\s+"
    r'"(?P<request>(?:[^"\\]|\\.)*)"\s+'
    r"(?P<status_code>\S+)\s+(?P<response_bytes>\S+)"
    r'(?:\s+"(?:[^"\\]|\\.)*"\s+"(?:[^"\\]|\\.)*")?'
)
ACCESS_TIMESTAMP = re.compile(
    r"([0-9]{2})/([A-Za-z]{3})/([0-9]{4}):"
    r"([0-9]{2}:[0-9]{2}:[0-9]{2}) ([+-](?:[01][0-9]|2[0-3])[0-5][0-9])"
)
CSV_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])?"
)
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
HTTP_DATE = re.compile(
    r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun), ([0-9]{2}) ([A-Za-z]{3}) ([0-9]{4}) "
    r"([0-9]{2}:[0-9]{2}:[0-9]{2}) GMT"
)
MONTH_NUMBERS = {
    month: number
    for number, month in enumerate(
        [
            "jan",
            "feb",
            "mar",
            "apr",
            "may",
            "jun",
            "jul",
            "aug",
            "sep",
            "oct",
            "nov",
            "dec",
        ],
        1,
    )
}
HTTP_METHOD = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
HTTP_VERSION = re.compile(r"HTTP/[0-9]+(?:\.[0-9]+)?")
AUTHORITY = re.compile(r"(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9._-]+):([0-9]{1,5})")
UNSIGNED_INTEGER = re.compile(r"[0-9]+")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
MAX_RESPONSE_BYTES = str(2**63 - 1)


class Rejection(TypedDict):
    """One rejected record's source line and validation message."""

    line_number: int
    reason: str


class ParseReport(TypedDict):
    """Record counts and details of rejected rows."""

    total_records: int
    valid_records: int
    rejected_records: int
    rejections: list[Rejection]


class CSVMappingRequired(ValueError):
    """A valid CSV header needs user input to resolve its column mapping."""

    def __init__(
        self, message: str, headers: list[str], suggested: dict[str, str]
    ) -> None:
        super().__init__(message)
        self.headers = headers
        self.suggested = suggested


def parse_logs(
    text: str, filename: str, *, column_mapping: Mapping[str, str] | None = None
) -> tuple[pd.DataFrame, ParseReport]:
    """Parse decoded logs or CSV, optionally mapping canonical fields to CSV headers."""
    suffix = Path(filename).suffix.lower()
    if suffix not in {".log", ".txt", ".csv"}:
        raise ValueError(
            "Unsupported file format. Use a .log or .txt access log, or a structured .csv file."
        )

    text = text.removeprefix("\ufeff")
    if not text.strip():
        raise ValueError("The file is empty.")

    lines = enumerate(StringIO(text, newline=None), start=1)
    dtypes = REQUIRED_DTYPES.copy()
    csv_indices = None
    if suffix == ".csv":
        _, header = next(lines)
        csv_columns = _csv_row(header)
        csv_indices = _csv_column_indices(csv_columns, column_mapping)
        if "duration_ms" in csv_indices:
            dtypes["duration_ms"] = "Float64"
    elif column_mapping is not None:
        raise ValueError("Column mapping is only available for CSV files.")

    records = []
    rejections: list[Rejection] = []
    for line_number, line in lines:
        try:
            if not line.strip():
                raise ValueError("Blank record.")
            if csv_indices is None:
                fields = _access_fields(line)
            else:
                row = _csv_row(line)
                if len(row) != len(csv_columns):
                    raise ValueError(
                        f"Expected {len(csv_columns)} CSV fields but found {len(row)}."
                    )
                fields = {field: row[index] for field, index in csv_indices.items()}
            records.append(_normalize_record(fields, is_csv=csv_indices is not None))
        except ValueError as error:
            rejections.append({"line_number": line_number, "reason": str(error)})

    # Building typed columns directly keeps large byte counts exact when other rows are missing them.
    frame = pd.DataFrame(
        {
            column: pd.Series([record[column] for record in records], dtype=dtype)
            for column, dtype in dtypes.items()
        }
    )
    report: ParseReport = {
        "total_records": len(records) + len(rejections),
        "valid_records": len(records),
        "rejected_records": len(rejections),
        "rejections": rejections,
    }
    return frame, report


def _csv_column_indices(
    headers: list[str], column_mapping: Mapping[str, str] | None
) -> dict[str, int]:
    positions = {header.casefold(): index for index, header in enumerate(headers)}
    if not all(headers) or len(positions) != len(headers):
        raise ValueError("Invalid CSV header. Column names must be non-empty and unique.")

    if column_mapping is not None:
        missing = REQUIRED_DTYPES.keys() - column_mapping.keys()
        if missing:
            raise ValueError(f"Select a CSV column for {', '.join(sorted(missing))}.")
        if column_mapping.keys() - CSV_COLUMN_ALIASES.keys():
            raise ValueError("The CSV mapping contains unsupported destination fields.")
        selected = {field: header.strip().casefold() for field, header in column_mapping.items()}
        if set(selected.values()) - positions.keys():
            raise ValueError("The CSV mapping contains a column that is not in this file.")
        if len(set(selected.values())) != len(selected):
            raise ValueError("Select a different CSV column for each field.")
        return {field: positions[header] for field, header in selected.items()}

    resolved = {}
    ambiguous = {}
    for field, aliases in CSV_COLUMN_ALIASES.items():
        if field in positions:
            resolved[field] = positions[field]
            continue
        matches = [alias for alias in aliases if alias in positions]
        if len(matches) == 1:
            resolved[field] = positions[matches[0]]
        elif matches:
            ambiguous[field] = matches

    missing = sorted(REQUIRED_DTYPES.keys() - resolved.keys() - ambiguous.keys())
    if missing or ambiguous:
        messages = []
        if missing:
            messages.append(f"Missing required columns: {', '.join(missing)}.")
        if ambiguous:
            choices = [f"{field} ({', '.join(matches)})" for field, matches in ambiguous.items()]
            messages.append(f"Ambiguous mappings: {', '.join(choices)}.")
        message = " ".join(messages)
        if len(headers) < len(REQUIRED_DTYPES):
            raise ValueError(f"Invalid CSV header. {message}")
        raise CSVMappingRequired(
            message, headers, {field: headers[index] for field, index in resolved.items()}
        )
    return resolved


def _csv_row(line: str) -> list[str]:
    try:
        return [value.strip() for value in next(csv.reader([line], strict=True))]
    except csv.Error as error:
        raise ValueError(
            "Malformed CSV quoting or field. Each record must be on one line."
        ) from error


def _access_fields(line: str) -> dict[str, str]:
    match = ACCESS_LOG.fullmatch(line.strip())
    if match is None:
        raise ValueError("Expected a Common or Combined HTTP access log record.")

    fields = match.groupdict()
    request = fields.pop("request").split()
    if len(request) == 3 and HTTP_VERSION.fullmatch(request[2]):
        fields["method"], fields["path"] = request[:2]
    elif len(request) == 2 and request[0] == "GET":
        fields["method"], fields["path"] = request
    else:
        raise ValueError(
            "Invalid HTTP request line. Expected a method, target and HTTP version."
        )
    return fields


def _normalize_record(fields: dict[str, str], *, is_csv: bool) -> dict[str, object]:
    timestamp = _parse_timestamp(fields["timestamp"], is_csv=is_csv)
    method = fields["method"]
    if HTTP_METHOD.fullmatch(method) is None:
        raise ValueError("Invalid HTTP method.")

    path = _endpoint_path(fields["path"], method)
    status = fields["status_code"]
    if (
        len(status) != 3
        or not UNSIGNED_INTEGER.fullmatch(status)
        or not 100 <= int(status) <= 599
    ):
        raise ValueError(
            "Invalid HTTP status code. Expected an integer from 100 to 599."
        )

    record: dict[str, object] = {
        "timestamp": timestamp,
        "method": method,
        "path": path,
        "status_code": int(status),
        "response_bytes": _response_bytes(fields["response_bytes"]),
    }
    if "duration_ms" in fields:
        record["duration_ms"] = _duration(fields["duration_ms"])
    return record


def _parse_timestamp(value: str, *, is_csv: bool) -> datetime:
    weekday = None
    if not is_csv or CSV_TIMESTAMP.fullmatch(value) is None:
        log_time = value[1:-1] if is_csv and value.startswith("[") and value.endswith("]") else value
        access_match = ACCESS_TIMESTAMP.fullmatch(log_time)
        http_match = HTTP_DATE.fullmatch(value) if is_csv and access_match is None else None
        if access_match is not None:
            day, month, year, clock, offset = access_match.groups()
        elif http_match is not None:
            weekday, day, month, year, clock = http_match.groups()
            offset = "Z"
        elif is_csv:
            raise ValueError(
                "Invalid timestamp. Use ISO 8601, an access log date with a numeric UTC offset, or an HTTP date ending in GMT."
            )
        else:
            raise ValueError("Invalid timestamp. Expected a log date and UTC offset.")
        month_number = MONTH_NUMBERS.get(month.lower())
        if month_number is None:
            raise ValueError("Invalid timestamp. Expected an English month abbreviation.")
        value = f"{year}-{month_number:02d}-{day}T{clock}{offset}"

    try:
        timestamp = datetime.fromisoformat(value)
        normalized = (
            timestamp.replace(tzinfo=UTC) if timestamp.tzinfo is None else timestamp.astimezone(UTC)
        )
    except (ValueError, OverflowError) as error:
        raise ValueError(
            "Invalid timestamp. Check the calendar date, time and UTC offset."
        ) from error
    if weekday is not None and weekday != WEEKDAYS[timestamp.weekday()]:
        raise ValueError("Invalid timestamp. The weekday does not match the calendar date.")
    return normalized


def _endpoint_path(target: str, method: str) -> str:
    if re.search(r"\s|[\x00-\x1f\x7f]", target):
        raise ValueError(
            "Invalid request target. Whitespace and control characters are unsupported."
        )
    if target == "*":
        return target
    if target.startswith("/"):
        return target.split("?", 1)[0].split("#", 1)[0]
    if target.lower().startswith(("http://", "https://")):
        try:
            url = urlsplit(target)
            if url.hostname:
                return url.path or "/"
        except ValueError as error:
            raise ValueError("Invalid absolute HTTP request target.") from error
    if method == "CONNECT":
        match = AUTHORITY.fullmatch(target)
        if match and 1 <= int(match[1]) <= 65535:
            return "[authority]"
    raise ValueError(
        "Invalid request target. Expected an HTTP path, URL, asterisk or CONNECT authority."
    )


def _response_bytes(value: str) -> int | None:
    if value in {"", "-"}:
        return None
    if UNSIGNED_INTEGER.fullmatch(value) is None:
        raise ValueError(
            "Invalid response bytes. Expected a non-negative integer or a missing value."
        )

    digits = value.lstrip("0") or "0"
    if len(digits) > len(MAX_RESPONSE_BYTES) or (
        len(digits) == len(MAX_RESPONSE_BYTES) and digits > MAX_RESPONSE_BYTES
    ):
        raise ValueError("Response byte count exceeds the supported integer range.")
    return int(digits)


def _duration(value: str) -> float | None:
    if value in {"", "-"}:
        return None
    if DECIMAL.fullmatch(value):
        duration = float(value)
        if math.isfinite(duration) and duration >= 0:
            return duration
    raise ValueError(
        "Invalid duration_ms. Expected a finite non-negative number or a missing value."
    )
