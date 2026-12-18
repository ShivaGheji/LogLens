# LogLens

**See beyond the logs.**  
LogLens is a minimalistic historical HTTP server log analytics and anomaly detection web application combining Python, Machine Learning (AIML), and Data Mining & Business Intelligence (DMBI).

---

## 1. Overview and Problem Statement

Raw HTTP access logs (Apache, Nginx, and legacy server traces) are verbose text files that are difficult to inspect manually when diagnosing traffic spikes, broken endpoints, or elevated HTTP error rates.

LogLens solves this without external databases, APIs, or complex infrastructure by converting raw `.log`, `.txt`, and structured `.csv` access logs into a normalized UTC dataset in memory, presenting interactive operational analytics, and applying unsupervised machine learning over five-minute time windows to highlight unusual server behavior for investigation.

---

## 2. Implemented Features

LogLens has **four pages**:

1. **Home (`views/home.py`)**
   - Drag-and-drop file upload (`.log`, `.txt`, `.csv`, up to 25 MB) with UTF-8 validation.
   - Automatic alias matching and an interactive **Map CSV columns** form when a CSV uses non-standard header names.
   - One-click **Try demo dataset** loader for the bundled NASA July 1995 trace (`8,836` records).
   - Explicit line-by-line rejection reporting (showing original 1-based line numbers and reasons without discarding invalid rows silently).
   - Preserves the active dataset if a subsequent upload fails.
2. **Analytics (`views/analytics.py`)**
   - Dataset summary (filename, byte size, valid/rejected counts, UTC time range).
   - Filters for UTC date range (`From` / `Through`), HTTP method, and HTTP status class (`1xx`–`5xx`).
   - Four KPI cards: **Total requests**, **HTTP errors**, **Error rate**, and **Known response bytes**.
   - Interactive Plotly visualizations: **Request activity** time series, **HTTP status mix** donut chart, and **Top endpoints** horizontal bar chart.
   - Sortable **Endpoint statistics** and **Parsed logs** tables, plus **Download cleaned CSV**.
3. **Anomalies (`views/anomalies.py`)**
   - Five-minute UTC window aggregation with algorithm selection: **Isolation Forest** or **K-Means distance-based detection**.
   - Summary KPIs (**Analyzed windows**, **Flagged windows**, **Percentage flagged**).
   - **Anomaly timeline** with historical median reference line, gap preservation, and diamond anomaly markers across selectable metrics (`request_count`, `client_error_rate`, `server_error_rate`).
   - **Investigation** panel and **Related requests** drill-down table for any flagged window, with plain-language statistical observations.
   - **Behavior clusters** 2D PCA scatter plot showing K-Means clusters and explained variance.
   - Expandable **Methodology and limitations** guide and **Download anomaly report** CSV export.
4. **About (`views/about.py`)**
   - Explains the workflow, machine learning methods, NASA demo provenance, privacy, and limitations. Available before loading a dataset.
   - Includes a compact author profile.

All pages share the Omarchy-inspired interface, with native Streamlit components and minimal CSS (`assets/style.css`). The native themes are **Rosé Pine Dawn** and **Ristretto**, with self-hosted **IBM Plex Sans** and **JetBrains Mono** fonts (`static/fonts/`).

---

## 3. Architecture and Data Flow

Business logic in `core/` is strictly separated from the Streamlit UI in `views/`:

```text
Raw File (.log / .txt / .csv) or Bundled Demo CSV
        │
        ▼
core/parser.py :: parse_logs()
  ├── Validated DataFrame (UTC timestamps, method, path, status_code, response_bytes, optional duration_ms)
  └── ParseReport (total, valid, rejected counts + line-level reasons)
        │
        ├──► st.session_state["dataset"] (tagged with SHA-256 fingerprint)
        │
        ├──► core/analytics.py ──► views/analytics.py (KPIs, charts, tables, cleaned CSV export)
        │
        └──► core/anomaly.py   ──► views/anomalies.py
               ├── aggregate_windows() -> 5-min UTC windows
               ├── detect_isolation_forest() / cluster_windows() + PCA
               ├── calculate_baseline() + describe_anomalies()
               └── requests_in_window() -> drill-down & anomaly CSV export
```

- **Session state & caching:** Datasets are stored per browser session in `st.session_state["dataset"]` with a `(source, name, sha256)` fingerprint. Stale ML results (`ml_results`) and selected windows (`anomaly_window`) are cleared automatically when the dataset or algorithm changes, avoiding unnecessary model reruns and cross-session data leakage.

---

## 4. Folder Structure

