# LogLens anomaly engine

## Window features

`aggregate_windows(requests)` takes the normalized parser DataFrame and groups requests into five-minute UTC windows. The index is `window_start`. Each window includes its start and ends immediately before the next five-minute boundary. The output contains only windows with recorded requests. Gaps remain visible as gaps in the timestamps because a gap could mean idle traffic or missing logs. Detection covers the windows with recorded traffic.

| Feature | Calculation and coverage |
| --- | --- |
| `request_count` | Count all requests in the window. |
| `client_error_rate`, `server_error_rate` | Divide the number of 4xx or 5xx responses by the number of requests with known HTTP status codes. Rates are fractions and are missing when no status codes are known. |
| `total_response_bytes`, `known_byte_count` | Sum known byte counts and report how many requests supplied them. Zero stays zero. A window with no measured byte counts has a missing total. A partial total is visible in the window table but excluded from model and baseline comparisons. |
| `median_duration_ms`, `p95_duration_ms` | Summarize finite, non-negative measured durations. A window needs at least five measurements covering at least 80% of its requests. The columns appear when at least eight windows qualify. Other windows keep missing duration summaries. |

The models require eight populated windows and at least one feature with complete coverage and variation across those windows. The engine drops incomplete and constant feature columns and reports which features it used. All populated windows can then be scored together with their observed measurements. `StandardScaler` centers and scales the numerical features so that bytes and milliseconds cannot dominate distance solely because of their units. [StandardScaler documentation](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html)

## Detectors and visualization

- `detect_isolation_forest(windows)` fits an unsupervised forest using `random_state=42`. Random tree splits tend to isolate unusual observations in fewer steps. The initial contamination setting is 5% and sets the cutoff on the fitted sample. Ties at the cutoff can leave fewer flags. LogLens reverses the sign of scikit-learn's raw score so larger displayed scores mean more unusual behavior. Scores are relative to the fitted sample. [Isolation Forest documentation](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html)
- `cluster_windows(windows)` groups similar windows around centroids with K-Means in standardized feature space. The default is three clusters and the engine reduces that count when there are fewer distinct feature vectors. Each window receives its cluster label and Euclidean distance to its assigned centroid. By default, distances strictly above the fitted 95th percentile are flagged, with numerical ties treated as ties. Use `distance_percentile=None` to return clusters and distances without flags. A rare pattern can form its own cluster and have a short centroid distance. [K-Means documentation](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html)
- The clustering result includes a PCA table with `pc1`, `pc2`, and the K-Means cluster label, alongside explained variances and variance ratios for the two components. PCA projects the standardized features onto directions that capture as much variance as possible for a two-dimensional plot. Anomaly flags come from the detectors. The PCA fields are unavailable when only one varying feature is usable. [PCA documentation](https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.PCA.html)

## Historical comparison and investigation

`calculate_baseline(history)` takes an aggregated reference period and reports the median and interquartile range for each comparable feature. The interquartile range is the difference between the 75th and 25th percentiles. A difference is reported when its absolute size exceeds the larger of `1.5 × IQR` and a minimum change. The minimum is five percentage points for error rates. For other features it is the greater of one unit and 20% of the median. Use a relevant historical period when one is available. Using the same sample gives a descriptive reference for that sample.

`describe_anomalies(windows, flags, baseline)` returns one observation per flagged window. It identifies features above or below their baseline threshold using original units. The observations describe measured differences. `requests_in_window(requests, window_start)` returns the original normalized requests in that span for investigation.

The bundled demo has no latency measurements. The synthetic tests supply measured durations and inject a traffic spike and a slow, error-heavy window. They check detection on that constructed input. [Anomaly tests](../tests/test_anomaly.py)

## Verify with the bundled demo

Run this from the repository root. The window counts should add up to 8,836 requests across 36 UTC windows. The PCA output should have one row per window.

```bash
uv run --no-cache --no-sync python - <<'PY'
from pathlib import Path

from core.anomaly import aggregate_windows, cluster_windows, detect_isolation_forest
from core.parser import parse_logs

source = Path("data/nasa_july_1995_demo.csv")
requests, _ = parse_logs(source.read_text(encoding="utf-8"), source.name)
windows = aggregate_windows(requests)
isolation = detect_isolation_forest(windows)
clustering = cluster_windows(windows)
print(windows["request_count"].sum(), len(windows))
print(isolation["windows"].loc[lambda scores: scores["is_anomaly"]])
print(clustering["projection"].head())
PY
```
