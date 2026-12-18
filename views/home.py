"""Load and validate the active LogLens dataset."""

from hashlib import sha256
from pathlib import Path

import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

from core.parser import CSV_COLUMN_ALIASES, CSVMappingRequired, ParseReport, parse_logs

MAX_UPLOAD_MB = 25
DEMO_FILE = Path(__file__).resolve().parents[1] / "data" / "nasa_july_1995_demo.csv"
EXAMPLE_LOG = """10:30:00  GET   /products  200  2048
10:30:01  GET   /search    404   128
10:30:02  POST  /orders    201   512"""


def _queue_upload() -> None:
    st.session_state["upload_changed"] = True


def _load_dataset(
    name: str, data: bytes, source: str, *, column_mapping: dict[str, str] | None = None
) -> None:
    st.session_state.pop("dataset_issue", None)
    fingerprint = (source, name, sha256(data).hexdigest(), tuple(sorted((column_mapping or {}).items())))
    active = st.session_state.get("dataset")
    if active is not None and active["fingerprint"] == fingerprint:
        st.session_state.pop("pending_csv_mapping", None)
        return

    try:
        frame, report = parse_logs(data.decode("utf-8"), name, column_mapping=column_mapping)
    except CSVMappingRequired as error:
        st.session_state["pending_csv_mapping"] = {
            "headers": error.headers,
            "suggested": error.suggested,
            "message": str(error),
        }
        return
    except UnicodeDecodeError:
        st.session_state["dataset_issue"] = {
            "message": "Save the file as UTF-8 text and try again."
        }
        return
    except ValueError as error:
        st.session_state["dataset_issue"] = {"message": str(error)}
        return

    if frame.empty:
        st.session_state["dataset_issue"] = {
            "message": "This file contains no valid requests.",
            "report": report,
        }
        return

    st.session_state["dataset"] = {
        "frame": frame,
        "metadata": {"name": name, "size_bytes": len(data), "source": source},
        "report": report,
        "fingerprint": fingerprint,
    }
    st.session_state.pop("pending_csv_mapping", None)
    st.session_state.pop("ml_results", None)


def _process_selection(upload: UploadedFile | None, load_demo: bool) -> None:
    upload_changed = st.session_state.pop("upload_changed", False)
    if load_demo or upload_changed:
        st.session_state.pop("pending_csv_mapping", None)
    if load_demo:
        try:
            with st.spinner("Loading the NASA demo dataset…"):
                _load_dataset(DEMO_FILE.name, DEMO_FILE.read_bytes(), "demo")
        except OSError:
            st.session_state["dataset_issue"] = {
                "message": "The bundled demo file could not be read."
            }
    elif upload_changed:
        if upload is None:
            st.session_state.pop("dataset_issue", None)
        elif upload.size > MAX_UPLOAD_MB * 1024**2:
            st.session_state["dataset_issue"] = {
                "message": "Choose a file that is 25 MB or smaller."
            }
        else:
            with st.spinner("Parsing your access log…"):
                _load_dataset(upload.name, upload.getvalue(), "upload")


def _show_csv_mapping(upload: UploadedFile | None) -> None:
    pending = st.session_state.get("pending_csv_mapping")
    if upload is None or pending is None:
        return

    headers = pending["headers"]
    form_key = f"csv_mapping_{upload.file_id}"
    with st.form(form_key):
        st.subheader("Map CSV columns", anchor=False)
        st.caption(pending["message"])
        st.caption("Select sizes in bytes and durations in milliseconds.")
        columns = st.columns(2)
        selected = {}
        for index, field in enumerate(CSV_COLUMN_ALIASES):
            suggested = pending["suggested"].get(field)
            optional = field == "duration_ms"
            source = columns[index % 2].selectbox(
                f"{field} (optional)" if optional else field,
                headers,
                index=headers.index(suggested) if suggested else None,
                key=f"{form_key}_{field}",
                placeholder="Leave unmapped" if optional else "Choose a column",
            )
            if source is not None:
                selected[field] = source
        submitted = st.form_submit_button("Load mapped CSV", type="primary")

    if submitted:
        _load_dataset(upload.name, upload.getvalue(), "upload", column_mapping=selected)
        if "pending_csv_mapping" not in st.session_state:
            st.rerun()


