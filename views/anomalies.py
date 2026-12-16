import streamlit as st


st.title("Anomalies", anchor=False)
dataset = st.session_state.get("dataset")
if dataset is None:
    st.info("Upload a supported access log or try the demo dataset on Home.")
    st.page_link("views/home.py", label="Go to Home")
else:
    st.text(dataset["metadata"]["name"])
    st.info(f"Dataset ready with {dataset['report']['valid_records']:,} valid requests.")
