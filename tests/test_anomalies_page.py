import json
from io import StringIO
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from core import anomaly

APP = Path(__file__).resolve().parents[1] / "app.py"
START = pd.Timestamp("2025-07-01T00:00:00Z")
K_MEANS = "K-Means distance-based detection"
HEADER = "timestamp,method,path,status_code,response_bytes\n"


def _enter_anomalies(app: AppTest) -> AppTest:
    app.button(key="continue_analytics").click().run()
    app.button(key="explore_anomalies").click().run()
    assert not app.exception
    return app


def _upload(app: AppTest, content: bytes) -> AppTest:
    app.file_uploader(key="home_upload").set_value(
        ("synthetic.csv", content, "text/csv")
    ).run()
    return _enter_anomalies(app)


def _synthetic_errors() -> bytes:
    """Keep request counts flat and inject separate 4xx and 5xx bursts."""
    rows = []
    for window in range(40):
        if window == 10:
            continue
        client_errors = 17 if window == 38 else window % 3
        server_errors = 17 if window == 39 else int(window % 7 == 0)
        for request in range(20):
            timestamp = START + pd.Timedelta(minutes=5 * window, seconds=request)
            if request < client_errors:
                path, status = "/search", 404
            elif request < client_errors + server_errors:
                path, status = "/orders", 503
            else:
                path, status = "/health", 200
            rows.append(f"{timestamp.isoformat()},GET,{path},{status},512\n")
    return (HEADER + "".join(rows)).encode()


def _ordinary_windows(count: int, *, vary_counts: bool = False) -> bytes:
    rows = []
    for window in range(count):
        timestamp = START + pd.Timedelta(minutes=5 * window)
        requests = 2 if vary_counts and window % 2 else 1
        rows.extend([f"{timestamp.isoformat()},GET,/health,200,\n"] * requests)
    return (HEADER + "".join(rows)).encode()


def _metrics(app: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in app.metric}


def test_demo_workflow_reuses_fits_and_invalidates_results(monkeypatch):
    calls = []
    detect = anomaly.detect_isolation_forest
    cluster = anomaly.cluster_windows

    def track_isolation(*args, **kwargs):
        calls.append("isolation")
        return detect(*args, **kwargs)

    def track_clustering(*args, **kwargs):
        calls.append("clustering")
        return cluster(*args, **kwargs)

    monkeypatch.setattr(anomaly, "detect_isolation_forest", track_isolation)
    monkeypatch.setattr(anomaly, "cluster_windows", track_clustering)
    app = AppTest.from_file(APP).run()
    app.button(key="load_demo").click().run()
    _enter_anomalies(app)
    assert any("8,836 valid" in item.value for item in app.caption)
    assert not calls

    app.button(key="run_detection").click().run()
    assert not app.exception
    assert calls == ["isolation", "clustering"]
    assert _metrics(app)["Analyzed windows"] == "36"
    assert _metrics(app)["Flagged windows"] == "2"
    assert _metrics(app)["Percentage flagged"] == "5.56%"
    assert len(app.dataframe[0].value) == 2
    assert len(app.dataframe[1].value) == int(_metrics(app)["Observed requests"])
    assert any("explained variance" in caption.value for caption in app.caption)

    app.selectbox(key="anomaly_metric").select("client_error_rate").run()
    assert not app.exception
    assert calls == ["isolation", "clustering"]
    assert "client_error_rate" in app.dataframe[0].value

    app.selectbox(key="anomaly_algorithm").select(K_MEANS).run()
    assert not app.metric
    assert "ml_results" not in app.session_state
    assert calls == ["isolation", "clustering"]
    app.button(key="run_detection").click().run()
    assert not app.exception
    assert calls == ["isolation", "clustering", "clustering"]
    assert _metrics(app)["Flagged windows"] == "2"

    app.switch_page("views/about.py").run()
    assert not app.exception
    assert app.title[0].value == "About LogLens"
    assert "dataset" in app.session_state
    assert "ml_results" in app.session_state

    app.switch_page("views/analytics.py").run()
    app.button(key="explore_anomalies").click().run()
    assert app.selectbox(key="anomaly_algorithm").value == K_MEANS
    assert _metrics(app)["Flagged windows"] == "2"
    assert calls == ["isolation", "clustering", "clustering"]

    app.switch_page("views/home.py").run()
    _upload(app, _ordinary_windows(3))
    assert "ml_results" not in app.session_state
    assert not app.metric