def _show_rejections(report: ParseReport, label: str) -> None:
    rejected = report["rejected_records"]
    if not rejected:
        return
    st.warning(f"Rejected {rejected:,} of {report['total_records']:,} records.")
    with st.expander(label):
        if rejected > 100:
            st.caption(f"Showing the first 100 of {rejected:,} rejected records.")
        st.dataframe(
            report["rejections"][:100],
            hide_index=True,
            column_config={"line_number": "Line", "reason": "Reason"},
        )


def _show_load_status() -> None:
    issue = st.session_state.get("dataset_issue")
    active = st.session_state.get("dataset")
    if issue is not None:
        st.error(issue["message"])
        if "report" in issue:
            _show_rejections(issue["report"], "Rejected records from the selected file")

    if active is not None:
        report = active["report"]
        metadata = active["metadata"]
        source = "NASA demo" if metadata["source"] == "demo" else "Upload"
        st.success(
            f"Loaded {report['valid_records']:,} of {report['total_records']:,} records."
        )
        st.text(
            f"Active dataset · {source} · {metadata['name']} · {metadata['size_bytes']:,} bytes"
        )
        _show_rejections(report, "Rejected records in the active dataset")
        if st.button(
            "Continue to analytics",
            key="continue_analytics",
            type="primary",
            icon=":material/arrow_forward:",
        ):
            st.switch_page("views/analytics.py")


with st.container(horizontal_alignment="center"), st.container(width=960, gap="medium"):
    with st.container(gap="small", key="loglens_hero"):
        st.markdown("`HTTP log analytics · Machine learning`", text_alignment="center")
        st.title("See beyond the logs.", anchor=False, text_alignment="center")
        st.markdown(
            "Turn raw server logs into meaningful insights. Understand traffic, "
            "investigate errors and discover unusual server behavior.",
            text_alignment="center",
        )

    intake = st.container(key="home_intake")
    upload_column, preview_column = intake.columns([1.2, 1], gap="small", border=True)
    with upload_column:
        upload = st.file_uploader(
            "Drop your access log here",
            type=["log", "txt", "csv"],
            max_upload_size=MAX_UPLOAD_MB,
            key="home_upload",
            on_change=_queue_upload,
        )
        st.caption(
            "Apache or Nginx Common and Combined logs, compatible NASA HTTP logs, or structured CSV."
        )
        load_demo = st.button(
            "Try demo dataset",
            key="load_demo",
            type="tertiary",
            icon=":material/arrow_forward:",
        )

    with preview_column:
        st.markdown("**`example_access.log`**")
        st.code(EXAMPLE_LOG, language="text", wrap_lines=True)
        st.caption("Illustrative, abbreviated records.")

    _process_selection(upload, load_demo)
    _show_csv_mapping(upload)
    _show_load_status()

    st.subheader("How it works", anchor=False, divider=True)
    steps = [
        ("Parse", "Structure raw HTTP access logs into a usable dataset."),
        ("Analyze", "Explore server activity, response codes and request patterns."),
        (
            "Detect",
            "Find unusual behavior in historical traffic with machine learning.",
        ),
    ]
    workflow = st.container(key="home_workflow")
    for column, (label, description) in zip(
        workflow.columns(3, border=True), steps, strict=True
    ):
        with column:
            st.markdown(f"**{label}**")
            st.write(description)

    with st.container(key="home_privacy", horizontal_alignment="center"):
        st.warning(
            "**Use sanitized logs.** Avoid uploading credentials, personal information or sensitive production data.",
            icon=":material/shield:",
            width=920,
        )
