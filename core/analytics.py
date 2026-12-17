"""Filter and summarize the normalized request records produced by the parser."""

import re
from datetime import date, datetime, time

import pandas as pd

STATUS_CLASSES = {1: "1xx", 2: "2xx", 3: "3xx", 4: "4xx", 5: "5xx"}


def filter_logs(
    frame: pd.DataFrame,
    *,
    start: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
    method: str | None = None,
    status_class: str | None = None,
) -> pd.DataFrame:
    """Return matching rows with inclusive UTC bounds and exact method matching.

    Date-only bounds include the full day. Naive timestamps are interpreted as UTC.
    Status classes are 1xx through 5xx. None leaves a filter unset.
    """
    start_time = _utc_bound(start) if start is not None else None
    end_time = _utc_bound(end, end_of_day=True) if end is not None else None
    if start_time is not None and end_time is not None and start_time > end_time:
        raise ValueError("The start of the date range must be on or before its end.")

    mask = pd.Series(True, index=frame.index)
    if start_time is not None:
        mask &= frame["timestamp"].ge(start_time)
    if end_time is not None:
        mask &= frame["timestamp"].le(end_time)
    if method is not None:
        mask &= frame["method"].eq(method)
    if status_class is not None:
        status_class = status_class.lower()
        if status_class not in STATUS_CLASSES.values():
            raise ValueError("Use an HTTP status class from 1xx through 5xx.")
        mask &= _status_groups(frame).eq(int(status_class[0]))
    return frame.loc[mask.fillna(False)].copy()


def calculate_kpis(frame: pd.DataFrame) -> dict[str, int | float]:
    """Return request and error counts, a fractional error rate, and known bytes.

    The rate uses all requests as its denominator. Empty input returns zeros.
    """
    total_requests = len(frame)
    status_groups = _status_groups(frame)
    client_errors = int(status_groups.eq(4).sum())
    server_errors = int(status_groups.eq(5).sum())
    error_rate = (
        (client_errors + server_errors) / total_requests if total_requests else 0.0
    )

    # Python integers keep the sum exact even when it exceeds the column's 64-bit range.
    total_known_response_bytes = sum(
        int(size) for size in frame["response_bytes"].dropna()
    )
    return {
        "total_requests": total_requests,
        "client_errors": client_errors,
        "server_errors": server_errors,
        "error_rate": error_rate,
        "total_known_response_bytes": total_known_response_bytes,
    }


def request_counts_over_time(
    frame: pd.DataFrame, frequency: str = "1h"
) -> pd.DataFrame:
    """Count requests with timestamps in UTC bins, filling internal gaps with zeros."""
    timed_requests = frame[["timestamp"]].dropna().set_index("timestamp")
    counts = timed_requests.resample(frequency).size()
    return counts.rename("request_count").reset_index()


def status_class_distribution(frame: pd.DataFrame) -> pd.DataFrame:
    """Return request counts for all five HTTP status classes, in class order."""
    counts = (
        _status_groups(frame).value_counts().reindex(list(STATUS_CLASSES), fill_value=0)
    )
    return (
        counts.rename(index=STATUS_CLASSES)
        .rename_axis("status_class")
        .rename("request_count")
        .reset_index()
    )


def endpoint_statistics(frame: pd.DataFrame) -> pd.DataFrame:
    """Summarize traffic and fractional error rates per path, busiest first."""
    status_groups = _status_groups(frame)
    requests = frame.assign(
        client_error=status_groups.eq(4).fillna(False),
        server_error=status_groups.eq(5).fillna(False),
    )
    stats = requests.groupby("path", as_index=False).agg(
        request_count=("path", "size"),
        client_errors=("client_error", "sum"),
        server_errors=("server_error", "sum"),
    )
    stats["error_rate"] = (stats["client_errors"] + stats["server_errors"]) / stats[
        "request_count"
    ]
    return stats.sort_values(
        ["request_count", "path"], ascending=[False, True], ignore_index=True
    )


def top_endpoints(frame: pd.DataFrame, limit: int = 10) -> pd.DataFrame:
    """Return up to limit endpoints by request count, with ties sorted by path."""
    if limit < 0:
        raise ValueError("The endpoint limit must be non-negative.")
    return endpoint_statistics(frame).loc[:, ["path", "request_count"]].head(limit)


def _status_groups(frame: pd.DataFrame) -> pd.Series:
    return frame["status_code"] // 100


def _utc_bound(
    value: date | datetime | str, *, end_of_day: bool = False
) -> pd.Timestamp:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        value = date.fromisoformat(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, time.max if end_of_day else time.min)

    timestamp = pd.Timestamp(value)
    if pd.isna(timestamp):
        raise ValueError("Date range bounds must be valid dates or timestamps.")
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC")
    return timestamp.tz_convert("UTC")
