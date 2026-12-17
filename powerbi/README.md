# LogLens — Power BI & DMBI Dashboard Guide

This folder contains the cleaned public dataset export (`nasa_july_1995_cleaned.csv`) and step-by-step instructions to build and verify a matching server-analytics dashboard in **Power BI Desktop**.

> **Note:** No `.pbix` binary file is generated or included in this repository. Build the dashboard directly in Power BI Desktop using the cleaned CSV and specifications below.

---

## 1. Dataset Source

- **Cleaned CSV file:** `powerbi/nasa_july_1995_cleaned.csv` (476,570 bytes; 8,836 data rows + 1 header row).
- **Origin:** Generated directly from `data/nasa_july_1995_demo.csv` through `core.parser.parse_logs` (identical schema and values to LogLens's **Download cleaned CSV** export).
- **Upstream trace:** Public NASA Kennedy Space Center HTTP access log (`NASA_access_log_Jul95.gz`, Internet Traffic Archive, consecutive source lines 1–8,837; source line 6,035 was rejected during demo preparation due to an invalid HTTP request line).
- **Time span (UTC):** `1995-07-01 04:00:01+00:00` through `1995-07-01 06:59:56+00:00` (three hours, originally `00:00:00`–`02:59:59` UTC−04:00).
- **Sanitization:** Client hostnames/IPs, ident/user fields, query strings, and original URL path names were removed or mapped to sequential anonymized identifiers (`/endpoint/0001` through `/endpoint/0752`).

---

## 2. Column Definitions

| Column | Power BI Data Type | Description | Null / Edge Behavior |
| --- | --- | --- | --- |
| `timestamp` | Date/Time/Timezone (`datetimezone`) or UTC Date/Time | Request timestamp normalized to UTC (`YYYY-MM-DD HH:MM:SS+00:00`) | Never null (`8,836` valid timestamps) |
| `method` | Text | HTTP method token (`GET`: 8,823; `HEAD`: 12; `POST`: 1) | Never null; case-sensitive |
| `path` | Text | Sanitized endpoint path (`/endpoint/0001`–`/endpoint/0752`; 752 distinct paths) | Never null |
| `status_code` | Whole Number (`Int64`) | Three-digit HTTP response status code (`200`, `302`, `304`, `404`, etc.) | Never null; range `100`–`599` |
| `response_bytes` | Whole Number (`Int64`) | Response payload size in bytes | **94 rows are blank (`null`)**; **490 rows are `0`** (preserved as zero, not null) |

> **Why `duration_ms` is absent:** The NASA July 1995 trace does not record response latencies, so `core.parser.parse_logs` outputs the 5 core columns above.

---

## 3. Data Cleaning and ETL Steps

### Step A — Automated Python Cleaning (already applied to produce `nasa_july_1995_cleaned.csv`)
1. **Validation & rejection:** `core.parser.parse_logs` parses raw lines, validates timestamps, HTTP methods, paths, status codes (`100`–`599`), and byte counts, and rejects malformed lines (e.g., source line 6,035 in the original NASA archive).
2. **Timezone standardization:** Converts local `-0400` timestamps into **UTC**.
3. **Path normalization & sanitization:** Strips query parameters and fragments; retains anonymized endpoint IDs (`/endpoint/XXXX`).
4. **Missing-value preservation:** Keeps missing byte counts (`-` in raw logs) as blank/null rather than replacing them with `0`, preventing artificial lowering of byte averages while keeping true `0`-byte responses (such as `304 Not Modified`) as `0`.

### Step B — Power Query Transformations (applied during import in Power BI Desktop)
Inside Power Query Editor, derive the analytical attributes needed for slicing and time-series binning:
1. **UTC Timestamp parsing:** Convert `timestamp` to `Date/Time/Timezone`, then extract/convert to UTC `Date/Time` (`Timestamp UTC`) so Power BI does not shift timestamps to your local PC timezone.
2. **Date (UTC):** Extract `Date Only` from `Timestamp UTC` for date slicing.
3. **15-Minute Bucket (UTC):** Floor `Timestamp UTC` to 15-minute intervals (matching LogLens's default interval for datasets spanning ≤ 7 days) so the request activity line chart aligns with LogLens.
4. **Status Class:** Derive `1xx`, `2xx`, `3xx`, `4xx`, `5xx` from `status_code` (`Text.From(Number.IntegerDivide([status_code], 100)) & "xx"`).
5. **Sort / Reference integrity:** Keep `response_bytes` as nullable `Int64.Type` (do **not** replace `null` with `0`).

---

## 4. Power Query Import Instructions

1. Open **Power BI Desktop** → **Home** → **Get data** → **Text/CSV**.
2. Select `powerbi/nasa_july_1995_cleaned.csv`.
3. In the preview dialog:
   - **File Origin:** `65001: Unicode (UTF-8)`
   - **Delimiter:** `Comma`
   - Click **Transform Data** to open Power Query Editor.
4. Rename the query to `Requests`.
5. In the **Applied Steps** pane, replace or verify the `Changed Type` step and add the derived columns using this M snippet (or via the UI **Add Column** menu):

```powerquery
let
    Source = Csv.Document(
        File.Contents("C:\path\to\LogLens\powerbi\nasa_july_1995_cleaned.csv"),
        [Delimiter=",", Columns=5, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedColumns = Table.TransformColumnTypes(PromotedHeaders, {
        {"timestamp", type datetimezone},
        {"method", type text},
        {"path", type text},
        {"status_code", Int64.Type},
        {"response_bytes", Int64.Type}
    }),
    AddTimestampUTC = Table.AddColumn(
        TypedColumns,
        "Timestamp UTC",
        each DateTimeZone.RemoveZone(DateTimeZone.ToUtc([timestamp])),
        type datetime
    ),
    AddDateUTC = Table.AddColumn(
        AddTimestampUTC,
        "Date UTC",
        each DateTime.Date([Timestamp UTC]),
        type date
    ),
    AddBucket15m = Table.AddColumn(
        AddDateUTC,
        "Time Bucket (15m UTC)",
        each
            let
                dt = [Timestamp UTC],
                t = DateTime.Time(dt),
                mins = Time.Minute(t),
                flooredMins = Number.IntegerDivide(mins, 15) * 15
            in
                DateTime.From(DateTime.Date(dt)) + #duration(0, Time.Hour(t), flooredMins, 0),
        type datetime
    ),
    AddStatusClass = Table.AddColumn(
        AddBucket15m,
        "Status Class",
        each Text.From(Number.IntegerDivide([status_code], 100)) & "xx",
        type text
    )
in
    AddStatusClass
```

6. Click **Close & Apply**.
7. *(Optional for status-class chart completeness)*: If you want `1xx` and `5xx` (which have `0` rows in the NASA demo) to appear in legends, enable **Show items with no data** on the `Status Class` axis/legend, or use a small disconnected/lookup `StatusClasses` table (`1xx`, `2xx`, `3xx`, `4xx`, `5xx`).

---

## 5. Required DAX Measures

Create these measures in a dedicated `_Measures` table or inside the `Requests` table so Power BI calculations match `core/analytics.py` (`calculate_kpis`, `endpoint_statistics`):

```dax
Total Requests =
COUNTROWS(Requests)
```

```dax
Client Errors (4xx) =
CALCULATE(
    COUNTROWS(Requests),
    Requests[status_code] >= 400 && Requests[status_code] < 500
)
```

```dax
Server Errors (5xx) =
CALCULATE(
    COUNTROWS(Requests),
    Requests[status_code] >= 500 && Requests[status_code] <= 599
)
```

```dax
HTTP Errors =
[Client Errors (4xx)] + [Server Errors (5xx)]
```

```dax
Error Rate =
DIVIDE([HTTP Errors], [Total Requests], 0)
```
*Format `Error Rate` as Percentage with 2 decimal places (`0.00%`).*

```dax
Known Response Bytes =
SUM(Requests[response_bytes])
```

```dax
Known Response MB =
DIVIDE([Known Response Bytes], 1000000)
```
*Note: LogLens's `_format_bytes` uses SI decimal megabytes (`10^6 = 1,000,000`), so `219,714,977` bytes displays as `219.7 MB`.*

```dax
Known Response Bytes Display =
VAR RecordedCount = COUNT(Requests[response_bytes])
RETURN
    IF(
        [Total Requests] > 0 && RecordedCount = 0,
        "—",
        FORMAT(DIVIDE([Known Response Bytes], 1000000), "#,##0.0") & " MB"
    )
```
*Optional formatted measure to mirror LogLens displaying `"—"` when a filtered selection has zero recorded byte sizes (such as filtering to `4xx`, where all 46 `404` responses have blank `response_bytes`).*

---

## 6. Recommended Chart Types

| Visual | Power BI Visual Type | Axis / Values | Matches LogLens Visual |
| --- | --- | --- | --- |
| **KPI Cards (4)** | Card (or New Card) | `Total Requests`, `HTTP Errors`, `Error Rate`, `Known Response MB` (or `Known Response Bytes`) | Analytics top KPI row |
| **Request Activity** | Line chart | X-axis: `Time Bucket (15m UTC)` (Continuous); Y-axis: `Total Requests` | `Request activity` (15-minute UTC bins) |
| **HTTP Status Mix** | Donut chart | Legend: `Status Class`; Values: `Total Requests` | `HTTP status mix` |
| **Top Endpoints** | Clustered bar chart (horizontal) | Y-axis: `path` (Top N = 5 by `Total Requests`); X-axis: `Total Requests` | `Top endpoints` |
| **Endpoint Statistics** | Table | Columns: `path`, `Total Requests`, `Client Errors (4xx)`, `Server Errors (5xx)`, `Error Rate` (sorted descending by `Total Requests`) | `Endpoint statistics` table |

---

## 7. Date, Method, and Status Filters

Add three compact **Slicer** visuals across the top of the report (matching LogLens Analytics):

1. **Date Range (UTC):** Slicer using `Requests[Date UTC]` (Style: **Between**), or `Requests[Timestamp UTC]` for hour/minute precision within `1995-07-01`.
2. **HTTP Method:** Slicer using `Requests[method]` (Style: **Dropdown**; values: `GET`, `HEAD`, `POST`).
3. **Status Class:** Slicer using `Requests[Status Class]` (Style: **Dropdown**; values: `2xx`, `3xx`, `4xx`).

Configure **Format → Edit interactions** so all three slicers filter the KPI cards, Request Activity line chart, Status Mix donut, Top Endpoints bar chart, and Endpoint Statistics table.

---

## 8. Minimal Single-Page Dashboard Layout

Keep the canvas clean on a standard `16:9` (`1280 × 720`) page with thin `1 px` borders and restrained theme colors (Rosé Pine Dawn or Ristretto palette):

```text
+-----------------------------------------------------------------------+
| LogLens — Server Analytics (NASA July 1995 Demo)                      |
| [ Date UTC: Between ]   [ HTTP Method: All v ]   [ Status Class: All ]|
+------------------+------------------+----------------+----------------+
| Total Requests   | HTTP Errors      | Error Rate     | Known Bytes    |
| 8,836            | 46               | 0.52%          | 219.7 MB       |
+------------------+------------------+----------------+----------------+
| Request Activity (15-min UTC)                 | HTTP Status Mix       |
| [ Line Chart: 04:00 -> 07:00 UTC ]            | [ Donut: 2xx/3xx/4xx ]|
+-----------------------------------------------+-----------------------+
| Top 5 Endpoints (Horizontal Bar) | Endpoint Statistics (Table)        |
| /endpoint/0006 (561)             | path | Reqs | 4xx | 5xx | Err Rate |
| /endpoint/0011 (477)             | ...                                |
+----------------------------------+------------------------------------+
```

---

## 9. Verifying Parity Between Power BI and LogLens

Open LogLens (`uv run streamlit run app.py`), click **Try demo dataset** on **Home**, open **Analytics**, and verify that your Power BI page produces these exact figures:

### Check 1 — Unfiltered Full Dataset (`nasa_july_1995_cleaned.csv`)
| Metric / Breakdown | Expected Value |
| --- | --- |
| **Total Requests** | `8,836` |
| **HTTP Errors (4xx + 5xx)** | `46` (`46` client errors, `0` server errors) |
| **Error Rate** | `0.52%` (`46 / 8,836 = 0.005206`) |
| **Known Response Bytes** | `219,714,977` bytes (`219.7 MB` decimal SI) |
| **Status Class Counts** | `1xx`: `0`, `2xx`: `7,954`, `3xx`: `836`, `4xx`: `46`, `5xx`: `0` |
| **HTTP Method Counts** | `GET`: `8,823`, `HEAD`: `12`, `POST`: `1` |
| **Distinct Endpoints** | `752` |
| **Top 5 Endpoints** | `/endpoint/0006` (`561`), `/endpoint/0011` (`477`), `/endpoint/0002` (`362`), `/endpoint/0010` (`360`), `/endpoint/0033` (`321`) |
| **Hourly Request Totals (UTC)** | `04:00`: `3,565`, `05:00`: `3,003`, `06:00`: `2,268` |

### Check 2 — Filtered Parity Tests (Slicer Cross-Checks)
Apply these filters in both LogLens **Analytics** and Power BI slicers and confirm identical results:
- **Filter `method = GET`:**
  - Total Requests: `8,823`
  - HTTP Errors: `46`
  - Error Rate: `0.52%` (`46 / 8,823 = 0.005214`)
  - Known Response Bytes: `219,714,274` bytes (`219.7 MB`)
- **Filter `status_class = 4xx`:**
  - Total Requests: `46`
  - HTTP Errors: `46`
  - Error Rate: `100.00%`
  - Known Response Bytes: `0` / blank (`—` in LogLens, because none of the 46 `404` responses recorded a byte size)

---

## 10. DMBI Concepts Demonstrated

This Power BI workflow complements LogLens's Python/ML pipeline by demonstrating core **Data Mining and Business Intelligence (DMBI)** concepts:

1. **ETL (Extract, Transform, Load):** Extracting semi-structured raw server access logs (`NASA_access_log_Jul95.gz`), validating and normalizing fields in Python (`core/parser.py`), deriving analytical dimensions in Power Query (`Status Class`, `Date UTC`, `Time Bucket`), and loading a typed tabular model into Power BI.
2. **Data Cleaning & Missing-Value Semantics:** Handling malformed records explicitly (line-level rejections) and distinguishing true `0`-byte responses (`490` records, e.g., `304`) from unrecorded `null` sizes (`94` records) so aggregations remain accurate.
3. **Dimensional Modeling & Granularity:** Fact-level request grain (`1 row = 1 HTTP request`) aggregated dynamically across time (`15-min UTC` / `1-hour UTC`), endpoint (`path`), method, and status-class hierarchies.
4. **KPI Definition & DAX Semantic Layer:** Centralizing business calculations (`Total Requests`, `HTTP Errors`, `Error Rate` via safe `DIVIDE`, `Known Response Bytes`) so every visual shares consistent metric definitions.
5. **OLAP-Style Interactive Slicing & Cross-Filtering:** Filtering across time, HTTP method, and status class to isolate operational patterns (for example, confirming that all errors in this 3-hour window are `4xx` `GET` requests with unrecorded byte sizes).
6. **Descriptive BI vs. Predictive/Unsupervised ML:** Power BI covers **descriptive analytics** (what happened, traffic volumes, status mix, top endpoints), complementing LogLens's **Anomalies** page (Isolation Forest, K-Means, PCA) which flags unusual 5-minute behavior windows.
