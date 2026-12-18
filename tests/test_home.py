from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"
COMMON_LOG = (
    b'192.0.2.1 - - [01/Jul/2025:00:00:01 +0000] "GET /health HTTP/1.1" 200 10\n'
)
CSV_LOG = b"timestamp,method,path,status_code,response_bytes\n2025-07-01T00:00:01Z,GET,/health,200,10\n"


@pytest.mark.parametrize(
    ("filename", "content", "mime_type"),
    [
        ("access.LOG", COMMON_LOG, "text/plain"),
        ("access.txt", COMMON_LOG, "text/plain"),
        ("access.csv", CSV_LOG, "text/csv"),
    ],
)
def test_native_uploader_loads_supported_files(filename, content, mime_type):
    app = AppTest.from_file(APP).run()
    uploader = app.file_uploader(key="home_upload")
    assert uploader.allowed_type == [".log", ".txt", ".csv"]
    assert uploader.proto.max_upload_size_mb == 25

    uploader.set_value((filename, content, mime_type)).run()

    assert not app.exception
    assert app.success[0].value == "Loaded 1 of 1 records."
    dataset = app.session_state["dataset"]
    assert dataset["metadata"] == {
        "name": filename,
        "size_bytes": len(content),
        "source": "upload",
    }
    assert dataset["frame"]["path"].tolist() == ["/health"]
    assert dataset["report"]["rejected_records"] == 0


def test_partial_upload_shows_report_and_survives_navigation():
    app = AppTest.from_file(APP).run()
    app.file_uploader(key="home_upload").set_value(
        ("mixed.log", COMMON_LOG + b"bad line\n", "text/plain")
    ).run()

    assert not app.exception
    assert app.success[0].value == "Loaded 1 of 2 records."
    assert app.warning[0].value == "Rejected 1 of 2 records."
    assert app.dataframe[0].value["line_number"].tolist() == [2]

    app.button(key="continue_analytics").click().run()
    assert not app.exception
    assert app.title[0].value == "Server analytics"
    assert app.text[0].value == "mixed.log"

    app.switch_page("views/anomalies.py").run()
    assert not app.exception
    assert app.title[0].value == "Anomaly detection"
    assert app.text[0].value == "mixed.log"

    app.switch_page("views/home.py").run()
    assert app.success[0].value == "Loaded 1 of 2 records."
    assert app.session_state["dataset"]["report"]["rejected_records"] == 1


def test_about_is_available_without_a_dataset():
    app = AppTest.from_file(APP).run().switch_page("views/about.py").run()

    assert not app.exception
    assert app.title[0].value == "About LogLens"
    assert "dataset" not in app.session_state
    assert any("sanitized July 1995 sample" in item.value for item in app.markdown)


def test_demo_replaces_active_upload_and_clears_only_stale_results():
    app = AppTest.from_file(APP).run()
    app.file_uploader(key="home_upload").set_value(
        ("access.log", COMMON_LOG, "text/plain")
    ).run()
    app.session_state["ml_results"] = "upload result"

    app.run()
    assert app.session_state["ml_results"] == "upload result"
    app.button(key="load_demo").click().run()

    assert not app.exception
    assert app.success[0].value == "Loaded 8,836 of 8,836 records."
    assert app.session_state["dataset"]["metadata"]["source"] == "demo"
    assert "ml_results" not in app.session_state

    app.session_state["ml_results"] = "demo result"
    app.button(key="load_demo").click().run()
    assert app.session_state["ml_results"] == "demo result"

    app.file_uploader(key="home_upload").set_value(
        ("access.log", COMMON_LOG, "text/plain")
    ).run()
    assert app.session_state["dataset"]["metadata"]["source"] == "upload"
    assert "ml_results" not in app.session_state


def test_failed_upload_reports_the_problem_and_preserves_the_active_dataset():
    app = AppTest.from_file(APP).run()
    app.file_uploader(key="home_upload").set_value(
        ("bad.log", b"bad line\n", "text/plain")
    ).run()
    assert not app.exception
    assert app.error[0].value == "This file contains no valid requests."
    assert app.warning[0].value == "Rejected 1 of 1 records."
    assert "dataset" not in app.session_state

    app.button(key="load_demo").click().run()
    app.session_state["ml_results"] = "demo result"
    app.file_uploader(key="home_upload").set_value(
        ("malformed.csv", b"date,body\n", "text/csv")
    ).run()
    assert "Missing required columns" in app.error[0].value
    assert app.session_state["dataset"]["metadata"]["source"] == "demo"
    assert app.session_state["ml_results"] == "demo result"


def test_oversized_upload_is_rejected_before_parsing():
    app = AppTest.from_file(APP).run()
    oversized = b"x" * (25 * 1024**2 + 1)
    app.file_uploader(key="home_upload").set_value(
        ("large.log", oversized, "text/plain")
    ).run()

    assert not app.exception
    assert app.error[0].value == "Choose a file that is 25 MB or smaller."
    assert "dataset" not in app.session_state


@pytest.mark.parametrize(
    ("filename", "content", "mime_type", "message"),
    [
        ("invalid_utf8.log", b"\xff\xfeinvalid", "text/plain", "UTF-8"),
        ("unsupported_content.log", b'{"a": 1}\n', "text/plain", "no valid requests"),
        (
            "header_only.csv",
            b"timestamp,method,path,status_code,response_bytes\n",
            "text/csv",
            "no valid requests",
        ),
    ],
)
def test_invalid_encoding_content_and_empty_csv_report_errors(
    filename, content, mime_type, message
):
    app = AppTest.from_file(APP).run()
    app.button(key="load_demo").click().run()
    app.file_uploader(key="home_upload").set_value((filename, content, mime_type)).run()

    assert not app.exception
    assert message in app.error[0].value
    assert app.session_state["dataset"]["metadata"]["source"] == "demo"


def test_custom_csv_prompts_for_column_mapping_and_loads():
    app = AppTest.from_file(APP).run()
    custom_csv = b"ts,verb,uri,code,size\n2025-07-01T00:00:00Z,GET,/mapped,200,64\n"
    app.file_uploader(key="home_upload").set_value(
        ("custom.csv", custom_csv, "text/csv")
    ).run()

    assert not app.exception
    assert "pending_csv_mapping" in app.session_state
    form_key = next(
        box.key for box in app.selectbox if box.key and box.key.startswith("csv_mapping_")
    ).rsplit("_", 1)[0]
    for field, column in (
        ("timestamp", "ts"),
        ("method", "verb"),
        ("path", "uri"),
        ("status_code", "code"),
        ("response_bytes", "size"),
    ):
        app.selectbox(key=f"{form_key}_{field}").select(column)
    app.button(key=f"FormSubmitter:{form_key}-Load mapped CSV").click().run()

    assert not app.exception
    assert "pending_csv_mapping" not in app.session_state
    assert app.success[0].value == "Loaded 1 of 1 records."
    assert app.session_state["dataset"]["frame"]["path"].tolist() == ["/mapped"]
