"""Model unusual behavior in five-minute windows of normalized HTTP requests."""

from datetime import datetime
from typing import TypedDict

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

WINDOW_FREQUENCY = "5min"
MIN_WINDOWS = 8
RANDOM_STATE = 42
FEATURE_LABELS = {
    "request_count": "Request count",
    "client_error_rate": "Client error rate",
    "server_error_rate": "Server error rate",
    "total_response_bytes": "Response byte total",
    "median_duration_ms": "Median response duration",
    "p95_duration_ms": "95th-percentile response duration",
}
ERROR_RATE_FEATURES = ("client_error_rate", "server_error_rate")
DURATION_FEATURES = ("median_duration_ms", "p95_duration_ms")


class IsolationResult(TypedDict):
    """Isolation Forest scores and the features used to calculate them."""

    windows: pd.DataFrame
    feature_columns: tuple[str, ...]


class ClusterResult(TypedDict):
    """K-Means output, optional distance threshold, and PCA visualization data."""

    windows: pd.DataFrame
    feature_columns: tuple[str, ...]
    distance_threshold: float | None
    projection: pd.DataFrame | None
    explained_variance: tuple[float, float] | None
    explained_variance_ratio: tuple[float, float] | None


def aggregate_windows(requests: pd.DataFrame) -> pd.DataFrame:
    """Aggregate observed requests by UTC window start, leaving time gaps absent.

    Error rates use known status codes. Byte totals sum known counts and stay
    missing when no byte counts were reported. Duration summaries require at
    least eight windows with five measured durations and 80% coverage each.
    """
    starts = _window_starts(requests)
    request_count = starts.groupby(starts).size()
    status = requests["status_code"].where(requests["status_code"].between(100, 599))
    known_status_count = status.groupby(starts).count()
    rate_denominator = known_status_count.where(known_status_count.gt(0))

    bytes_grouped = requests["response_bytes"].astype(object).groupby(starts)
    windows = pd.DataFrame(
        {
            "request_count": request_count,
            "client_error_rate": status.between(400, 499).groupby(starts).sum()
            / rate_denominator,
            "server_error_rate": status.between(500, 599).groupby(starts).sum()
            / rate_denominator,
            "total_response_bytes": bytes_grouped.sum(min_count=1),
            "known_byte_count": bytes_grouped.count(),
        }
    )

    if "duration_ms" in requests:
        duration = requests["duration_ms"]
        duration = duration.where(np.isfinite(duration) & duration.ge(0))
        durations_grouped = duration.groupby(starts)
        measured = durations_grouped.count()
        enough_duration = measured.ge(5) & measured.ge(0.8 * request_count)
        if enough_duration.sum() >= MIN_WINDOWS:
            summary = durations_grouped.quantile([0.5, 0.95]).unstack()
            summary.columns = list(DURATION_FEATURES)
            windows = windows.join(summary.where(enough_duration, axis=0))
    return windows


def detect_isolation_forest(
    windows: pd.DataFrame, *, contamination: float = 0.05
) -> IsolationResult:
    """Score unusual windows with Isolation Forest, using a 5% initial cutoff.

    Higher scores indicate more unusual behavior. The returned flag uses the
    fitted cutoff and equal scores at the cutoff can leave fewer flags.
    """
    scaled, columns = _standardize(windows)
    model = IsolationForest(contamination=contamination, random_state=RANDOM_STATE).fit(
        scaled
    )
    scores = -model.score_samples(scaled)
    result = pd.DataFrame(
        {"anomaly_score": scores, "is_anomaly": scores > -model.offset_},
        index=windows.index,
    )
    return {"windows": result, "feature_columns": columns}


def cluster_windows(
    windows: pd.DataFrame,
    *,
    n_clusters: int = 3,
    distance_percentile: float | None = 95,
) -> ClusterResult:
    """Cluster standardized windows and optionally flag unusually large distances.

    A flag requires a distance above the chosen percentile. Use None to disable
    flagging. PCA returns two coordinates when at least two usable features exist.
    """
    if n_clusters < 1:
        raise ValueError("K-Means requires at least one cluster.")
    if distance_percentile is not None and not 0 <= distance_percentile <= 100:
        raise ValueError("The distance percentile must be between 0 and 100.")

    scaled, columns = _standardize(windows)
    distinct = len(np.unique(scaled, axis=0))
    model = KMeans(
        n_clusters=min(n_clusters, distinct), random_state=RANDOM_STATE, n_init=10
    )
    labels = model.fit_predict(scaled)
    distances = np.linalg.norm(scaled - model.cluster_centers_[labels], axis=1)
    clusters = pd.DataFrame(
        {"cluster_label": labels, "centroid_distance": distances}, index=windows.index
    )

    threshold = None
    if distance_percentile is not None:
        threshold = float(np.percentile(distances, distance_percentile))
        ties = np.isclose(distances, threshold, rtol=1e-9, atol=1e-12)
        clusters["is_anomaly"] = (distances > threshold) & ~ties

    projection = None
    variance = None
    variance_ratio = None
    if scaled.shape[1] >= 2:
        pca = PCA(n_components=2, svd_solver="full")
        coordinates = pca.fit_transform(scaled)
        projection = pd.DataFrame(
            coordinates, columns=["pc1", "pc2"], index=windows.index
        )
        projection["cluster_label"] = labels
        variance = (
            float(pca.explained_variance_[0]),
            float(pca.explained_variance_[1]),
        )
        variance_ratio = (
            float(pca.explained_variance_ratio_[0]),
            float(pca.explained_variance_ratio_[1]),
        )

    return {
        "windows": clusters,
        "feature_columns": columns,
        "distance_threshold": threshold,
        "projection": projection,
        "explained_variance": variance,
        "explained_variance_ratio": variance_ratio,
    }


