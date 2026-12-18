from pathlib import Path

import pandas as pd
import pytest

from core.parser import parse_logs

COLUMNS = ["timestamp", "method", "path", "status_code", "response_bytes"]
CSV_HEADER = ",".join(COLUMNS)
COMMON = '192.0.2.1 - - [01/Feb/2025:01:30:02 +0530] "GET /items?token=secret HTTP/1.1" 200 512'


@pytest.mark.parametrize(
    ("filename", "record", "timestamp", "path", "status", "size"),
    [
        ("access.LOG", COMMON, "2025-01-31T20:00:02Z", "/items", 200, 512),
        (
            "combined.txt",
            r"192.0.2.2 - visitor [01/Feb/2025:01:30:02 +0000] "
            r'"HEAD https://example.test/docs?token=secret#section HTTP/2" 304 - '
            r'"https://example.test/?tracking=1" "Agent \"quoted\" \\ test"',
            "2025-02-01T01:30:02Z",
            "/docs",
            304,
            None,
        ),
        (
            "nasa.log",
            'example.test - - [01/Jul/1995:00:00:01 -0400] "GET /history/apollo/ HTTP/1.0" 200 0',
            "1995-07-01T04:00:01Z",
            "/history/apollo/",
            200,
            0,
        ),
        (
            "legacy.log",
            'example.test - - [01/Jul/1995:00:00:01 -0400] "GET /legacy" 200 10',
            "1995-07-01T04:00:01Z",
            "/legacy",
            200,
            10,
        ),
    ],
)
def test_access_log_formats(filename, record, timestamp, path, status, size):
    frame, report = parse_logs(record, filename)

    assert report == {
        "total_records": 1,
        "valid_records": 1,
        "rejected_records": 0,
        "rejections": [],
    }
    assert frame.columns.tolist() == COLUMNS
    assert frame.at[0, "timestamp"] == pd.Timestamp(timestamp)
    assert frame.at[0, "path"] == path
    assert frame.at[0, "status_code"] == status
    if size is None:
        assert pd.isna(frame.at[0, "response_bytes"])
    else:
        assert frame.at[0, "response_bytes"] == size


def test_csv_normalizes_columns_and_preserves_numeric_values():
    text = (
        "\ufeffpath,method,status_code,timestamp,response_bytes,duration_ms,client\r\n"
        '"/a,b?token=secret",POST,201,2025-02-01T09:00:00.123456+03:00,9223372036854775807,2.5,hidden\r\n'
        "/,GET,204,2025-02-01 06:00:01,,0,hidden\r\n"
        "/health,HEAD,200,2025-02-01T06:00:02Z,0,-,hidden\r\n"
    )
    frame, report = parse_logs(text, "structured.CSV")

    assert report["valid_records"] == 3
    assert not report["rejections"]
    assert frame.columns.tolist() == [*COLUMNS, "duration_ms"]
    assert str(frame["timestamp"].dtype) == "datetime64[us, UTC]"
    assert str(frame["response_bytes"].dtype) == "Int64"
    assert str(frame["duration_ms"].dtype) == "Float64"
    assert frame["timestamp"].tolist() == [
        pd.Timestamp("2025-02-01T06:00:00.123456Z"),
        pd.Timestamp("2025-02-01T06:00:01Z"),
        pd.Timestamp("2025-02-01T06:00:02Z"),
    ]
    assert frame["method"].tolist() == ["POST", "GET", "HEAD"]
    assert frame["path"].tolist() == ["/a,b", "/", "/health"]
    assert frame.at[0, "response_bytes"] == 2**63 - 1
    assert pd.isna(frame.at[1, "response_bytes"])
    assert frame.at[2, "response_bytes"] == 0
    assert frame["duration_ms"].iloc[:2].tolist() == [2.5, 0]
    assert pd.isna(frame.at[2, "duration_ms"])


@pytest.mark.parametrize(
    ("method", "target", "expected"),
    [
        ("OPTIONS", "*", "*"),
        ("CONNECT", "internal.example:443", "[authority]"),
        ("GET", "https://user:password@example.test?token=secret", "/"),
        ("GET", "//local/path#fragment", "//local/path"),
        ("GET", "/a%3Fb?key=value", "/a%3Fb"),
    ],
)
def test_request_target_forms(method, target, expected):
    text = f"{CSV_HEADER}\n2025-02-01T08:00:00Z,{method},{target},200,0"
    frame, report = parse_logs(text, "access.csv")
    assert report["valid_records"] == 1
    assert frame.at[0, "path"] == expected


