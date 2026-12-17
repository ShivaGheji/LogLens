"""Read HTTP access logs and structured CSV into a shared DataFrame schema."""

import csv
import math
import re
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


def parse_logs(text: str, filename: str) -> tuple[pd.DataFrame, ParseReport]:
    """Parse decoded .log, .txt or .csv content, reporting invalid records."""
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
    csv_columns = None
    if suffix == ".csv":
        _, header = next(lines)
        csv_columns = _csv_row(header)
        if not all(csv_columns) or len(csv_columns) != len(set(csv_columns)):
            raise ValueError(
                "Invalid CSV header. Column names must be non-empty and unique."
            )
        missing = sorted(REQUIRED_DTYPES.keys() - set(csv_columns))
        if missing:
            raise ValueError(
                f"Invalid CSV header. Missing required columns: {', '.join(missing)}."
            )
        if "duration_ms" in csv_columns:
            dtypes["duration_ms"] = "Float64"

    records = []
    rejections: list[Rejection] = []
    for line_number, line in lines:
        try:
            if not line.strip():
                raise ValueError("Blank record.")
            if csv_columns is None:
                fields = _access_fields(line)
            else:
                row = _csv_row(line)
                if len(row) != len(csv_columns):
                    raise ValueError(
                        f"Expected {len(csv_columns)} CSV fields but found {len(row)}."
                    )
                fields = dict(zip(csv_columns, row, strict=True))
            records.append(_normalize_record(fields, is_csv=csv_columns is not None))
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
    if is_csv:
        if CSV_TIMESTAMP.fullmatch(value) is None:
            raise ValueError("Invalid timestamp. Expected an ISO 8601 date and time.")
    else:
        match = ACCESS_TIMESTAMP.fullmatch(value)
        if match is None or match[2].lower() not in MONTH_NUMBERS:
            raise ValueError("Invalid timestamp. Expected a log date and UTC offset.")
        day, month, year, clock, offset = match.groups()
        value = f"{year}-{MONTH_NUMBERS[month.lower()]:02d}-{day}T{clock}{offset}"

    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=UTC)
        return timestamp.astimezone(UTC)
    except (ValueError, OverflowError) as error:
        raise ValueError(
            "Invalid timestamp. Check the calendar date, time and UTC offset."
        ) from error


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
