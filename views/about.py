"""Present LogLens, its methods, data, and author."""

import streamlit as st

from views.branding import ASSETS, NASA_SOURCE, icon, social_links

st.html(ASSETS / "about.css")

with (
    st.container(horizontal_alignment="center"),
    st.container(key="loglens_about", width=960, gap="small"),
):
    st.html('<p class="loglens-eyebrow">The project</p>')
    st.title("About LogLens", anchor=False)
    st.markdown(
        "Raw access logs tell you what happened one request at a time, but make patterns "
        "hard to see. LogLens turns historical HTTP logs into structured records, traffic "
        "summaries, and unusual time windows you can investigate. It analyzes files on "
        "demand rather than monitoring a live server.",
        width=600,
    )

    st.divider()
    st.header("How it works", anchor=False)
    steps = (
        (
            "Parse →",
            "scan",
            "Structure raw HTTP access logs into a clean, usable dataset.",
        ),
        (
            "Analyze →",
            "chart",
            "Understand server activity, response codes and request patterns.",
        ),
        (
            "Detect",
            "activity",
            "Find unusual behavior in historical traffic with machine learning.",
        ),
    )
    for column, (label, icon_name, description) in zip(
        st.columns(3), steps, strict=True
    ):
        with column:
            st.html(
                f'<h3 class="loglens-about-step">{icon(icon_name)}{label}</h3>'
                f"<p>{description}</p>"
            )

    st.divider()
    stack, limitations = st.columns(2, gap="large")
    with stack:
        st.header("Under the hood", anchor=False)
        st.markdown(
            ":gray-badge[Python] :gray-badge[Streamlit] :gray-badge[Pandas] "
            ":gray-badge[NumPy] :gray-badge[scikit-learn] :gray-badge[Plotly]"
        )
        st.subheader("Machine learning", anchor=False)
        st.markdown(
            "**Isolation Forest.** Flags windows that are easier to isolate from the rest "
            "of the dataset using random splits.\n\n"
            "**K-Means.** Groups windows with similar traffic patterns. Windows far from "
            "their assigned cluster center may be unusual.\n\n"
            "**PCA.** Projects several traffic measurements into two dimensions so clusters "
            "can be visualized. It does not flag anomalies on its own."
        )
    with limitations:
        st.header("Data and limitations", anchor=False)
        st.markdown(
            "**Formats.** Apache, compatible Nginx, and NASA-style access logs, plus "
            "structured CSV. Accepted extensions are `.log`, `.txt`, and `.csv`.\n\n"
            "**Data source.** The bundled demo is a sanitized July 1995 sample of the "
            f"Internet Traffic Archive’s [NASA HTTP traces]({NASA_SOURCE}).\n\n"
            "**Privacy.** Sanitize logs before uploading. Remove credentials, personal "
            "information, and sensitive production data.\n\n"
            "**Interpreting flags.** Detection compares five-minute windows in your dataset. "
            "Small or unrepresentative samples can make flags less useful. Investigate "
            "flagged windows before drawing conclusions about incidents or their causes."
        )

    st.divider()
    st.header("Behind the project", anchor=False)
    st.html(
        '<div class="loglens-profile"><span class="loglens-avatar" aria-hidden="true">S</span>'
        "<div><h3>Shiva Gheji</h3><p>MCA Student · Aspiring Backend Engineer</p>"
        "<p>Interested in backend engineering, developer tools and building practical software.</p>"
        f"{social_links()}</div></div>"
    )