def test_malformed_access_records_reported_by_source_line():
    text = "\n".join(
        [
            COMMON,
            '{"format": "unsupported"}',
            COMMON.replace("01/Feb", "30/Feb"),
            COMMON.replace("+0530", "+0569"),
            COMMON.replace("200 512", "600 512"),
            COMMON.replace("200 512", "200 -4"),
            COMMON.replace("GET /items?token=secret HTTP/1.1", "bad-request"),
            COMMON + ' "only-one-combined-field"',
            "",
            COMMON.replace("512", "-"),
        ]
    )
    frame, report = parse_logs(text, "access.log")

    assert report["total_records"] == 10
    assert report["valid_records"] == 2
    assert report["rejected_records"] == 8
    assert [item["line_number"] for item in report["rejections"]] == list(range(2, 10))
    expected = [
        "Common or Combined",
        "timestamp",
        "timestamp",
        "status code",
        "response bytes",
        "request line",
        "Common or Combined",
        "Blank record",
    ]
    for rejection, message in zip(report["rejections"], expected, strict=True):
        assert message in rejection["reason"]
        assert "secret" not in rejection["reason"]
    assert pd.isna(frame.at[1, "response_bytes"])


def test_malformed_csv_rows_do_not_consume_following_records():
    text = (
        f"{CSV_HEADER},duration_ms\n"
        '2025-01-01T00:00:00Z,GET,"/unclosed,200,5,2\n'
        "2025-01-01T00:00:01Z,GET,/missing,200,5\n"
        "\n"
        "2025-01-01T00:00:02Z,GET,/good,200,-,3e-2\n"
    )
    frame, report = parse_logs(text, "access.csv")

    assert report["total_records"] == 4
    assert report["valid_records"] == 1
    assert report["rejected_records"] == 3
    assert [item["line_number"] for item in report["rejections"]] == [2, 3, 4]
    assert "CSV quoting" in report["rejections"][0]["reason"]
    assert "Expected 6 CSV fields" in report["rejections"][1]["reason"]
    assert frame.at[0, "path"] == "/good"
    assert frame.at[0, "duration_ms"] == 0.03


@pytest.mark.parametrize(
    ("column", "bad_value", "reason"),
    [
        ("timestamp", "2025-01-01", "timestamp"),
        ("timestamp", "2025-02-30T00:00:00Z", "timestamp"),
        ("timestamp", "2025-02-01T10:00:00+01:99", "timestamp"),
        ("timestamp", "0001-01-01T00:00:00+01:00", "timestamp"),
        ("method", "G ET", "method"),
        ("path", "", "request target"),
        ("path", "/two words", "request target"),
        ("path", "https://[missing.test/", "request target"),
        ("status_code", "099", "status code"),
        ("status_code", "200.0", "status code"),
        ("response_bytes", "1.5", "response bytes"),
        ("response_bytes", "9223372036854775808", "integer range"),
        ("duration_ms", "-0.1", "duration_ms"),
        ("duration_ms", "nan", "duration_ms"),
        ("duration_ms", "1e999", "duration_ms"),
    ],
)
def test_csv_rejects_invalid_field_values(column, bad_value, reason):
    row = dict(
        zip(
            [*COLUMNS, "duration_ms"],
            ["2025-01-01T00:00:00Z", "GET", "/", "200", "0", "0"],
            strict=True,
        )
    )
    row[column] = bad_value
    frame, report = parse_logs(
        f"{CSV_HEADER},duration_ms\n{','.join(row.values())}", "bad.csv"
    )

    assert frame.empty
    assert report["total_records"] == report["rejected_records"] == 1
    assert report["valid_records"] == 0
    assert reason in report["rejections"][0]["reason"]


