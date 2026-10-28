"""Tests for realized-vol estimators and the HAR-RV forecast.

Estimator tests are built on simulated GBM where the true sigma is known, so
each estimator is checked for *recovery of a known parameter*, not merely for
self-consistency. The HAR tests close with PLAN.md Phase 2's actual acceptance
criterion: the forecast must beat a trailing-20d baseline on QLIKE out of
sample.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from volarb.rv import (
    TRADING_DAYS,
    HARForecaster,
    close_to_close,
    garman_klass,
    parkinson,
    qlike,
    realized_variance_from_intraday,
    rogers_satchell,
    yang_zhang,
)

ALL_OHLC_ESTIMATORS = (
    close_to_close,
    parkinson,
    garman_klass,
    rogers_satchell,
    yang_zhang,
)


# -- simulation helpers ---------------------------------------------------


def simulate_ohlc(
    *,
    days: int = 500,
    sigma: float = 0.18,
    drift: float = 0.0,
    overnight_share: float = 0.0,
    steps_per_day: int = 78,  # 6.5h of 5-min bars
    seed: int = 7,
) -> pd.DataFrame:
    """Simulate daily OHLC from a GBM path with known annualized `sigma`.

    `overnight_share` splits total daily variance between an overnight jump and
    the intraday path, which is how the Yang-Zhang gap test is constructed.
    """
    rng = np.random.default_rng(seed)
    intraday_var = sigma**2 / TRADING_DAYS * (1.0 - overnight_share)
    overnight_var = sigma**2 / TRADING_DAYS * overnight_share
    step_sd = np.sqrt(intraday_var / steps_per_day)

    rows = []
    price = 100.0
    for _ in range(days):
        if overnight_var > 0:
            price *= float(np.exp(rng.normal(0.0, np.sqrt(overnight_var))))
        open_ = price
        step_drift = drift / TRADING_DAYS / steps_per_day
        increments = rng.normal(step_drift, step_sd, steps_per_day)
        path = open_ * np.exp(np.cumsum(increments))
        rows.append(
            {
                "open": open_,
                "high": float(max(open_, path.max())),
                "low": float(min(open_, path.min())),
                "close": float(path[-1]),
            }
        )
        price = float(path[-1])

    index = pd.bdate_range("2016-01-04", periods=days)
    return pd.DataFrame(rows, index=index)


def simulate_intraday(
    *, days: int = 60, sigma: float = 0.2, bars: int = 78, seed: int = 11
) -> pd.Series:
    """Simulate 5-min prices across `days` sessions."""
    rng = np.random.default_rng(seed)
    step_sd = np.sqrt(sigma**2 / TRADING_DAYS / bars)
    stamps: list[pd.Timestamp] = []
    prices: list[float] = []
    price = 500.0
    for day in pd.bdate_range("2024-01-02", periods=days):
        session = pd.date_range(f"{day:%Y-%m-%d} 09:30", periods=bars, freq="5min")
        increments = rng.normal(0.0, step_sd, bars)
        path = price * np.exp(np.cumsum(increments))
        stamps.extend(session)
        prices.extend(path.tolist())
        price = float(path[-1])
    return pd.Series(prices, index=pd.DatetimeIndex(stamps))


def simulate_har_rv(*, days: int = 1600, seed: int = 3) -> pd.Series:
    """Simulate an RV series with genuine multi-scale persistence.

    A pure AR(1) would make the trailing-20d baseline near-optimal and the
    comparison vacuous. This mixes fast and slow components so that the daily,
    weekly and monthly regressors each carry distinct information — the
    structure HAR was designed for.
    """
    rng = np.random.default_rng(seed)
    fast = 0.0
    slow = 0.0
    out = []
    for _ in range(days):
        fast = 0.45 * fast + rng.normal(0.0, 0.25)
        slow = 0.985 * slow + rng.normal(0.0, 0.035)
        out.append(float(np.exp(np.log(0.16) + slow + 0.35 * fast)))
    return pd.Series(out, index=pd.bdate_range("2016-01-04", periods=days))


# -- input validation -----------------------------------------------------


@pytest.mark.parametrize("estimator", ALL_OHLC_ESTIMATORS)
def test_estimators_reject_missing_columns(estimator) -> None:  # type: ignore[no-untyped-def]
    frame = pd.DataFrame({"open": [1.0] * 5, "close": [1.0] * 5})
    with pytest.raises(ValueError, match="missing columns"):
        estimator(frame)


@pytest.mark.parametrize("estimator", ALL_OHLC_ESTIMATORS)
def test_estimators_reject_non_positive_prices(estimator) -> None:  # type: ignore[no-untyped-def]
    frame = simulate_ohlc(days=20)
    frame.iloc[5, frame.columns.get_loc("low")] = 0.0
    with pytest.raises(ValueError, match="non-positive"):
        estimator(frame)


@pytest.mark.parametrize("estimator", ALL_OHLC_ESTIMATORS)
def test_estimators_reject_nan(estimator) -> None:  # type: ignore[no-untyped-def]
    frame = simulate_ohlc(days=20)
    frame.iloc[3, frame.columns.get_loc("close")] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        estimator(frame)


@pytest.mark.parametrize("estimator", ALL_OHLC_ESTIMATORS)
def test_estimators_reject_inconsistent_bars(estimator) -> None:  # type: ignore[no-untyped-def]
    frame = simulate_ohlc(days=20)
    frame.iloc[7, frame.columns.get_loc("high")] = frame["low"].iloc[7] * 0.5
    with pytest.raises(ValueError, match="violate"):
        estimator(frame)


def test_estimators_accept_uppercase_columns() -> None:
    frame = simulate_ohlc(days=60)
    upper = frame.rename(columns=str.upper)
    assert yang_zhang(upper) == pytest.approx(yang_zhang(frame))


def test_yang_zhang_needs_three_bars() -> None:
    with pytest.raises(ValueError, match="at least 3 bars"):
        yang_zhang(simulate_ohlc(days=2))


# -- parameter recovery ---------------------------------------------------


@pytest.mark.parametrize("sigma", [0.10, 0.18, 0.35])
@pytest.mark.parametrize("estimator", ALL_OHLC_ESTIMATORS)
def test_estimators_recover_known_sigma(estimator, sigma: float) -> None:  # type: ignore[no-untyped-def]
    """Every estimator should land within 15% of truth on 1000 clean days."""
    frame = simulate_ohlc(days=1000, sigma=sigma, seed=42)
    estimate = estimator(frame)
    assert estimate == pytest.approx(sigma, rel=0.15), (
        f"{estimator.__name__} gave {estimate:.4f} for true sigma {sigma}"
    )


def test_range_estimators_are_more_efficient_than_close_to_close() -> None:
    """Parkinson/GK/RS use intraday range, so they should vary less across seeds."""
    truth = 0.2
    spreads: dict[str, float] = {}
    for estimator in (close_to_close, parkinson, garman_klass, rogers_satchell):
        estimates = [
            estimator(simulate_ohlc(days=60, sigma=truth, seed=s)) for s in range(30)
        ]
        spreads[estimator.__name__] = float(np.std(estimates))

    assert spreads["parkinson"] < spreads["close_to_close"]
    assert spreads["garman_klass"] < spreads["close_to_close"]
    assert spreads["rogers_satchell"] < spreads["close_to_close"]


def test_rogers_satchell_is_drift_robust_where_range_estimators_are_not() -> None:
    """RS is the intraday term inside YZ precisely because drift does not bias it.

    Note close-to-close is *also* drift-robust here, because it demeans with
    ``ddof=1``; the estimators that break are Parkinson and Garman-Klass, which
    assume zero drift and fold ``mu**2`` into their variance terms. Measured on
    2000 days at sigma=0.20, drift 0 -> 6.0 annualized moves Parkinson from
    0.184 to 0.291 and Garman-Klass from 0.179 to 0.216, while RS goes 0.178 ->
    0.168 and YZ 0.181 -> 0.172.
    """
    no_drift = simulate_ohlc(days=2000, sigma=0.2, drift=0.0, seed=5)
    strong_drift = simulate_ohlc(days=2000, sigma=0.2, drift=6.0, seed=5)

    def shift(estimator) -> float:  # type: ignore[no-untyped-def]
        return estimator(strong_drift) - estimator(no_drift)

    # Drift-insensitive: RS and YZ barely move, and do not inflate.
    assert abs(shift(rogers_satchell)) < 0.02
    assert abs(shift(yang_zhang)) < 0.02

    # Drift-sensitive: both range estimators inflate materially.
    assert shift(parkinson) > 0.05
    assert shift(garman_klass) > 0.02
    assert abs(shift(rogers_satchell)) < shift(parkinson)
    assert abs(shift(rogers_satchell)) < shift(garman_klass)

    # Close-to-close demeans, so drift cancels out entirely.
    assert abs(shift(close_to_close)) < 1e-9


def test_gap_blind_estimators_understate_overnight_vol() -> None:
    """The reason PLAN.md Phase 2 picks Yang-Zhang over Garman-Klass.

    With 40% of variance arriving overnight, range-based estimators that only
    see the intraday path must under-report — and under-forecasting RV is the
    error that makes selling vol look better than it is.
    """
    frame = simulate_ohlc(days=1000, sigma=0.25, overnight_share=0.4, seed=19)

    assert parkinson(frame) < 0.25 * 0.9
    assert garman_klass(frame) < 0.25 * 0.9
    assert rogers_satchell(frame) < 0.25 * 0.9
    assert yang_zhang(frame) == pytest.approx(0.25, rel=0.15)


# -- intraday realized variance ------------------------------------------


def test_realized_variance_recovers_sigma() -> None:
    prices = simulate_intraday(days=120, sigma=0.22, seed=13)
    rv = realized_variance_from_intraday(prices)
    assert len(rv) == 120
    assert float(rv.mean()) == pytest.approx(0.22, rel=0.12)


def test_realized_variance_excludes_the_overnight_gap() -> None:
    """A gap booked as one 5-min return would inflate RV enormously."""
    prices = simulate_intraday(days=40, sigma=0.15, seed=4)
    gapped = prices.copy()
    sessions = gapped.index.normalize().unique()
    for session in sessions[1:]:
        gapped.loc[gapped.index.normalize() == session] *= 1.05

    plain = realized_variance_from_intraday(prices)
    with_gaps = realized_variance_from_intraday(gapped)
    pd.testing.assert_series_equal(plain, with_gaps, rtol=1e-9)


def test_short_sessions_are_dropped_not_scaled() -> None:
    prices = simulate_intraday(days=10, sigma=0.2, seed=8)
    sessions = prices.index.normalize().unique()
    cutoff = pd.Timestamp(f"{sessions[3]:%Y-%m-%d} 09:55")
    truncated = prices[
        ~((prices.index.normalize() == sessions[3]) & (prices.index >= cutoff))
    ]
    rv = realized_variance_from_intraday(truncated, min_observations=10)
    assert sessions[3] not in rv.index
    assert len(rv) == 9


def test_realized_variance_requires_datetime_index() -> None:
    with pytest.raises(TypeError, match="DatetimeIndex"):
        realized_variance_from_intraday(pd.Series([1.0, 2.0, 3.0]))


def test_realized_variance_rejects_non_positive_prices() -> None:
    prices = simulate_intraday(days=5)
    prices.iloc[10] = -1.0
    with pytest.raises(ValueError, match="non-positive"):
        realized_variance_from_intraday(prices)


# -- HAR-RV ---------------------------------------------------------------


def test_har_rejects_bad_configuration() -> None:
    with pytest.raises(ValueError, match="horizon must be"):
        HARForecaster(horizon=0)
    with pytest.raises(ValueError, match="strictly increasing"):
        HARForecaster(lags=(5, 1, 22))


def test_har_requires_fit_before_predict() -> None:
    rv = simulate_har_rv(days=300)
    with pytest.raises(RuntimeError, match="not fitted"):
        HARForecaster().predict(rv)
    with pytest.raises(RuntimeError, match="not fitted"):
        HARForecaster().forecast_latest(rv)


def test_har_rejects_too_short_a_series() -> None:
    rv = simulate_har_rv(days=20)
    with pytest.raises(ValueError, match="need at least"):
        HARForecaster(horizon=30).fit(rv)


def test_har_rejects_non_positive_rv() -> None:
    rv = simulate_har_rv(days=300)
    rv.iloc[50] = 0.0
    with pytest.raises(ValueError, match="non-positive"):
        HARForecaster().fit(rv)


def test_har_coefficients_are_positive_and_persistent() -> None:
    """Vol is persistent, so all three horizon loadings should be positive."""
    rv = simulate_har_rv(days=1600)
    model = HARForecaster(horizon=22, transform="log").fit(rv)
    coefficients = model.coefficients

    assert set(coefficients) == {"const", "rv_daily", "rv_weekly", "rv_monthly"}
    loadings = sum(
        coefficients[k] for k in ("rv_daily", "rv_weekly", "rv_monthly")
    )
    assert 0.5 < loadings < 1.2


def test_har_forecast_is_in_a_plausible_vol_range() -> None:
    rv = simulate_har_rv(days=1600)
    model = HARForecaster(horizon=30).fit(rv)
    forecast = model.forecast_latest(rv)

    assert forecast.horizon == 30
    assert 0.02 < forecast.volatility < 2.0
    assert forecast.variance == pytest.approx(forecast.volatility**2)


def test_har_predict_is_indexed_by_origin_not_target() -> None:
    rv = simulate_har_rv(days=600)
    model = HARForecaster(horizon=10).fit(rv)
    predictions = model.predict(rv)

    # Predictions exist for every origin with 22 days of history, including the
    # final one — a forecast made today has no realized target yet.
    assert predictions.index[-1] == rv.index[-1]
    assert predictions.index[0] == rv.index[21]
    assert (predictions > 0).all()


@pytest.mark.parametrize("transform", ["identity", "sqrt", "log"])
def test_har_all_transforms_produce_positive_forecasts(transform: str) -> None:
    rv = simulate_har_rv(days=1200)
    model = HARForecaster(horizon=22, transform=transform).fit(rv)  # type: ignore[arg-type]
    assert model.forecast_latest(rv).volatility > 0


def test_log_transform_back_transform_is_not_biased_low() -> None:
    """exp(mu) would be the median; we need the mean, hence exp(mu + s2/2)."""
    rv = simulate_har_rv(days=1600)
    model = HARForecaster(horizon=22, transform="log").fit(rv)
    corrected = model.forecast_latest(rv).volatility

    model_without_correction = HARForecaster(horizon=22, transform="log").fit(rv)
    object.__setattr__(model_without_correction, "_residual_variance", 0.0)
    uncorrected = model_without_correction.forecast_latest(rv).volatility

    assert corrected > uncorrected


# -- Phase 2 acceptance criterion ----------------------------------------


def test_qlike_is_zero_for_a_perfect_forecast() -> None:
    actual = pd.Series([0.1, 0.2, 0.3], index=pd.bdate_range("2024-01-01", periods=3))
    assert qlike(actual, actual.copy()) == pytest.approx(0.0)


def test_qlike_penalises_both_directions() -> None:
    actual = pd.Series([0.2] * 10, index=pd.bdate_range("2024-01-01", periods=10))
    too_high = pd.Series([0.3] * 10, index=actual.index)
    too_low = pd.Series([0.13] * 10, index=actual.index)
    assert qlike(actual, too_high) > 0
    assert qlike(actual, too_low) > 0


def test_qlike_requires_overlapping_index() -> None:
    a = pd.Series([0.2], index=pd.bdate_range("2024-01-01", periods=1))
    b = pd.Series([0.2], index=pd.bdate_range("2025-01-01", periods=1))
    with pytest.raises(ValueError, match="no overlapping index"):
        qlike(a, b)


def test_har_beats_trailing_20d_baseline_on_qlike_out_of_sample() -> None:
    """PLAN.md Phase 2 acceptance: "RV forecast beats trailing-20d-RV baseline
    (QLIKE) out of sample".

    Split is strictly chronological with no refit on the validation span, which
    is the discipline PLAN.md §5 risk 5 demands.
    """
    horizon = 22
    rv = simulate_har_rv(days=2000)
    split = 1200
    train, test = rv.iloc[:split], rv.iloc[split:]

    model = HARForecaster(horizon=horizon, transform="log").fit(train)

    har_forecast = model.predict(test)
    baseline = test.rolling(20).mean().dropna()

    # Realized target: mean RV over the next `horizon` days after each origin.
    future_mean = (
        test.rolling(horizon).mean().shift(-horizon).dropna().rename("future")
    )

    common = har_forecast.index.intersection(baseline.index).intersection(
        future_mean.index
    )
    assert len(common) > 200, "not enough out-of-sample overlap to judge"

    har_loss = qlike(future_mean.loc[common], har_forecast.loc[common])
    baseline_loss = qlike(future_mean.loc[common], baseline.loc[common])

    assert har_loss < baseline_loss, (
        f"HAR QLIKE {har_loss:.5f} did not beat trailing-20d {baseline_loss:.5f}"
    )
