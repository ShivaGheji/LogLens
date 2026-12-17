import numpy as np
import pandas as pd
import pytest

from core.anomaly import (
    aggregate_windows,
    calculate_baseline,
    cluster_windows,
    describe_anomalies,
    detect_isolation_forest,
    requests_in_window,
)

START = pd.Timestamp("2025-07-01T00:00:00Z")
INJECTED_WINDOWS = pd.DatetimeIndex(
    [START + pd.Timedelta(minutes=290), START + pd.Timedelta(minutes=295)]
)


def make_requests(rows):
    timestamps, statuses, byte_counts, durations = zip(*rows, strict=True)
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime(timestamps, format="ISO8601", utc=True),
            "method": pd.array(["GET"] * len(rows), dtype="string"),
            "path": pd.array(["/api"] * len(rows), dtype="string"),
            "status_code": pd.array(statuses, dtype="Int64"),
            "response_bytes": pd.array(byte_counts, dtype="Int64"),
            "duration_ms": pd.array(durations, dtype="Float64"),
        }
    )


@pytest.fixture
def synthetic_requests():
    """Create 58 ordinary windows, a traffic spike, and a slow, error-heavy window."""
    rows = []
    for window in range(60):
        start = START + pd.Timedelta(minutes=5 * window)
        count = 150 if window == 58 else 20 + 2 * (window % 5)
        server_errors = 25 if window == 59 else int(window % 11 == 0)
        client_errors = window % 3
        duration_base = 900 if window == 59 else 50 + 4 * (window % 6)
        for request in range(count):
            status = 503 if request < server_errors else 200
            if server_errors <= request < server_errors + client_errors:
                status = 404
            rows.append(
                (
                    start + pd.Timedelta(seconds=request),
                    status,
                    1000 + 150 * (window % 5) + 25 * (request % 4),
                    duration_base + 2 * (request % 8),
                )
            )
    return make_requests(rows)


def test_aggregation_boundaries_gaps_and_missing_features():
    requests = make_requests(
        [
            ("2025-07-01T00:15:00Z", None, 0, None),
            ("2025-07-01T00:04:59.999999Z", 404, 8, 20),
            ("2025-07-01T00:05:00Z", 503, None, None),
            ("2025-07-01T00:00:00Z", 200, None, 10),
            ("2025-07-01T00:04:00Z", None, 0, None),
        ]
    )
    windows = aggregate_windows(requests)

    assert windows.index.name == "window_start"
    assert windows.index.tolist() == [
        START + pd.Timedelta(minutes=minutes) for minutes in [0, 5, 15]
    ]
    assert windows["request_count"].tolist() == [3, 1, 1]
    assert windows["client_error_rate"].iloc[:2].tolist() == [0.5, 0.0]
    assert windows["server_error_rate"].iloc[:2].tolist() == [0.0, 1.0]
    assert pd.isna(windows["server_error_rate"].iloc[2])
    assert windows["known_byte_count"].tolist() == [2, 0, 1]
    assert windows["total_response_bytes"].iloc[0] == 8
    assert pd.isna(windows["total_response_bytes"].iloc[1])
    assert windows["total_response_bytes"].iloc[2] == 0
    assert "median_duration_ms" not in windows.columns

    selected = requests_in_window(requests, "2025-07-01T05:30:00+05:30")
    pd.testing.assert_frame_equal(selected, requests.loc[[1, 3, 4]])
    selected.loc[1, "status_code"] = 200
    assert requests.at[1, "status_code"] == 404
    assert requests_in_window(requests, "2025-07-01T00:10:00Z").empty
    with pytest.raises(ValueError, match="five-minute boundary"):
        requests_in_window(requests, "2025-07-01T00:04:00Z")


def test_large_byte_counts_remain_exact():
    requests = make_requests(
        [(START, 200, size, None) for size in [2**63 - 1, 5, None]]
    )
    assert aggregate_windows(requests).at[START, "total_response_bytes"] == 2**63 + 4