@pytest.mark.parametrize(
    ("text", "filename", "reason"),
    [
        ("", "empty.log", "empty"),
        ("\ufeff\r\n\t", "empty.csv", "empty"),
        (COMMON, "access.json", "Unsupported file format"),
        (
            "timestamp,method,path,status_code",
            "missing.csv",
            "Missing required columns: response_bytes",
        ),
        (f"{CSV_HEADER},method", "duplicate.csv", "unique"),
        (f"{CSV_HEADER},", "blank.csv", "non-empty"),
        ('"timestamp,method', "quoting.csv", "Malformed CSV quoting"),
    ],
)
def test_invalid_files_raise_helpful_errors(text, filename, reason):
    with pytest.raises(ValueError, match=reason):
        parse_logs(text, filename)


def test_csv_header_only_returns_empty_typed_frame():
    frame, report = parse_logs(CSV_HEADER + "\n", "header.csv")

    assert frame.empty
    assert frame.columns.tolist() == COLUMNS
    assert str(frame["timestamp"].dtype) == "datetime64[us, UTC]"
    assert report == {
        "total_records": 0,
        "valid_records": 0,
        "rejected_records": 0,
        "rejections": [],
    }


def test_nasa_demo_is_parsable_and_sanitized():
    source = Path(__file__).resolve().parents[1] / "data" / "nasa_july_1995_demo.csv"
    frame, report = parse_logs(source.read_text(encoding="ascii"), source.name)

    assert report == {
        "total_records": 8836,
        "valid_records": 8836,
        "rejected_records": 0,
        "rejections": [],
    }
    assert frame.columns.tolist() == COLUMNS
    assert frame["timestamp"].is_monotonic_increasing
    assert frame["timestamp"].iloc[0] == pd.Timestamp("1995-07-01T04:00:01Z")
    assert frame["timestamp"].iloc[-1] == pd.Timestamp("1995-07-01T06:59:56Z")
    assert frame["response_bytes"].isna().sum() == 94
    assert frame["path"].str.fullmatch(r"/endpoint/[0-9]{4}").all()
    assert frame["path"].nunique() == 752


def test_access_log_handles_bom_and_crlf_line_endings():
    text = f"\ufeff{COMMON}\r\n{COMMON.replace('/items', '/next')}\r\n"
    frame, report = parse_logs(text, "windows.log")

    assert report == {
        "total_records": 2,
        "valid_records": 2,
        "rejected_records": 0,
        "rejections": [],
    }
    assert frame["path"].tolist() == ["/items", "/next"]


@pytest.mark.parametrize(
    ("method", "target", "reason"),
    [
        ("CONNECT", "internal.example:0", "request target"),
        ("CONNECT", "internal.example:65536", "request target"),
        ("GET", "internal.example:443", "request target"),
    ],
)
def test_invalid_connect_or_authority_targets_are_rejected(method, target, reason):
    text = f"{CSV_HEADER}\n2025-02-01T08:00:00Z,{method},{target},200,0"
    frame, report = parse_logs(text, "access.csv")

    assert frame.empty
    assert report["rejected_records"] == 1
    assert reason in report["rejections"][0]["reason"]


def test_csv_supports_aliases_http_dates_and_explicit_mapping():
    from core.parser import CSVMappingRequired

    aliased = (
        "datetime,http_method,url,status,bytes,latency_ms\n"
        '"[01/Jul/1995:00:00:01 -0400]",GET,/a,200,10,5\n'
        '"Tue, 01 Jul 2025 00:00:02 GMT",GET,/b,200,20,6\n'
    )
    frame, report = parse_logs(aliased, "aliased.csv")
    assert report["valid_records"] == 2
    assert frame["timestamp"].tolist() == [
        pd.Timestamp("1995-07-01T04:00:01Z"),
        pd.Timestamp("2025-07-01T00:00:02Z"),
    ]

    unmapped = "ts,verb,uri,code,size\n2025-07-01T00:00:00Z,GET,/mapped,200,42\n"
    with pytest.raises(CSVMappingRequired) as exc:
        parse_logs(unmapped, "custom.csv")
    assert exc.value.headers == ["ts", "verb", "uri", "code", "size"]

    mapped, mapped_report = parse_logs(
        unmapped,
        "custom.csv",
        column_mapping={
            "timestamp": "ts",
            "method": "verb",
            "path": "uri",
            "status_code": "code",
            "response_bytes": "size",
        },
    )
    assert mapped_report["valid_records"] == 1
    assert mapped["path"].tolist() == ["/mapped"]
