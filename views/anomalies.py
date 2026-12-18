"""Run and investigate window-level anomaly detection for the loaded dataset."""

import logging
from typing import TypedDict

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.analytics import top_endpoints
from core.anomaly import (
    ERROR_RATE_FEATURES,
    FEATURE_LABELS,
    MIN_WINDOWS,
    WINDOW_FREQUENCY,
    ClusterResult,
    aggregate_windows,
    calculate_baseline,
    cluster_windows,
    describe_anomalies,
    detect_isolation_forest,
    requests_in_window,
)

ISOLATION_FOREST = "Isolation Forest"
K_MEANS = "K-Means distance-based detection"
TIMELINE_METRICS = ("request_count", *ERROR_RATE_FEATURES)
FLAG_COLOR = "#C45173"
LOGGER = logging.getLogger(__name__)


class DetectionResult(TypedDict):
    """Data needed to render a completed detection run."""

    windows: pd.DataFrame
    medians: pd.Series
    flagged: pd.DataFrame
    clusters: ClusterResult


def _detect(requests: pd.DataFrame, algorithm: str) -> DetectionResult:
    windows = aggregate_windows(requests)
    if algorithm == ISOLATION_FOREST:
        scores = detect_isolation_forest(windows)["windows"]
        clusters = cluster_windows(windows, distance_percentile=None)
    else:
        clusters = cluster_windows(windows)
        scores = clusters["windows"].rename(
            columns={"centroid_distance": "anomaly_score"}
        )

    scored = windows.join(scores[["anomaly_score", "is_anomaly"]])
    baseline = calculate_baseline(windows)
    medians = baseline["median"].reindex(TIMELINE_METRICS)
    observations = describe_anomalies(windows, scores["is_anomaly"], baseline)
    flagged = scored.loc[
        scored["is_anomaly"], [*TIMELINE_METRICS, "anomaly_score"]
    ].join(observations)
    for feature in TIMELINE_METRICS:
        flagged[f"baseline_{feature}"] = medians[feature]
    return {
        "windows": scored,
        "medians": medians,
        "flagged": flagged.sort_values("anomaly_score", ascending=False, kind="stable"),
        "clusters": clusters,
    }


def _format_metric(feature: str, value: float) -> str:
    if pd.isna(value):
        return "—"
    if feature in ERROR_RATE_FEATURES:
        return f"{value:.2%}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _show_timeline(
    result: DetectionResult, metric: str, selected: pd.Timestamp | None
) -> None:
    windows = result["windows"]
    median = result["medians"][metric]
    label = FEATURE_LABELS[metric]
    is_rate = metric in ERROR_RATE_FEATURES
    tick_format = ".0%" if is_rate else ",d"
    hover_format = ".2%" if is_rate else ",d"
    hover = (
        f"%{{x|%Y-%m-%d %H:%M}} UTC<br>{label} %{{y:{hover_format}}}"
        f"<br>Historical median {_format_metric(metric, median)}"
        "<br>Anomaly score %{customdata:.4f}<extra></extra>"
    )

    # One empty point breaks the line across each gap without expanding the whole time range.
    bucket = pd.Timedelta(WINDOW_FREQUENCY).as_unit("us")
    gaps = windows.index.to_series().diff().gt(bucket)
    line = windows.reindex(windows.index.union(windows.index[gaps] - bucket))
    figure = go.Figure(
        go.Scatter(
            x=line.index.tolist(),
            y=line[metric].astype(float).tolist(),
            name=label,
            mode="lines+markers",
            marker=dict(size=3),
            customdata=line["anomaly_score"].tolist(),
            hovertemplate=hover,
        )
    )
    if pd.notna(median):
        figure.add_trace(
            go.Scatter(
                x=[windows.index[0], windows.index[-1]],
                y=[median, median],
                name="Historical median",
                mode="lines",
                line=dict(dash="dash"),
                hovertemplate=f"Historical median {_format_metric(metric, median)}<extra></extra>",
            )
        )

    flagged = result["flagged"]
    if not flagged.empty:
        figure.add_trace(
            go.Scatter(
                x=flagged.index.tolist(),
                y=flagged[metric].astype(float).tolist(),
                name="Flagged window",
                mode="markers",
                customdata=flagged["anomaly_score"].tolist(),
                marker=dict(
                    symbol="diamond",
                    color=FLAG_COLOR,
                    size=[13 if stamp == selected else 8 for stamp in flagged.index],
                ),
                hovertemplate=hover,
            )
        )
    figure.update_xaxes(title_text="Time (UTC)")
    figure.update_yaxes(title_text=label, rangemode="tozero", tickformat=tick_format)
    _plot(
        figure,
        "anomaly_timeline",
        f"{label} by time with the historical median and flagged windows",
    )