def test_synthetic_upload_reveals_error_rate_anomalies_and_exports_report(monkeypatch):
    download_button = st.download_button
    downloads = {}

    def capture_download(*args, **kwargs):
        downloads[kwargs["file_name"]] = kwargs["data"]
        return download_button(*args, **kwargs)

    monkeypatch.setattr(st, "download_button", capture_download)
    app = _upload(AppTest.from_file(APP).run(), _synthetic_errors())
    app.button(key="run_detection").click().run()
    assert not app.exception
    assert _metrics(app)["Analyzed windows"] == "39"
    assert _metrics(app)["Flagged windows"] == "2"

    server_spike = START + pd.Timedelta(minutes=195)
    app.selectbox(key="anomaly_window").select(server_spike).run()
    app.selectbox(key="anomaly_metric").select("server_error_rate").run()
    assert not app.exception
    assert (
        _metrics(app)["Observed requests"] == _metrics(app)["Typical requests"] == "20"
    )
    assert _metrics(app)["Server error rate"] == "85.00%"
    assert any(
        "Server error rate was higher than usual" in item.value for item in app.markdown
    )
    related = app.dataframe[1].value
    assert related["timestamp"].dt.floor("5min").eq(server_spike).all()
    assert related["status_code"].eq(503).sum() == 17

    timeline, pca = [
        json.loads(chart.proto.spec)["data"] for chart in app.get("plotly_chart")
    ]
    activity, baseline, flags = timeline
    assert activity["name"] == "Server error rate"
    assert None in activity["y"]
    assert baseline["line"]["dash"] == "dash"
    assert baseline["y"] == [0.0, 0.0]
    assert set(flags["y"]) == {0.0, 0.85}
    assert pca[-1]["name"] == "Flagged window"

    exported = pd.read_csv(StringIO(downloads["loglens-anomalies.csv"]()))
    assert len(exported) == 2
    assert exported["algorithm"].eq("Isolation Forest").all()
    assert exported["request_count"].eq(20).all()
    assert exported["server_error_rate"].max() == 0.85
    assert exported["baseline_server_error_rate"].eq(0.0).all()


def test_insufficient_windows_hides_detection_and_links_analytics():
    app = _upload(AppTest.from_file(APP).run(), _ordinary_windows(3))

    assert not app.exception
    assert "at least 8" in app.info[0].value
    assert not app.button
    assert not app.metric
    assert "ml_results" not in app.session_state


def test_constant_data_shows_a_reason():
    app = _upload(AppTest.from_file(APP).run(), _ordinary_windows(8))
    app.button(key="run_detection").click().run()

    assert not app.exception
    assert "varies across windows" in app.warning[0].value
    assert not app.metric
    assert "ml_results" not in app.session_state


def test_no_flags_and_no_pca_with_one_varying_feature():
    app = _upload(AppTest.from_file(APP).run(), _ordinary_windows(8, vary_counts=True))
    app.selectbox(key="anomaly_algorithm").select(K_MEANS).run()
    app.button(key="run_detection").click().run()

    assert not app.exception
    assert _metrics(app)["Analyzed windows"] == "8"
    assert _metrics(app)["Flagged windows"] == "0"
    assert "flagged no windows" in app.info[0].value
    assert "at least two varying features" in app.info[1].value
    assert app.get("download_button")[0].proto.disabled
    assert not app.dataframe


def test_execution_error_replaces_stale_results(monkeypatch):
    app = _upload(AppTest.from_file(APP).run(), _synthetic_errors())
    app.button(key="run_detection").click().run()
    assert "ml_results" in app.session_state

    def fail_detection(*args, **kwargs):
        raise RuntimeError("Synthetic model failure")

    monkeypatch.setattr(anomaly, "detect_isolation_forest", fail_detection)
    app.button(key="run_detection").click().run()

    assert not app.exception
    assert "Detection could not finish" in app.error[0].value
    assert not app.metric
    assert "ml_results" not in app.session_state


def test_missing_dataset_can_return_home():
    app = AppTest.from_file(APP).run().switch_page("views/anomalies.py").run()
    assert not app.exception
    assert app.subheader[0].value == "No dataset loaded"
    assert not app.metric
    app.button[0].click().run()
    assert app.title[0].value == "See beyond the logs."


def test_duration_dataset_runs_detection_and_shows_durations():
    rows = []
    for window in range(12):
        count = 30 if window == 11 else 6
        duration = 800 if window == 11 else 40
        for request in range(count):
            stamp = START + pd.Timedelta(minutes=5 * window, seconds=request)
            rows.append(f"{stamp.isoformat()},GET,/api,200,256,{duration + request}\n")
    csv_bytes = (
        "timestamp,method,path,status_code,response_bytes,duration_ms\n" + "".join(rows)
    ).encode()

    app = _upload(AppTest.from_file(APP).run(), csv_bytes)
    app.button(key="run_detection").click().run()

    assert not app.exception
    assert _metrics(app)["Analyzed windows"] == "12"
    assert int(_metrics(app)["Flagged windows"]) >= 1
    assert "duration_ms" in app.dataframe[1].value.columns
    assert any("duration" in item.value.lower() for item in app.markdown)
