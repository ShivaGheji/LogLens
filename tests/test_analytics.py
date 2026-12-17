from datetime import date, datetime

import pandas as pd
import pytest

from core.analytics import (
    calculate_kpis,
    endpoint_statistics,
    filter_logs,
    request_counts_over_time,
    status_class_distribution,
    top_endpoints,
)


@pytest.fixture
def requests() -> pd.DataFrame:
    minutes = [0, 1, 2, 5, 6, 16, 17, 18]
    paths = ["/api", "/api", "/home", "/api", "/upload", "/home", "/upload", "/gone"]
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                [f"2025-07-01T00:{minute:02}:00Z" for minute in minutes], utc=True
            ),
            "method": pd.array(
                ["GET", "GET", "GET", "POST", "POST", "GET", "HEAD", "GET"],
                dtype="string",
            ),
            "path": pd.array(paths, dtype="string"),
            "status_code": pd.array(
                [200, 404, 200, 503, 302, 500, 101, 499], dtype="Int64"
            ),
            "response_bytes": pd.array(
                [100, None, 50, 25, 0, None, 5, 20], dtype="Int64"
            ),
        },
        index=[80, 12, 33, 24, 51, 60, 70, 87],
    )


def test_filters_combine_and_compare_timestamps_in_utc(requests):
    filtered = filter_logs(
        requests,
        start="2025-07-01T05:31:00+05:30",
        end=datetime(2025, 7, 1, 0, 17),
        method="GET",
        status_class="4XX",
    )

    pd.testing.assert_frame_equal(filtered, requests.loc[[12]])


def test_date_bounds_include_full_utc_days(requests):
    sample = requests.iloc[:4].assign(
        timestamp=pd.to_datetime(
            [
                "2025-06-30T23:59:59Z",
                "2025-07-01T00:00:00Z",
                "2025-07-01T23:59:59.999999Z",
                "2025-07-02T00:00:00Z",
            ],
            format="ISO8601",
            utc=True,
        )
    )

    assert filter_logs(
        sample, start=date(2025, 7, 1), end="2025-07-01"
    ).index.tolist() == [12, 33]
    assert filter_logs(sample, end=date(2025, 7, 1)).index.tolist() == [80, 12, 33]
    assert filter_logs(sample, start="2025-07-01").index.tolist() == [12, 33, 24]
    assert filter_logs(sample, end="2025-07-01T00:00:00Z").index.tolist() == [80, 12]


def test_filters_match_methods_exactly_and_support_status_only(requests):
    assert filter_logs(requests, method="POST").index.tolist() == [24, 51]
    assert filter_logs(requests, method="post").empty
    assert filter_logs(requests, status_class="5xx").index.tolist() == [24, 60]


@pytest.mark.parametrize(
    ("filters", "message"),
    [
        ({"start": "2025-07-02", "end": "2025-07-01"}, "start of the date range"),
        ({"start": "NaT"}, "valid dates or timestamps"),
        ({"status_class": "6xx"}, "HTTP status class"),
    ],
)
def test_invalid_filters_raise_clear_errors(requests, filters, message):
    with pytest.raises(ValueError, match=message):
        filter_logs(requests, **filters)


def test_kpis(requests):
    assert calculate_kpis(requests) == {
        "total_requests": 8,
        "client_errors": 2,
        "server_errors": 2,
        "error_rate": 0.5,
        "total_known_response_bytes": 200,
    }


def test_byte_sum_is_exact_above_signed_64_bit_total(requests):
    sample = requests.iloc[:3].assign(
        response_bytes=pd.array([2**63 - 1, 5, None], dtype="Int64")
    )

    assert calculate_kpis(sample)["total_known_response_bytes"] == 2**63 + 4


def test_request_counts_over_time_keep_gaps_and_include_bin_boundaries(requests):
    counts = request_counts_over_time(requests.iloc[::-1], "5min")
    expected_bins = pd.date_range("2025-07-01T00:00:00Z", periods=4, freq="5min")

    assert counts.columns.tolist() == ["timestamp", "request_count"]
    assert counts["timestamp"].tolist() == expected_bins.tolist()
    assert counts["request_count"].tolist() == [3, 2, 0, 3]
    assert request_counts_over_time(requests)["request_count"].tolist() == [8]