def _plot(figure: go.Figure, key: str, alt: str) -> None:
    figure.update_layout(
        height=330,
        margin=dict(t=14, r=16, b=16, l=16),
        legend=dict(orientation="h", y=1.12),
    )
    st.plotly_chart(figure, key=key, config={"displayModeBar": False}, alt=alt)


def _show_clusters(result: DetectionResult) -> None:
    with st.container(border=True, key="panel_behavior_clusters"):
        st.subheader("Behavior clusters", anchor=False, icon=":material/scatter_plot:")
        clusters = result["clusters"]
        projection, ratios = (
            clusters["projection"],
            clusters["explained_variance_ratio"],
        )
        if projection is None or ratios is None:
            st.info(
                "A two-dimensional PCA view needs at least two varying features with complete measurements."
            )
            return

        st.caption(
            f"K-Means projected with PCA · PC1 {ratios[0]:.2%} · PC2 {ratios[1]:.2%} explained variance"
        )
        figure = go.Figure()
        for label, points in projection.groupby("cluster_label"):
            figure.add_trace(
                go.Scatter(
                    x=points["pc1"].tolist(),
                    y=points["pc2"].tolist(),
                    mode="markers",
                    name=f"Cluster {label + 1}",
                    text=points.index.strftime("%Y-%m-%d %H:%M UTC").tolist(),
                    hovertemplate="%{text}<br>PC1 %{x:.3f}<br>PC2 %{y:.3f}",
                )
            )
        flagged = projection.loc[result["flagged"].index]
        if not flagged.empty:
            figure.add_trace(
                go.Scatter(
                    x=flagged["pc1"].tolist(),
                    y=flagged["pc2"].tolist(),
                    mode="markers",
                    name="Flagged window",
                    text=flagged.index.strftime("%Y-%m-%d %H:%M UTC").tolist(),
                    marker=dict(symbol="diamond", color=FLAG_COLOR, size=9),
                    hovertemplate="%{text}<br>PC1 %{x:.3f}<br>PC2 %{y:.3f}",
                )
            )
        figure.update_xaxes(title_text="Principal component 1")
        figure.update_yaxes(title_text="Principal component 2")
        _plot(
            figure,
            "behavior_clusters",
            "PCA scatter plot of K-Means clusters with flagged windows marked",
        )


def _show_investigation(window: pd.Series, related: pd.DataFrame) -> None:
    st.caption("Five minutes starting at the selected time (UTC)")
    observed, typical = st.columns(2)
    observed.metric(
        "Observed requests", _format_metric("request_count", window["request_count"])
    )
    typical.metric(
        "Typical requests",
        _format_metric("request_count", window["baseline_request_count"]),
    )
    client, server = st.columns(2)
    client.metric(
        "Client error rate",
        _format_metric("client_error_rate", window["client_error_rate"]),
    )
    server.metric(
        "Server error rate",
        _format_metric("server_error_rate", window["server_error_rate"]),
    )
    st.write(window["observation"])
    paths = top_endpoints(related, limit=3)["path"]
    st.caption("Top endpoints")
    st.text(", ".join(paths))
    st.caption(
        "Statistical flags guide investigation. Establishing a cause requires additional evidence."
    )


