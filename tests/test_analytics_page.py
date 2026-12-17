import json
from datetime import date
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

from core.parser import parse_logs

APP = Path(__file__).resolve().parents[1] / "app.py"
CSV = b"""timestamp,method,path,status_code,response_bytes,duration_ms
2025-07-01T00:00:00Z,GET,/alpha?token=private,200,100,30
2025-07-01T00:24:00Z,GET,/alpha,404,,
2025-07-01T00:24:03Z,GET,/health,404,5,25
2025-07-01T00:30:00Z,POST,/orders,201,40,10
2025-07-02T00:00:00Z,GET,/health,503,25,20
2025-07-02T00:10:00Z,POST,/orders,302,30,15
bad row
"""


def _load_analytics() -> AppTest:
    app = AppTest.from_file(APP).run()
    app.file_uploader(key="home_upload").set_value(
        ("traffic.csv", CSV, "text/csv")
    ).run()
    app.button(key="continue_analytics").click().run()
    assert not app.exception
    return app


def _metrics(app: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in app.metric}


def _chart_traces(app: AppTest) -> list[dict]:
    return [
        json.loads(chart.proto.spec)["data"][0] for chart in app.get("plotly_chart")
    ]


def test_filters_update_metrics_charts_tables_and_csv(monkeypatch):
    default_download_button = st.download_button
    downloads = []

    def capture_download(*args, **kwargs):
        downloads.append(kwargs["data"])
        return default_download_button(*args, **kwargs)

    monkeypatch.setattr(st, "download_button", capture_download)
    app = _load_analytics()
    assert app.text[0].value == "traffic.csv"
    assert any("6 valid · 1 rejected" in line.value for line in app.caption)
    assert any(
        "2025-07-01 00:00:00 → 2025-07-02 00:10:00" in line.value
        for line in app.markdown
    )
    assert _metrics(app) == {
        "Total requests": "6",
        "HTTP errors": "3",
        "Error rate": "50.00%",
        "Known response bytes": "200 B",
    }
    activity, status, ranking = _chart_traces(app)
    assert sum(activity["y"]) == 6
    assert status["values"] == [0, 2, 1, 2, 1]
    assert ranking["x"] == [2, 2, 2]
    assert len(app.dataframe[1].value) == 6

    app.date_input(key="analytics_start").set_value(date(2025, 7, 1)).run()
    app.date_input(key="analytics_end").set_value(date(2025, 7, 1)).run()
    assert _metrics(app)["Total requests"] == "4"
    app.selectbox(key="analytics_method").select("GET").run()
    assert _metrics(app)["Total requests"] == "3"
    app.selectbox(key="analytics_status").select("4xx").run()

    assert not app.exception
    assert _metrics(app) == {
        "Total requests": "2",
        "HTTP errors": "2",
        "Error rate": "100.00%",
        "Known response bytes": "5 B",
    }
    activity, status, ranking = _chart_traces(app)
    assert activity["y"] == [2]
    assert status["values"] == [0, 0, 0, 2, 0]
    assert ranking["y"] == ["/alpha", "/health"]
    assert ranking["x"] == [1, 1]
    assert app.dataframe[0].value["client_errors"].tolist() == [1, 1]
    assert app.dataframe[0].value["error_rate"].tolist() == [1.0, 1.0]
    assert app.dataframe[1].value["status_code"].tolist() == [404, 404]

    downloaded, report = parse_logs(downloads[-1](), "loglens-cleaned.csv")
    assert report["valid_records"] == 2
    assert downloaded["path"].tolist() == ["/alpha", "/health"]
    assert downloaded["response_bytes"].isna().tolist() == [True, False]
    assert downloaded["duration_ms"].isna().tolist() == [True, False]

    app.button(key="explore_anomalies").click().run()
    assert not app.exception
    assert app.title[0].value == "Anomaly detection"
    assert any("6 valid · 1 rejected" in line.value for line in app.caption)
    assert len(app.session_state["dataset"]["frame"]) == 6


def test_empty_filter_results_and_reversed_dates():
    app = _load_analytics()
    app.selectbox(key="analytics_status").select("1xx").run()

    assert not app.exception
    assert _metrics(app)["Total requests"] == "0"
    assert "No requests match" in app.info[0].value
    assert not app.get("plotly_chart")
    assert not app.dataframe
    assert app.get("download_button")[0].proto.disabled

    app.date_input(key="analytics_start").set_value(date(2025, 7, 2)).run()
    app.date_input(key="analytics_end").set_value(date(2025, 7, 1)).run()
    assert not app.exception
    assert "start of the date range" in app.error[0].value
    assert app.get("download_button")[0].proto.disabled


def test_analytics_without_a_dataset_links_back_home():
    app = AppTest.from_file(APP).run().switch_page("views/analytics.py").run()

    assert not app.exception
    assert any(heading.value == "No dataset loaded" for heading in app.subheader)
    assert not app.metric
    app.button[0].click().run()
    assert app.title[0].value == "See beyond the logs."


def test_missing_bytes_shows_dash_and_switching_datasets_resets_filters():
    no_bytes = b"timestamp,method,path,status_code,response_bytes,duration_ms\n2025-07-01T00:00:00Z,GET,/ok,200,,\n"
    app = AppTest.from_file(APP).run()
    app.file_uploader(key="home_upload").set_value(
        ("nobytes.csv", no_bytes, "text/csv")
    ).run()
    app.button(key="continue_analytics").click().run()

    assert not app.exception
    assert _metrics(app)["Known response bytes"] == "—"
    assert json.loads(app.dataframe[1].proto.columns)["duration_ms"]["hidden"] is True
    app.date_input(key="analytics_start").set_value(date(2025, 7, 1)).run()
    app.selectbox(key="analytics_method").select("GET").run()

    app.switch_page("views/home.py").run()
    app.button(key="load_demo").click().run()
    app.button(key="continue_analytics").click().run()

    assert not app.exception
    assert _metrics(app)["Total requests"] == "8,836"