def test_duration_features_require_enough_measurements_and_windows(synthetic_requests):
    requests = synthetic_requests.copy()
    measured_sometimes = requests["timestamp"].dt.floor("5min").eq(START)
    requests.loc[measured_sometimes, "duration_ms"] = np.inf
    requests.loc[measured_sometimes.idxmax(), "duration_ms"] = -3
    second_window = (
        requests["timestamp"].dt.floor("5min").eq(START + pd.Timedelta(minutes=5))
    )
    requests.loc[requests.index[second_window][-5:], "duration_ms"] = pd.NA
    fifth_window = (
        requests["timestamp"].dt.floor("5min").eq(START + pd.Timedelta(minutes=20))
    )
    requests.loc[requests.index[fifth_window][-6:], "duration_ms"] = pd.NA
    sixth_window = (
        requests["timestamp"].dt.floor("5min").eq(START + pd.Timedelta(minutes=25))
    )
    requests.loc[requests.index[sixth_window][-4:], "duration_ms"] = pd.NA

    windows = aggregate_windows(requests)
    insufficient = windows.iloc[[0, 1, 4]]
    assert insufficient[["median_duration_ms", "p95_duration_ms"]].isna().all().all()
    assert pd.notna(windows["median_duration_ms"].iloc[5])
    assert windows["median_duration_ms"].iloc[-1] == pytest.approx(906)
    assert windows["p95_duration_ms"].iloc[-1] == pytest.approx(914)
    assert "median_duration_ms" not in aggregate_windows(
        synthetic_requests.loc[
            synthetic_requests["timestamp"].lt(START + pd.Timedelta(minutes=35))
        ]
    )
    result = detect_isolation_forest(windows)
    assert "median_duration_ms" not in result["feature_columns"]
    assert "p95_duration_ms" not in result["feature_columns"]


def test_isolation_forest_flags_injected_windows_with_higher_scores(synthetic_requests):
    windows = aggregate_windows(synthetic_requests)
    result = detect_isolation_forest(windows)
    scored = result["windows"]

    assert len(result["feature_columns"]) == 6
    assert scored.index.equals(windows.index)
    assert scored.shape == (60, 2)
    assert scored["is_anomaly"].dtype == bool
    assert np.isfinite(scored["anomaly_score"]).all()
    assert scored.loc[INJECTED_WINDOWS, "is_anomaly"].all()
    assert (
        scored.loc[INJECTED_WINDOWS, "anomaly_score"].min()
        > scored.iloc[:-2]["anomaly_score"].median()
    )
    pd.testing.assert_frame_equal(scored, detect_isolation_forest(windows)["windows"])


def test_kmeans_outputs_clusters_distances_and_pca(synthetic_requests):
    windows = aggregate_windows(synthetic_requests)
    result = cluster_windows(windows)
    clustered = result["windows"]
    projection = result["projection"]

    assert clustered.shape == (60, 3)
    assert clustered["cluster_label"].nunique() == 3
    assert clustered["centroid_distance"].ge(0).all()
    assert result["distance_threshold"] == pytest.approx(
        np.percentile(clustered["centroid_distance"], 95)
    )
    assert projection is not None
    assert projection.columns.tolist() == ["pc1", "pc2", "cluster_label"]
    assert projection.index.equals(windows.index)
    assert projection.shape == (60, 3)
    assert np.isfinite(projection[["pc1", "pc2"]]).all().all()
    pd.testing.assert_series_equal(
        projection["cluster_label"], clustered["cluster_label"]
    )
    variance = result["explained_variance"]
    ratios = result["explained_variance_ratio"]
    assert variance is not None and variance[0] >= variance[1] > 0
    assert ratios is not None and 0 < ratios[1] <= ratios[0] < 1
    assert sum(ratios) <= 1


def test_distance_flags_injected_windows_with_one_centroid(synthetic_requests):
    windows = aggregate_windows(synthetic_requests)
    clustered = cluster_windows(windows, n_clusters=1)["windows"]

    assert clustered.loc[INJECTED_WINDOWS, "is_anomaly"].all()
    ordinary_distance = clustered.iloc[:-2]["centroid_distance"].median()
    assert (
        clustered.loc[INJECTED_WINDOWS, "centroid_distance"].min() > ordinary_distance
    )

    unflagged = cluster_windows(windows, distance_percentile=None)
    assert unflagged["distance_threshold"] is None
    assert "is_anomaly" not in unflagged["windows"]
    flagged = cluster_windows(windows)["windows"]
    pd.testing.assert_frame_equal(
        unflagged["windows"], flagged.drop(columns="is_anomaly")
    )