```text
LogLens/
├── app.py                     # Streamlit entrypoint, navigation, branding, footer
├── pyproject.toml             # Project metadata, runtime/dev dependencies, pytest config
├── requirements.txt           # Locked runtime dependencies for Streamlit Community Cloud
├── uv.lock                    # Reproducible dependency lockfile
├── .streamlit/
│   └── config.toml            # Server limits, fonts, Rosé Pine Dawn & Ristretto themes
├── assets/
│   ├── style.css              # Minimal CSS overrides
│   ├── about.css              # About page styling
│   ├── icons/                 # Lucide outline SVG icons and license
│   └── logos/                 # Adaptive LogLens SVG wordmarks, icons, and favicon
├── static/
│   └── fonts/                 # Self-hosted IBM Plex Sans & JetBrains Mono WOFF2 fonts + licenses
├── core/
│   ├── parser.py              # Log & CSV parsing, normalization, and validation
│   ├── analytics.py           # Filtering, KPIs, time-series & endpoint aggregations
│   └── anomaly.py             # 5-min windowing, Isolation Forest, K-Means, PCA, baselines
├── views/
│   ├── home.py                # Upload & demo loader page
│   ├── analytics.py           # Server analytics dashboard page
│   ├── anomalies.py           # Anomaly detection & investigation page
│   ├── about.py               # Project, methods, limitations, and author
│   └── branding.py            # Branding assets and public links
├── data/
│   ├── nasa_july_1995_demo.csv# Sanitized 8,836-record NASA July 1995 sample
│   └── README.md              # Input schema and demo provenance
├── powerbi/
│   ├── nasa_july_1995_cleaned.csv # Cleaned CSV export for Power BI Desktop
│   └── README.md              # Power Query ETL, DAX measures, and parity verification guide
├── docs/
│   ├── anomaly.md             # Anomaly engine technical specification
│   ├── design.md              # UI/UX and theme specification
│   └── design-reference/      # Figma reference screenshots
├── tests/                     # Unit and Streamlit AppTest integration tests
├── AGENTS.md                  # Engineering guidelines and constraints
└── PLAN.md                    # Milestone implementation plan
```

---

## 5. Technology Stack

- **Python** `>=3.12` (verified in `.venv` on Python `3.14.10`)
- **Streamlit** `1.68.0` — multi-page web UI and `AppTest` UI test harness
- **Pandas** `3.1.2` & **NumPy** `2.5.5` — data normalization, filtering, and window aggregation
- **Scikit-learn** `1.10.0` — `StandardScaler`, `IsolationForest`, `KMeans`, and `PCA`
- **Plotly** `7.2.0` — interactive time-series, donut, bar, and PCA scatter charts
- **Pytest** `9.2.0` — automated unit and UI testing
- **uv** — environment and lockfile management

---

## 6. Local Setup Using `uv`

1. Clone the repository and enter the project folder:
   ```bash
   git clone <your-repo-url>
   cd LogLens
   ```
2. Install locked dependencies (including `pytest` for local testing):
   ```bash
   uv sync --locked
   ```
3. Launch the Streamlit application:
   ```bash
   uv run streamlit run app.py
   ```
4. Open the local URL shown in the terminal (typically `http://localhost:8501`).

---

## 7. Usage Instructions

1. **Load data on Home:** Upload a sanitized `.log`, `.txt`, or `.csv` file (up to 25 MB), or click **Try demo dataset** to load the NASA July 1995 trace. Review any rejected rows in the expandable report, then click **Continue to analytics**.
2. **Explore traffic on Analytics:** Filter by UTC date range, HTTP method, or status class (`1xx`–`5xx`). Inspect the KPI cards, charts, endpoint statistics, and parsed logs, or export the filtered dataset via **Download cleaned CSV**.
3. **Investigate unusual windows on Anomalies:** Choose **Isolation Forest** or **K-Means distance-based detection** and click **Run detection**. Switch timeline metrics, select a flagged window to inspect its statistical observation and underlying requests, view the 2D PCA behavior clusters, or export the results via **Download anomaly report**.

---

## 8. Supported Log Formats and CSV Schema

See [data/README.md](data/README.md) for full details.

- **Access logs (`.log`, `.txt`):** Apache/Nginx Common and Combined HTTP access log formats, plus compatible NASA HTTP access logs (including legacy two-part `GET` requests). Timestamps use explicit UTC offsets.
- **Structured CSV (`.csv`):** UTF-8 text with a header and one physical line per record. Standard column names and common aliases (such as `datetime`, `url`, `status`, `bytes`, `latency_ms`) are matched automatically, and unrecognized headers can be mapped interactively on the Home page:

| Column | Required | Description |
| --- | --- | --- |
| `timestamp` | Yes | ISO 8601 timestamp with seconds, access-log date with UTC offset, or `GMT` HTTP date (naive timestamps treated as UTC) |
| `method` | Yes | Valid HTTP method token (e.g., `GET`, `POST`, `HEAD`) |
| `path` | Yes | Path starting with `/`, HTTP(S) URL, `*`, or `CONNECT` authority |
| `status_code` | Yes | Integer HTTP status code (`100`–`599`) |
| `response_bytes` | Yes | Non-negative integer up to `9223372036854775807`, or blank/`-` for missing |
| `duration_ms` | No | Finite non-negative duration in milliseconds, or blank/`-` for missing |