def _show_tables(
    flagged: pd.DataFrame, metric: str, related: pd.DataFrame | None
) -> None:
    with st.container(border=True, key="panel_detected_anomalies"):
        st.subheader("Detected anomalies", anchor=False)
        if flagged.empty:
            st.info("This run flagged no windows.")
            return
        st.caption(
            "Higher scores mark more unusual windows in this run. Scores are not probabilities."
        )
        value_format = "percent" if metric in ERROR_RATE_FEATURES else "localized"
        median_column = f"baseline_{metric}"
        st.dataframe(
            flagged[
                [metric, median_column, "anomaly_score", "observation"]
            ].reset_index(),
            hide_index=True,
            height=230,
            column_config={
                "window_start": st.column_config.DatetimeColumn(
                    "Window start (UTC)", timezone="UTC"
                ),
                metric: st.column_config.NumberColumn(
                    FEATURE_LABELS[metric], format=value_format
                ),
                median_column: st.column_config.NumberColumn(
                    "Historical median", format=value_format
                ),
                "anomaly_score": st.column_config.NumberColumn(
                    "Anomaly score", format="%.4f"
                ),
                "observation": st.column_config.TextColumn(
                    "Observation", width="large"
                ),
            },
        )
    if related is not None:
        with st.container(border=True, key="panel_related_requests"):
            st.subheader("Related requests", anchor=False)
            st.caption(
                f"{len(related):,} original normalized requests in the selected window"
            )
            st.dataframe(
                related,
                hide_index=True,
                height=300,
                column_config={
                    "timestamp": st.column_config.DatetimeColumn(
                        "Timestamp (UTC)", timezone="UTC"
                    ),
                    "method": "Method",
                    "path": "Path",
                    "status_code": st.column_config.NumberColumn(
                        "Status", format="plain"
                    ),
                    "response_bytes": st.column_config.NumberColumn(
                        "Bytes", format="localized"
                    ),
                    "duration_ms": st.column_config.NumberColumn("Duration (ms)"),
                },
            )


def _show_results(result: DetectionResult, requests: pd.DataFrame) -> None:
    windows, flagged = result["windows"], result["flagged"]
    analyzed, count = len(windows), len(flagged)
    analyzed_col, flagged_col, pct_col = st.columns(3)
    analyzed_col.metric("Analyzed windows", f"{analyzed:,}", border=True)
    flagged_col.metric("Flagged windows", f"{count:,}", border=True)
    pct_col.metric("Percentage flagged", f"{count / analyzed:.2%}", border=True)

    overview = st.container(key="anomalies_overview")
    timeline, investigation = overview.columns([2, 1], border=True)
    selected, related = None, None
    with investigation:
        st.subheader("Investigation", anchor=False, icon=":material/search:")
        if flagged.empty:
            st.caption("A flagged window will appear here when one is available.")
        else:
            selected = st.selectbox(
                "Flagged time window (UTC)",
                flagged.index.tolist(),
                format_func=lambda stamp: stamp.strftime("%Y-%m-%d %H:%M"),
                key="anomaly_window",
                required=True,
            )
            related = requests_in_window(requests, selected)
            _show_investigation(flagged.loc[selected], related)
    with timeline:
        st.subheader("Anomaly timeline", anchor=False, icon=":material/show_chart:")
        metric = st.selectbox(
            "Timeline metric",
            TIMELINE_METRICS,
            format_func=FEATURE_LABELS.__getitem__,
            key="anomaly_metric",
            required=True,
        )
        st.caption("The dashed line shows the median over the loaded history.")
        _show_timeline(result, metric, selected)

    _show_tables(flagged, metric, related)
    _show_clusters(result)


def _show_methodology() -> None:
    with st.expander("Methodology and limitations"):
        st.markdown(
            f"- **Windows** · The engine uses five-minute UTC windows with recorded requests. "
            f"It needs at least {MIN_WINDOWS} such windows and one varying feature with complete measurements.\n"
            "- **Isolation Forest** · Random splits isolate unusual observations. The fitted cutoff uses 5% "
            "contamination.\n"
            "- **K-Means** · Windows are grouped using standardized features. Distances above the 95th "
            "percentile are flagged. A rare pattern can form a cluster of its own.\n"
            "- **PCA** · The plot projects the standardized features onto two axes for visualization. "
            "The selected detector supplies the flags.\n"
            "- **Interpretation** · Observations compare each feature with its historical median and report "
            "deviations that exceed the feature's threshold. A multivariate flag can occur even when each "
            "feature is within its own threshold."
        )


