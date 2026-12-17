"""Explore the active dataset using the LogLens analytics engine."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.analytics import (
    calculate_kpis,
    endpoint_statistics,
    filter_logs,
    request_counts_over_time,
    status_class_distribution,
)

STATUS_LABELS = {
    "1xx": "1xx Informational",
    "2xx": "2xx Successful",
    "3xx": "3xx Redirects",
    "4xx": "4xx Client errors",
    "5xx": "5xx Server errors",
}


def _format_bytes(size: int) -> str:
    for unit, divisor in (("TB", 10**12), ("GB", 10**9), ("MB", 10**6), ("kB", 10**3)):
        if size >= divisor:
            return f"{size / divisor:,.1f} {unit}"
    return f"{size:,} B"


def _show_metrics(requests: pd.DataFrame) -> None:
    metrics = calculate_kpis(requests)
    errors = metrics["client_errors"] + metrics["server_errors"]
    known_bytes = _format_bytes(int(metrics["total_known_response_bytes"]))
    if not requests.empty and not requests["response_bytes"].notna().any():
        known_bytes = "—"
    columns = st.columns(4)
    columns[0].metric("Total requests", f"{metrics['total_requests']:,}", border=True)
    columns[1].metric(
        "HTTP errors", f"{errors:,}", help="4xx and 5xx responses.", border=True
    )
    columns[2].metric("Error rate", f"{metrics['error_rate']:.2%}", border=True)
    columns[3].metric(
        "Known response bytes",
        known_bytes,
        help="Sum of recorded response sizes. A dash means no sizes were recorded for these requests.",
        border=True,
    )


def _activity_interval(requests: pd.DataFrame) -> tuple[str, str]:
    timestamps = requests["timestamp"]
    span_days = (timestamps.max().date() - timestamps.min().date()).days
    if span_days > 730:
        return "MS", "month"
    if span_days > 60:
        return "1D", "day"
    if span_days > 7:
        return "1h", "hour"
    return "15min", "15 minutes"


def _plot(figure: go.Figure, *, key: str, height: int, alt: str) -> None:
    figure.update_layout(height=height, margin=dict(t=12, r=16, b=16, l=16))
    st.plotly_chart(figure, key=key, config={"displayModeBar": False}, alt=alt)


def _show_charts(requests: pd.DataFrame, endpoints: pd.DataFrame) -> None:
    charts = st.container(key="analytics_charts")
    activity_column, status_column = charts.columns([2, 1], border=True)
    with activity_column:
        st.subheader("Request activity", anchor=False, icon=":material/show_chart:")
        frequency, interval = _activity_interval(requests)
        st.caption(f"Request counts per {interval}")
        counts = request_counts_over_time(requests, frequency=frequency)
        activity = go.Figure(
            go.Scatter(
                x=counts["timestamp"].tolist(),
                y=counts["request_count"].tolist(),
                mode="lines+markers" if len(counts) == 1 else "lines",
                line=dict(width=2),
                hovertemplate="%{x|%Y-%m-%d %H:%M} UTC<br>%{y:,d} requests<extra></extra>",
            )
        )
        activity.update_xaxes(title_text="Time (UTC)")
        activity.update_yaxes(title_text="Requests", rangemode="tozero")
        _plot(
            activity,
            key="request_activity",
            height=280,
            alt="Line chart of request counts over time in UTC",
        )

    with status_column:
        st.subheader("HTTP status mix", anchor=False, icon=":material/donut_large:")
        st.caption("Share of filtered responses")
        status = status_class_distribution(requests)
        mix = go.Figure(
            go.Pie(
                labels=status["status_class"].map(STATUS_LABELS).tolist(),
                values=status["request_count"].tolist(),
                hole=0.65,
                sort=False,
                textinfo="none",
                hovertemplate="%{label}<br>%{value:,d} responses (%{percent})<extra></extra>",
            )
        )
        mix.update_layout(
            legend=dict(orientation="h", x=0, y=-0.08, font=dict(size=12))
        )
        mix.add_annotation(
            text=f"{status['request_count'].sum():,}", x=0.5, y=0.5, showarrow=False
        )
        _plot(
            mix,
            key="status_mix",
            height=280,
            alt="Donut chart of responses by HTTP status class",
        )

    with st.container(border=True, key="panel_top_endpoints"):
        st.subheader("Top endpoints", anchor=False)
        top = endpoints.head(5)
        ranking = go.Figure(
            go.Bar(
                x=top["request_count"].tolist(),
                y=top["path"].tolist(),
                orientation="h",
                hovertemplate="%{y}<br>%{x:,d} requests<extra></extra>",
            )
        )
        ranking.update_xaxes(title_text="Requests", rangemode="tozero")
        ranking.update_yaxes(autorange="reversed", type="category", automargin=True)
        _plot(
            ranking,
            key="top_endpoints",
            height=250,
            alt="Horizontal bar chart of the five busiest paths",
        )


def _show_tables(requests: pd.DataFrame, endpoints: pd.DataFrame) -> None:
    with st.container(border=True, key="panel_endpoint_statistics"):
        st.subheader("Endpoint statistics", anchor=False)
        st.dataframe(
            endpoints,
            hide_index=True,
            height=290,
            column_config={
                "path": "Endpoint",
                "request_count": st.column_config.NumberColumn(
                    "Total requests", format="localized"
                ),
                "client_errors": st.column_config.NumberColumn(
                    "4xx errors", format="localized"
                ),
                "server_errors": st.column_config.NumberColumn(
                    "5xx errors", format="localized"
                ),
                "error_rate": st.column_config.NumberColumn(
                    "Error rate", format="percent"
                ),
            },
        )

    with st.container(border=True, key="panel_parsed_logs"):
        st.subheader("Parsed logs", anchor=False)
        durations = requests.get("duration_ms")
        has_duration = durations is not None and durations.notna().any()
        st.dataframe(
            requests,
            hide_index=True,
            height=330,
            column_config={
                "timestamp": st.column_config.DatetimeColumn(
                    "Timestamp (UTC)", timezone="UTC"
                ),
                "method": "Method",
                "path": "Path",
                "status_code": st.column_config.NumberColumn("Status", format="plain"),
                "response_bytes": st.column_config.NumberColumn(
                    "Bytes", format="localized"
                ),
                "duration_ms": st.column_config.NumberColumn("Duration (ms)")
                if has_duration
                else None,
            },
        )


def _render() -> None:
    dataset = st.session_state.get("dataset")
    heading, action_column = st.columns([1.6, 1], vertical_alignment="bottom")
    heading.title("Server analytics", anchor=False)
    heading.write("Explore request activity, HTTP responses and endpoint statistics.")
    if dataset is None or dataset["frame"].empty:
        with st.container(
            key="panel_analytics_empty",
            border=True,
            height=210,
            horizontal_alignment="center",
            vertical_alignment="center",
        ):
            st.subheader(
                "No dataset loaded",
                anchor=False,
                text_alignment="center",
                icon=":material/database:",
            )
            st.markdown(
                "Upload a supported access log or try the demo dataset.",
                text_alignment="center",
            )
            if st.button("Return to Home", type="primary"):
                st.switch_page("views/home.py")
        return

    requests = dataset["frame"]
    metadata, report = dataset["metadata"], dataset["report"]
    first, last = requests["timestamp"].min(), requests["timestamp"].max()
    with st.container(border=True, key="panel_analytics_dataset"):
        filename, time_range, change_file = st.columns(
            [3, 3, 1.4], vertical_alignment="center"
        )
        filename.text(metadata["name"])
        filename.caption(
            f"{_format_bytes(metadata['size_bytes'])} · {report['valid_records']:,} valid · "
            f"{report['rejected_records']:,} rejected"
        )
        time_range.caption("Dataset time range (UTC)")
        time_range.write(f"{first:%Y-%m-%d %H:%M:%S} → {last:%Y-%m-%d %H:%M:%S}")
        change_file.page_link(
            "views/home.py", label="Change file", icon=":material/upload_file:"
        )

    start_col, end_col, method_col, status_col = st.columns(4)
    earliest, latest = first.date(), last.date()
    start = start_col.date_input(
        "From (UTC)", None, earliest, latest, key="analytics_start"
    )
    end = end_col.date_input(
        "Through (UTC)", None, earliest, latest, key="analytics_end"
    )
    method = method_col.selectbox(
        "HTTP method",
        [None, *sorted(requests["method"].unique())],
        format_func=lambda value: value or "All methods",
        key="analytics_method",
    )
    status_class = status_col.selectbox(
        "Status class",
        [None, *STATUS_LABELS],
        format_func=lambda value: STATUS_LABELS.get(value, "All statuses"),
        key="analytics_status",
    )
    st.caption(
        "Filters apply to Analytics and the CSV export. Anomaly detection uses the full loaded dataset."
    )

    try:
        filtered = filter_logs(
            requests, start=start, end=end, method=method, status_class=status_class
        )
    except ValueError as error:
        st.error(str(error))
        filtered = None

    with action_column.container(horizontal=True, horizontal_alignment="right"):
        has_rows = filtered is not None and not filtered.empty
        st.download_button(
            "Download cleaned CSV",
            data=(lambda: filtered.to_csv(index=False)) if has_rows else "",
            file_name="loglens-cleaned.csv",
            mime="text/csv",
            disabled=not has_rows,
            on_click="ignore",
            icon=":material/download:",
            key="download_cleaned_csv",
        )
        if st.button(
            "Explore anomalies",
            type="primary",
            icon=":material/arrow_forward:",
            key="explore_anomalies",
        ):
            st.switch_page("views/anomalies.py")

    if filtered is None:
        return
    _show_metrics(filtered)
    if filtered.empty:
        st.info(
            "No requests match these filters. Adjust the date range, method or status class."
        )
        return

    endpoints = endpoint_statistics(filtered)
    _show_charts(filtered, endpoints)
    _show_tables(filtered, endpoints)


with (
    st.container(horizontal_alignment="center"),
    st.container(width=1200, gap="medium"),
):
    _render()
