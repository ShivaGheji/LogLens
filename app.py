from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
NASA_SOURCE = "https://ita.ee.lbl.gov/html/contrib/NASA-HTTP.html"

st.set_page_config(
    page_title="LogLens", page_icon=str(ASSETS / "logos" / "favicon.svg"), layout="wide"
)
st.logo(str(ASSETS / "logos" / "wordmark.svg"), size="large")
st.html(ASSETS / "style.css")

page = st.navigation(
    [
        st.Page("views/home.py", title="Home", icon=":material/home:", default=True),
        st.Page("views/analytics.py", title="Analytics", icon=":material/bar_chart:"),
        st.Page(
            "views/anomalies.py", title="Anomalies", icon=":material/monitor_heart:"
        ),
    ],
    position="top",
)
page.run()

with (
    st.container(horizontal_alignment="center"),
    st.container(
        key="loglens_footer",
        width=1200,
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ),
):
    st.markdown("**LogLens** · Historical log analysis", width="content")
    with st.container(horizontal=True, width="content", gap="xxsmall"):
        with st.popover("Documentation", type="tertiary", icon=":material/menu_book:"):
            guide = (ROOT / "data" / "README.md").read_text(encoding="utf-8")
            st.markdown(guide.partition("\n## NASA July 1995 demo")[0])
        st.link_button(
            "Dataset source",
            NASA_SOURCE,
            type="tertiary",
            icon=":material/open_in_new:",
        )