def calculate_baseline(history: pd.DataFrame) -> pd.DataFrame:
    """Return historical medians, interquartile ranges, and comparison thresholds.

    The threshold is 1.5 times the interquartile range with a minimum of five
    percentage points for rates. For other features, the minimum is the greater
    of one unit and 20% of the median.
    """
    values = _comparable_features(history).dropna(axis="columns", how="all")
    baseline = pd.DataFrame(
        {
            "median": values.median(),
            "iqr": values.quantile(0.75) - values.quantile(0.25),
        }
    )
    minimum = (0.2 * baseline["median"].abs()).clip(lower=1)
    minimum.loc[minimum.index.isin(ERROR_RATE_FEATURES)] = 0.05
    baseline["difference_threshold"] = (1.5 * baseline["iqr"]).clip(lower=minimum)
    return baseline.rename_axis("feature")


def describe_anomalies(
    windows: pd.DataFrame, is_anomaly: pd.Series, baseline: pd.DataFrame
) -> pd.DataFrame:
    """Describe substantial deviations for every flagged window with aligned flags."""
    flags = is_anomaly.reindex(windows.index)
    if flags.isna().any():
        raise ValueError("Supply one anomaly flag per time window.")

    flagged = _comparable_features(windows).loc[flags]
    descriptions = []
    for _, observed in flagged.iterrows():
        differences = (observed - baseline["median"]).dropna()
        substantial = differences.abs().gt(
            baseline.loc[differences.index, "difference_threshold"]
        )
        changes = differences.loc[substantial]
        observations = []
        for feature, change in changes.items():
            direction = "higher" if change > 0 else "lower"
            actual = _format_value(feature, observed[feature])
            typical = _format_value(feature, baseline.at[feature, "median"])
            observations.append(
                f"{FEATURE_LABELS[feature]} was {direction} than usual ({actual} versus {typical})."
            )
        descriptions.append(
            {
                "differing_features": tuple(changes.index),
                "observation": " ".join(observations)
                or "No comparable feature crossed its baseline threshold.",
            }
        )
    return pd.DataFrame(
        descriptions, columns=["differing_features", "observation"], index=flagged.index
    )


def requests_in_window(
    requests: pd.DataFrame, window_start: datetime | str
) -> pd.DataFrame:
    """Return the original normalized rows in the selected five-minute UTC window."""
    start = pd.Timestamp(window_start)
    if pd.isna(start):
        raise ValueError("Select a valid window start timestamp.")
    start = (
        start.tz_localize("UTC") if start.tzinfo is None else start.tz_convert("UTC")
    )
    if start != start.floor(WINDOW_FREQUENCY):
        raise ValueError("Select a window start aligned to a five-minute boundary.")
    return requests.loc[_window_starts(requests).eq(start)].copy()


def _window_starts(requests: pd.DataFrame) -> pd.Series:
    timestamps = requests["timestamp"]
    if timestamps.isna().any():
        raise ValueError("Every request needs a timestamp to assign its time window.")
    return (
        timestamps.dt.tz_convert("UTC")
        .dt.floor(WINDOW_FREQUENCY)
        .rename("window_start")
    )


def _comparable_features(windows: pd.DataFrame) -> pd.DataFrame:
    columns = [column for column in FEATURE_LABELS if column in windows]
    values = windows.loc[:, columns].astype(float)
    complete_bytes = windows["known_byte_count"].eq(windows["request_count"])
    values["total_response_bytes"] = values["total_response_bytes"].where(
        complete_bytes
    )
    return values.where(np.isfinite(values))


def _standardize(windows: pd.DataFrame) -> tuple[np.ndarray, tuple[str, ...]]:
    if len(windows) < MIN_WINDOWS:
        raise ValueError(
            f"Anomaly models require at least {MIN_WINDOWS} populated five-minute windows."
        )

    values = _comparable_features(windows)
    complete_and_varying = values.notna().all() & values.nunique().gt(1)
    values = values.loc[:, complete_and_varying]
    if values.shape[1] == 0:
        raise ValueError(
            "Anomaly models require a feature with complete measurements that varies across windows."
        )

    # Rescale before calculating variance so even very large finite values can be standardized.
    scaled = StandardScaler().fit_transform(values / values.abs().max())
    return scaled, tuple(values.columns)


def _format_value(feature: str, value: float) -> str:
    if feature in ERROR_RATE_FEATURES:
        return f"{value:.1%}"
    if feature in DURATION_FEATURES:
        return f"{value:,.2f} ms"
    return f"{value:,.2f}".rstrip("0").rstrip(".")
