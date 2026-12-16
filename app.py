import streamlit as st

st.set_page_config(page_title="LogLens", layout="wide")

page = st.navigation(
    [
        st.Page("views/home.py", title="Home", icon=":material/home:", default=True),
        st.Page("views/analytics.py", title="Analytics", icon=":material/bar_chart:"),
        st.Page("views/anomalies.py", title="Anomalies", icon=":material/monitor_heart:"),
    ],
    position="top",
)
page.run()