def test_clustering_caps_cluster_count_and_handles_one_varying_feature():
    requests = make_requests(
        [
            (START + pd.Timedelta(minutes=5 * window), 200, None, None)
            for window in range(8)
            for _ in range(1 + window % 2)
        ]
    )
    windows = aggregate_windows(requests)
    result = cluster_windows(windows)

    assert result["feature_columns"] == ("request_count",)
    assert result["windows"]["cluster_label"].nunique() == 2
    assert result["windows"]["centroid_distance"].tolist() == pytest.approx([0] * 8)
    assert not result["windows"]["is_anomaly"].any()
    assert result["projection"] is None
    assert result["explained_variance"] is None
    assert result["explained_variance_ratio"] is None
    assert detect_isolation_forest(windows)["feature_columns"] == ("request_count",)

    one_cluster = cluster_windows(windows, n_clusters=1)["windows"]
    assert one_cluster["centroid_distance"].tolist() == pytest.approx([1] * 8)
    assert not one_cluster["is_anomaly"].any()


@pytest.mark.parametrize("detector", [detect_isolation_forest, cluster_windows])
def test_detectors_reject_insufficient_and_constant_windows(detector):
    requests = make_requests(
        [
            (START + pd.Timedelta(minutes=5 * window), 200, 30, None)
            for window in range(8)
        ]
    )
    for sample in [requests.iloc[:0], requests.iloc[:7]]:
        with pytest.raises(ValueError, match="at least 8 populated"):
            detector(aggregate_windows(sample))
    with pytest.raises(ValueError, match="varies across windows"):
        detector(aggregate_windows(requests))


def test_baseline_observations_compare_only_available_features(synthetic_requests):
    requests = synthetic_requests.copy()
    spike = requests["timestamp"].dt.floor("5min").eq(INJECTED_WINDOWS[0])
    requests.loc[requests.index[spike][0], "response_bytes"] = pd.NA
    windows = aggregate_windows(requests)
    history = windows.iloc[:-2]
    baseline = calculate_baseline(history)
    result = detect_isolation_forest(windows)
    observations = describe_anomalies(
        windows, result["windows"]["is_anomaly"], baseline
    )

    assert baseline.at["request_count", "median"] == 24
    assert baseline.at["request_count", "difference_threshold"] == 6
    assert baseline.at["server_error_rate", "difference_threshold"] == 0.05
    assert "total_response_bytes" not in result["feature_columns"]
    assert (
        "total_response_bytes"
        not in observations.at[INJECTED_WINDOWS[0], "differing_features"]
    )
    spike_observation = observations.at[INJECTED_WINDOWS[0], "observation"]
    assert "Request count was higher than usual (150 versus 24)" in spike_observation
    assert (
        "server_error_rate"
        in observations.at[INJECTED_WINDOWS[1], "differing_features"]
    )
    assert (
        "median_duration_ms"
        in observations.at[INJECTED_WINDOWS[1], "differing_features"]
    )


def test_investigation_keeps_each_flagged_window_even_without_a_substantial_change(
    synthetic_requests,
):
    windows = aggregate_windows(synthetic_requests)
    flags = pd.Series(False, index=windows.index)
    flags.iloc[0] = True

    observations = describe_anomalies(
        windows, flags, calculate_baseline(windows.iloc[:1])
    )
    assert observations.index.tolist() == [START]
    assert observations.at[START, "differing_features"] == ()
    assert "baseline threshold" in observations.at[START, "observation"]


def test_anomaly_engine_validates_parameters_timestamps_and_flag_alignment(
    synthetic_requests,
):
    windows = aggregate_windows(synthetic_requests)
    with pytest.raises(ValueError, match="at least one cluster"):
        cluster_windows(windows, n_clusters=0)
    with pytest.raises(ValueError, match="between 0 and 100"):
        cluster_windows(windows, distance_percentile=101)
    with pytest.raises(ValueError, match="one anomaly flag per time window"):
        describe_anomalies(
            windows, pd.Series([True], index=[START]), calculate_baseline(windows)
        )
    with pytest.raises(ValueError, match="valid window start"):
        requests_in_window(synthetic_requests, "NaT")

    missing_timestamp = synthetic_requests.iloc[:2].copy()
    missing_timestamp.loc[0, "timestamp"] = pd.NaT
    with pytest.raises(ValueError, match="needs a timestamp"):
        aggregate_windows(missing_timestamp)