def _export_report(flagged: pd.DataFrame, algorithm: str) -> str:
    return (
        flagged.drop(columns="differing_features")
        .assign(algorithm=algorithm)
        .to_csv(index=True)
    )


def _render() -> None:
    heading, actions = st.columns([2, 1], vertical_alignment="bottom")
    heading.title("Anomaly detection", anchor=False)
    heading.write("Identify unusual patterns in historical server activity.")
    dataset = st.session_state.get("dataset")
    if dataset is None or dataset["frame"].empty:
        st.session_state.pop("ml_results", None)
        with st.container(
            key="panel_anomalies_empty",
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
    with st.container(border=True, key="panel_anomalies_dataset"):
        filename, time_range, change_file = st.columns(
            [3, 3, 1.4], vertical_alignment="center"
        )
        filename.text(metadata["name"])
        filename.caption(
            f"{metadata['size_bytes']:,} bytes · {report['valid_records']:,} valid · "
            f"{report['rejected_records']:,} rejected"
        )
        time_range.caption("Dataset time range (UTC)")
        time_range.write(f"{first:%Y-%m-%d %H:%M:%S} → {last:%Y-%m-%d %H:%M:%S}")
        change_file.page_link(
            "views/home.py", label="Change file", icon=":material/upload_file:"
        )

    window_count = requests["timestamp"].dt.floor(WINDOW_FREQUENCY).nunique()
    if window_count < MIN_WINDOWS:
        noun = "window" if window_count == 1 else "windows"
        st.info(
            f"This dataset has {window_count} populated five-minute UTC {noun}. "
            f"Anomaly detection requires at least {MIN_WINDOWS}. "
            "You can still explore the dataset in Analytics."
        )
        st.page_link("views/analytics.py", label="Back to analytics")
        _show_methodology()
        return

    selector, run, scope = st.columns([2, 1, 2], vertical_alignment="bottom")
    algorithm = selector.selectbox(
        "Algorithm",
        [ISOLATION_FOREST, K_MEANS],
        key="anomaly_algorithm",
        required=True,
        persist_state="session",
    )
    run_detection = run.button("Run detection", key="run_detection", type="primary")
    scope.caption("Five-minute UTC windows across the full loaded dataset.")

    signature = (dataset["fingerprint"], algorithm)
    saved = st.session_state.get("ml_results")
    if saved is not None and saved["signature"] != signature:
        st.session_state.pop("ml_results", None)
        st.session_state.pop("anomaly_window", None)
        saved = None
    result = saved["result"] if saved is not None else None
    if run_detection:
        st.session_state.pop("ml_results", None)
        st.session_state.pop("anomaly_window", None)
        result = None
        try:
            with st.spinner("Analyzing five-minute windows…"):
                result = _detect(requests, algorithm)
        except ValueError as error:
            st.warning(str(error))
        except Exception:
            LOGGER.exception("Anomaly detection failed")
            st.error(
                "Detection could not finish. Try running it again or choose another algorithm."
            )
        else:
            st.session_state["ml_results"] = {"signature": signature, "result": result}

    if result is not None:
        flagged = result["flagged"]
        with actions.container(horizontal=True, horizontal_alignment="right"):
            st.download_button(
                "Download anomaly report",
                data=lambda: _export_report(flagged, algorithm),
                file_name="loglens-anomalies.csv",
                mime="text/csv",
                disabled=flagged.empty,
                on_click="ignore",
                icon=":material/download:",
                key="download_anomaly_report",
            )
        _show_results(result, requests)
    elif not run_detection:
        st.info("Choose an algorithm and run detection to investigate unusual windows.")
    _show_methodology()


with (
    st.container(horizontal_alignment="center"),
    st.container(width=960, gap="medium"),
):
    _render()