def test_status_class_distribution(requests):
    distribution = status_class_distribution(requests)

    assert distribution["status_class"].tolist() == ["1xx", "2xx", "3xx", "4xx", "5xx"]
    assert distribution["request_count"].tolist() == [1, 2, 1, 2, 2]


def test_endpoint_statistics_and_top_endpoints(requests):
    stats = endpoint_statistics(requests.iloc[::-1])

    assert stats.columns.tolist() == [
        "path",
        "request_count",
        "client_errors",
        "server_errors",
        "error_rate",
    ]
    assert stats["path"].tolist() == ["/api", "/home", "/upload", "/gone"]
    assert stats["request_count"].tolist() == [3, 2, 2, 1]
    assert stats["client_errors"].tolist() == [1, 0, 0, 1]
    assert stats["server_errors"].tolist() == [1, 1, 0, 0]
    assert stats["error_rate"].tolist() == pytest.approx([2 / 3, 0.5, 0.0, 1.0])

    assert top_endpoints(requests, limit=2).to_dict("records") == [
        {"path": "/api", "request_count": 3},
        {"path": "/home", "request_count": 2},
    ]
    assert top_endpoints(requests, limit=0).empty
    with pytest.raises(ValueError, match="non-negative"):
        top_endpoints(requests, limit=-1)


def test_missing_values_do_not_turn_into_errors_or_known_bytes(requests):
    sample = requests.iloc[:2].assign(
        timestamp=pd.to_datetime([None, "2025-07-01T00:01:00Z"], utc=True),
        status_code=pd.array([None, 404], dtype="Int64"),
        response_bytes=pd.array([None, None], dtype="Int64"),
    )

    assert calculate_kpis(sample) == {
        "total_requests": 2,
        "client_errors": 1,
        "server_errors": 0,
        "error_rate": 0.5,
        "total_known_response_bytes": 0,
    }
    assert request_counts_over_time(sample)["request_count"].tolist() == [1]
    assert request_counts_over_time(sample.iloc[:1]).empty
    assert status_class_distribution(sample)["request_count"].tolist() == [
        0,
        0,
        0,
        1,
        0,
    ]
    assert endpoint_statistics(sample)["error_rate"].tolist() == [0.5]
    assert filter_logs(sample, status_class="4xx").index.tolist() == [12]


def test_empty_filters_return_stable_analytics_shapes(requests):
    empty = filter_logs(requests, method="DELETE")

    assert empty.empty
    assert calculate_kpis(empty) == {
        "total_requests": 0,
        "client_errors": 0,
        "server_errors": 0,
        "error_rate": 0.0,
        "total_known_response_bytes": 0,
    }
    counts = request_counts_over_time(empty)
    assert counts.empty
    assert counts.columns.tolist() == ["timestamp", "request_count"]
    assert status_class_distribution(empty)["request_count"].tolist() == [0, 0, 0, 0, 0]
    stats = endpoint_statistics(empty)
    assert stats.empty
    assert stats.columns.tolist() == [
        "path",
        "request_count",
        "client_errors",
        "server_errors",
        "error_rate",
    ]
    top = top_endpoints(empty)
    assert top.empty
    assert top.columns.tolist() == ["path", "request_count"]


def test_analytics_leave_input_unchanged(requests):
    original = requests.copy(deep=True)
    filtered = filter_logs(requests)
    filtered.loc[80, "status_code"] = 500
    calculate_kpis(requests)
    request_counts_over_time(requests)
    status_class_distribution(requests)
    endpoint_statistics(requests)
    top_endpoints(requests)

    pd.testing.assert_frame_equal(requests, original)


def test_filter_logs_rejects_unparseable_date_string(requests):
    with pytest.raises(ValueError):
        filter_logs(requests, start="not-a-date")


def test_endpoint_statistics_breaks_ties_alphabetically(requests):
    tied = requests.iloc[[2, 4]].assign(
        path=pd.array(["/zeta", "/alpha"], dtype="string"),
        status_code=pd.array([200, 500], dtype="Int64"),
    )
    stats = endpoint_statistics(tied)

    assert stats["path"].tolist() == ["/alpha", "/zeta"]
    assert stats["request_count"].tolist() == [1, 1]
    assert stats["error_rate"].tolist() == [1.0, 0.0]