---

## 9. Public Dataset Source

- **Bundled sample:** [`data/nasa_july_1995_demo.csv`](data/nasa_july_1995_demo.csv)
- **Source:** NASA Kennedy Space Center HTTP trace (`NASA_access_log_Jul95.gz`) from the [Internet Traffic Archive NASA-HTTP collection](https://ita.ee.lbl.gov/html/contrib/NASA-HTTP.html).
- **Coverage:** Consecutive source lines 1–8,837 (`1995-07-01 04:00:01Z` to `06:59:56Z`). Source line 6,035 was rejected for an invalid HTTP request line, leaving `8,836` valid records, `94` missing byte counts, and `752` anonymized endpoint IDs (`/endpoint/0001`–`/endpoint/0752`).

---

## 10. Machine Learning Algorithms and Limitations

See [docs/anomaly.md](docs/anomaly.md) for the mathematical and implementation specification.

- **Windowing & feature scaling:** Requests are grouped into five-minute UTC windows (`aggregate_windows`). Features include `request_count`, `client_error_rate`, `server_error_rate`, `total_response_bytes` (only when all requests in a window report byte counts), and optional `median_duration_ms` / `p95_duration_ms` (when at least 8 windows have ≥ 5 measurements covering ≥ 80% of requests). Incomplete and constant features are excluded, and remaining features are scaled with `StandardScaler`.
- **Isolation Forest:** Unsupervised tree ensemble (`random_state=42`, `contamination=0.05`). Displayed scores negate `score_samples` so larger values indicate more unusual windows.
- **K-Means distance-based detection:** Clusters standardized windows (`n_clusters=3`, capped by distinct feature vectors) and flags Euclidean centroid distances strictly above the 95th percentile.
- **PCA:** Projects standardized features onto 2 principal components (`pc1`, `pc2`) for visualization when at least 2 varying complete features exist.
- **Limitations:**
  - Requires at least `8` populated five-minute windows and at least `1` complete, varying feature.
  - Scores are relative to the loaded dataset (not calibrated probabilities, forecasts, or labeled ground-truth accuracy).
  - Baseline observations compare against the loaded sample's median and IQR thresholds (`max(1.5 × IQR, minimum_change)`); flagged windows are statistical observations, not confirmed attacks or root causes.
  - A rare traffic pattern in K-Means can form its own cluster and therefore have a small centroid distance.

---

## 11. Power BI Dashboard Instructions

The DMBI Power BI deliverables are in [`powerbi/`](powerbi/README.md):

- [`powerbi/nasa_july_1995_cleaned.csv`](powerbi/nasa_july_1995_cleaned.csv) — cleaned 8,836-record CSV ready for Power BI Desktop import.
- [`powerbi/README.md`](powerbi/README.md) — step-by-step Power Query M transformations, DAX measures (`Total Requests`, `HTTP Errors`, `Error Rate`, `Known Response Bytes`), recommended visuals, slicer configuration, single-page layout, and metric parity checks against LogLens Analytics.

*(No `.pbix` binary file is generated in this repository.)*

---

## 12. Test Commands and Verified Results

Run the full automated test suite, including the core engines and all four Streamlit pages.

```bash
uv run pytest -v
```

**Latest verified test result:** **93 passed** with `uv run --no-cache --no-sync pytest -v`.

---

## 13. Deployment Preparation (Streamlit Community Cloud)

`requirements.txt` is exported directly from the locked runtime dependencies in `uv.lock` (excluding dev-only packages):

```bash
uv export --no-cache --locked --no-dev --no-hashes --format requirements-txt -o requirements.txt
```

To deploy manually after pushing your approved changes to GitHub:
1. Open [Streamlit Community Cloud](https://share.streamlit.io/).
2. Select your GitHub repository, branch (`main`), and main file path (`app.py`).
3. Ensure Python `3.12+` is selected in Advanced Settings (Streamlit Community Cloud installs dependencies from `requirements.txt` automatically).

---

## 14. Known Limitations

- **Historical batch analysis only:** Designed for on-demand inspection of uploaded logs, not real-time streaming or live server tailing.
- **Upload & memory bounds:** Uploads are capped at 25 MB (`.streamlit/config.toml`), and datasets are held in per-session memory (`st.session_state`) without persistent storage.
- **Timeline metric selector:** On the Anomalies page, the timeline chart plots `request_count`, `client_error_rate`, or `server_error_rate`; when `duration_ms` is present, it is used in ML scoring, baseline observations, and the Related requests table, but not as a selectable timeline chart series.
- **No external ground-truth labels:** Anomaly detection is unsupervised; no precision/recall or accuracy metrics are claimed.
