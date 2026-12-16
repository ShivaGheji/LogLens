# LogLens input formats and demo data

## Access logs

Use `.log` or `.txt` for Apache or Nginx Common and Combined access logs. The July 1995 NASA trace uses a compatible Common layout. Each line starts with the client, ident and user fields, followed by a bracketed timestamp, a quoted request, the HTTP status and the response byte count. Combined adds a quoted referrer and user agent. The parser uses the timestamp's explicit UTC offset and accepts legacy two-part `GET` requests.

## Structured CSV

Save the file as comma-separated UTF-8 text with a header and one physical line per record. Header names are case-sensitive. The columns can appear in any order, and extra named columns are ignored. Quote values that include commas. Embedded line breaks in fields are unsupported.

| Column | Required | Accepted values |
| --- | --- | --- |
| `timestamp` | Yes | ISO 8601 date and time with seconds, such as `2025-02-01T10:30:00-04:00`. A space can replace `T`. Fractional seconds can have up to six digits. A missing UTC offset is interpreted as UTC. |
| `method` | Yes | An HTTP method token such as `GET` or `HEAD`. Case is preserved. |
| `path` | Yes | A path starting with `/`, an absolute HTTP(S) URL, `*`, or an authority for `CONNECT`. |
| `status_code` | Yes | A three-digit integer from `100` through `599`. |
| `response_bytes` | Yes | A non-negative integer through `9223372036854775807`. A blank field or `-` means missing. A zero byte count stays zero. |
| `duration_ms` | No | A finite non-negative number in milliseconds. A blank field or `-` means missing. |

The normalized DataFrame uses UTC timestamps, string methods and paths, and nullable integers for status and byte count. It includes nullable floating-point `duration_ms` when the CSV header supplies it. The parser removes query strings, fragments and the authority from absolute URLs. It uses `[authority]` for `CONNECT` targets and preserves percent encoding in paths.

`core.parser.parse_logs(text, filename)` accepts decoded text and returns the DataFrame and a report. The report counts every data line and gives the original one-based line number and first validation error for each rejected record. The CSV header is excluded from the counts. Blank lines among records are rejected. An unsupported extension, an empty or whitespace-only file, or an invalid CSV header raises `ValueError`. A valid CSV header by itself gives an empty DataFrame with zero counts.

## NASA July 1995 demo

[`nasa_july_1995_demo.csv`](nasa_july_1995_demo.csv) contains real HTTP requests from the NASA Kennedy Space Center website. Jim Dumoulin collected the trace, and Martin Arlitt and Carey Williamson contributed it to the Internet Traffic Archive. The archive permits redistribution and asks that analysis focus on general traffic patterns. [NASA-HTTP archive entry](https://ita.ee.lbl.gov/html/contrib/NASA-HTTP.html)

The source was `NASA_access_log_Jul95.gz`, retrieved from the [GitHub mirror of the archive](https://github.com/greymd/NASA-HTTP/blob/main/NASA_access_log_Jul95.gz). The compressed file's SHA-256 is `199109ed0f273e095da6ccd5fc9dc4cd8bb58daa06d62135e62090fea9d27488`.

The sample uses consecutive source lines 1–8,837, covering the first three hours of July 1, 1995 in the trace's local time (`00:00:00` through `02:59:59` at UTC−04:00). The parser rejected source line 6,035 because the HTTP request line was invalid. The CSV contains the remaining 8,836 records in their original order, from `04:00:01Z` through `06:59:56Z`. It preserves 94 missing byte counts as blank fields. The source did not supply durations.

To reproduce the sample, decompress the archive, parse the first 8,837 lines with `parse_logs`, then assign each distinct normalized path an ID in order of first appearance (`/endpoint/0001`, `/endpoint/0002`, and so on). Export the five resulting columns with UTC timestamps. The sample omits original client hosts, addresses, ident and user fields, and URL query strings. Endpoint IDs preserve repeated visits to the same normalized path while withholding the original path names. The mapping is excluded from the repository.
