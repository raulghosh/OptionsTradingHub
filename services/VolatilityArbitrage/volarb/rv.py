"""Realized-volatility estimators and the HAR-RV forecast.

This is the right-hand side of the core signal. PLAN.md's thesis is that
delta-hedged P&L is approximately ``∫ ½·Γ·S²·(σ²_realized - σ²_implied) dt``, so
everything the strategy earns comes from ``IV - forecast RV`` being
systematically positive. A biased RV forecast does not merely degrade the
signal, it inverts it: forecast too low and you sell vol you should be buying.

Phase 2 specifies "Yang-Zhang on daily OHLC + HAR-RV on 5-min SPY returns →
h-day-ahead forecast matched to option tenor", with the acceptance criterion
that the forecast "beats trailing-20d-RV baseline (QLIKE) out of sample".
Both halves are here, plus `qlike` to run that comparison.

Two conventions, applied everywhere:

*   **Everything is an annualized volatility** (σ, not σ²) at the public API,
    using 252 trading days. Variance appears only inside estimators where the
    algebra is additive.
*   **Multi-horizon forecasts are direct, not iterated.** `HARForecaster` with
    ``horizon=30`` regresses the *mean RV over the next 30 days* on today's
    regressors, rather than stepping a one-day model forward 30 times. Direct
    projection is what matches an option tenor, and it avoids compounding
    one-step bias across a month.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd

__all__ = [
    "TRADING_DAYS",
    "HARForecast",
    "HARForecaster",
    "close_to_close",
    "garman_klass",
    "parkinson",
    "qlike",
    "realized_variance_from_intraday",
    "rogers_satchell",
    "yang_zhang",
]

TRADING_DAYS: Final = 252

#: Yang-Zhang's open-to-close weight constant, from the 2000 paper.
_YZ_ALPHA: Final = 1.34
_YZ_K_NUM: Final = 0.34

Transform = Literal["identity", "sqrt", "log"]

_OHLC_COLUMNS: Final = ("open", "high", "low", "close")


# ---------------------------------------------------------------------------
# input validation
# ---------------------------------------------------------------------------


def _validate_ohlc(frame: pd.DataFrame) -> pd.DataFrame:
    """Return `frame` with lowercase OHLC columns, or raise.

    Rejects non-positive prices outright: every estimator below takes logs of
    price ratios, and a single zero or negative tick from a bad feed would
    propagate ``-inf`` or ``nan`` through a whole window silently.
    """
    renamed = frame.rename(columns={c: str(c).lower() for c in frame.columns})
    missing = [c for c in _OHLC_COLUMNS if c not in renamed.columns]
    if missing:
        raise ValueError(f"OHLC frame missing columns: {missing}")

    ohlc = renamed.loc[:, list(_OHLC_COLUMNS)].astype(float)
    if ohlc.isna().to_numpy().any():
        raise ValueError("OHLC frame contains NaN; clean or drop bars first")
    if (ohlc <= 0).to_numpy().any():
        raise ValueError("OHLC frame contains non-positive prices")

    bad_range = (ohlc["high"] < ohlc["low"]) | (
        (ohlc["high"] < ohlc[["open", "close"]].max(axis=1))
        | (ohlc["low"] > ohlc[["open", "close"]].min(axis=1))
    )
    if bool(bad_range.any()):
        n = int(bad_range.sum())
        raise ValueError(f"{n} bar(s) violate low <= min(o,c) <= max(o,c) <= high")

    return ohlc


def _annualize(variance_per_day: float, periods: int = TRADING_DAYS) -> float:
    """Convert a per-day variance to an annualized volatility."""
    if variance_per_day < 0:
        # Yang-Zhang is a weighted sum of non-negative terms, so this means a
        # degenerate window rather than a sign convention problem.
        return float("nan")
    return math.sqrt(variance_per_day * periods)


# ---------------------------------------------------------------------------
# daily OHLC estimators
# ---------------------------------------------------------------------------


def close_to_close(frame: pd.DataFrame, *, periods: int = TRADING_DAYS) -> float:
    """Classic close-to-close volatility, annualized.

    The baseline every other estimator is trying to beat on efficiency. Uses
    the sample mean (``ddof=1``) rather than assuming zero drift.
    """
    ohlc = _validate_ohlc(frame)
    if len(ohlc) < 2:
        raise ValueError("close_to_close needs at least 2 bars")
    log_returns = np.diff(np.log(ohlc["close"].to_numpy()))
    return _annualize(float(np.var(log_returns, ddof=1)), periods)


def parkinson(frame: pd.DataFrame, *, periods: int = TRADING_DAYS) -> float:
    """Parkinson (1980) high-low range estimator, annualized.

    ~5x more efficient than close-to-close, but assumes zero drift and no
    overnight jump, so it understates vol on gappy days.
    """
    ohlc = _validate_ohlc(frame)
    if len(ohlc) < 1:
        raise ValueError("parkinson needs at least 1 bar")
    log_hl = np.log(ohlc["high"].to_numpy() / ohlc["low"].to_numpy())
    variance = float(np.mean(log_hl**2) / (4.0 * math.log(2.0)))
    return _annualize(variance, periods)


def garman_klass(frame: pd.DataFrame, *, periods: int = TRADING_DAYS) -> float:
    """Garman-Klass (1980) OHLC estimator, annualized.

    Adds the open-to-close term to Parkinson's range term. Still blind to the
    overnight gap, which on SPY is a material share of total variance.
    """
    ohlc = _validate_ohlc(frame)
    if len(ohlc) < 1:
        raise ValueError("garman_klass needs at least 1 bar")
    log_hl = np.log(ohlc["high"].to_numpy() / ohlc["low"].to_numpy())
    log_co = np.log(ohlc["close"].to_numpy() / ohlc["open"].to_numpy())
    per_bar = 0.5 * log_hl**2 - (2.0 * math.log(2.0) - 1.0) * log_co**2
    return _annualize(float(np.mean(per_bar)), periods)


def rogers_satchell(frame: pd.DataFrame, *, periods: int = TRADING_DAYS) -> float:
    """Rogers-Satchell (1991) estimator, annualized.

    Drift-independent — the reason it is the intraday component inside
    Yang-Zhang rather than Garman-Klass.
    """
    ohlc = _validate_ohlc(frame)
    if len(ohlc) < 1:
        raise ValueError("rogers_satchell needs at least 1 bar")
    high = ohlc["high"].to_numpy()
    low = ohlc["low"].to_numpy()
    open_ = ohlc["open"].to_numpy()
    close = ohlc["close"].to_numpy()
    per_bar = np.log(high / close) * np.log(high / open_) + np.log(
        low / close
    ) * np.log(low / open_)
    return _annualize(float(np.mean(per_bar)), periods)


def yang_zhang(frame: pd.DataFrame, *, periods: int = TRADING_DAYS) -> float:
    """Yang-Zhang (2000) estimator, annualized. The Phase 2 default.

    Decomposes total variance into overnight, open-to-close and
    Rogers-Satchell components:

        σ²_YZ = σ²_overnight + k·σ²_open_close + (1 - k)·σ²_RS
        k     = 0.34 / (1.34 + (n + 1) / (n - 1))

    Chosen over the alternatives above because it is simultaneously
    drift-independent and gap-aware. On SPX/SPY that matters: the strategy
    sells 30-45 DTE premium through overnight sessions, so an estimator that
    discards the gap would systematically under-forecast RV — and
    under-forecasting RV is exactly the error that makes short vol look
    attractive when it is not.

    Needs >= 3 bars for the ``(n+1)/(n-1)`` weight to be meaningful.
    """
    ohlc = _validate_ohlc(frame)
    n = len(ohlc)
    if n < 3:
        raise ValueError(f"yang_zhang needs at least 3 bars, got {n}")

    open_ = ohlc["open"].to_numpy()
    close = ohlc["close"].to_numpy()

    # Overnight: previous close -> this open. Drops the first bar.
    log_overnight = np.log(open_[1:] / close[:-1])
    # Open-to-close on the same aligned window, so both terms use n-1 points.
    log_open_close = np.log(close[1:] / open_[1:])

    var_overnight = float(np.var(log_overnight, ddof=1))
    var_open_close = float(np.var(log_open_close, ddof=1))

    aligned = ohlc.iloc[1:]
    var_rs = rogers_satchell(aligned, periods=1) ** 2

    m = n - 1
    k = _YZ_K_NUM / (_YZ_ALPHA + (m + 1) / (m - 1)) if m > 1 else 0.0
    variance = var_overnight + k * var_open_close + (1.0 - k) * var_rs
    return _annualize(variance, periods)


# ---------------------------------------------------------------------------
# intraday realized variance
# ---------------------------------------------------------------------------


def realized_variance_from_intraday(
    prices: pd.Series,
    *,
    periods: int = TRADING_DAYS,
    min_observations: int = 10,
) -> pd.Series:
    """Daily annualized realized volatility from intraday prices.

    Sums squared intraday log returns within each session — the ``RV_t`` that
    feeds `HARForecaster`. PLAN.md Phase 2 specifies 5-min SPY returns, a
    sampling interval chosen to sit above the microstructure-noise floor while
    still averaging enough observations per day.

    Returns are computed strictly *within* each session, so the overnight gap
    is excluded rather than being booked as one enormous 5-minute move. Days
    with fewer than `min_observations` returns (half-days, feed outages) are
    dropped instead of being scaled up, since a partial session's RV is not
    comparable to a full one's.

    Args:
        prices: intraday prices indexed by a tz-aware or naive DatetimeIndex.
        periods: annualization factor.
        min_observations: minimum intraday returns required to keep a day.

    Returns:
        Series of annualized volatility indexed by session date.
    """
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise TypeError("prices must be indexed by a DatetimeIndex")
    if prices.empty:
        raise ValueError("prices is empty")

    clean = prices.astype(float).dropna().sort_index()
    if (clean <= 0).any():
        raise ValueError("prices contains non-positive values")

    index = pd.DatetimeIndex(clean.index)
    log_prices = pd.Series(np.log(clean.to_numpy(dtype=np.float64)), index=index)
    sessions = index.normalize()

    daily_variance: dict[pd.Timestamp, float] = {}
    for session, group in log_prices.groupby(sessions):
        returns = np.diff(group.to_numpy(dtype=np.float64))
        if returns.size < min_observations:
            continue
        daily_variance[pd.Timestamp(session)] = float(np.sum(returns**2))

    if not daily_variance:
        raise ValueError(
            f"no session had >= {min_observations} intraday returns; "
            "check the sampling interval and the session filter"
        )

    variance = pd.Series(daily_variance).sort_index()
    return pd.Series(
        np.sqrt(variance.to_numpy(dtype=np.float64) * periods), index=variance.index
    )


# ---------------------------------------------------------------------------
# HAR-RV
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HARForecast:
    """A fitted HAR-RV forecast for one point in time."""

    #: Annualized volatility forecast, averaged over the next `horizon` days.
    volatility: float
    #: Forecast horizon in trading days, matched to the option tenor.
    horizon: int
    #: Daily / weekly / monthly regressor values the forecast was made from.
    rv_daily: float
    rv_weekly: float
    rv_monthly: float

    @property
    def variance(self) -> float:
        return self.volatility**2


class HARForecaster:
    """Heterogeneous AutoRegressive model of realized volatility (Corsi, 2009).

    Regresses future RV on realized vol over three horizons — daily, weekly
    (5d) and monthly (22d) — a parsimonious stand-in for the different
    reaction speeds of market participants that reproduces vol's long memory
    with four parameters instead of a fractionally-integrated model.

        y_{t+1:t+h} = β0 + β_d·RV_t + β_w·RV_{t-4:t} + β_m·RV_{t-21:t} + ε

    where ``y`` is the mean RV over the next `horizon` days.

    Fitting in ``log`` space (the default) keeps forecasts strictly positive
    and makes the residuals far closer to Gaussian, which is what OLS assumes.
    The back-transform applies the lognormal correction ``exp(μ + σ²/2)``
    rather than ``exp(μ)``; omitting it would bias every forecast low, and a
    low RV forecast is precisely the error that manufactures false VRP signal.

    Example:
        >>> rv = realized_variance_from_intraday(spy_5min)
        >>> model = HARForecaster(horizon=30).fit(rv)
        >>> model.forecast_latest(rv).volatility
    """

    def __init__(
        self,
        *,
        horizon: int = 30,
        transform: Transform = "log",
        lags: tuple[int, int, int] = (1, 5, 22),
    ) -> None:
        if horizon < 1:
            raise ValueError("horizon must be >= 1")
        if any(lag < 1 for lag in lags) or not (lags[0] < lags[1] < lags[2]):
            raise ValueError(f"lags must be strictly increasing and >= 1, got {lags}")
        self.horizon = horizon
        self.transform: Transform = transform
        self.lags = lags
        self._beta: npt.NDArray[np.float64] | None = None
        self._residual_variance: float = 0.0
        self._n_observations: int = 0

    # -- transforms -------------------------------------------------------

    def _forward(self, x: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        match self.transform:
            case "identity":
                return x
            case "sqrt":
                return np.sqrt(x)
            case "log":
                return np.log(x)

    def _inverse(self, y: float) -> float:
        """Back-transform with the bias correction for the chosen space."""
        match self.transform:
            case "identity":
                return y
            case "sqrt":
                # E[X] = E[Y]^2 + Var(Y) for X = Y^2.
                return y**2 + self._residual_variance
            case "log":
                # Lognormal mean, not the median exp(mu).
                return math.exp(y + 0.5 * self._residual_variance)

    # -- design matrix ----------------------------------------------------

    def _design(
        self, rv: pd.Series, *, for_fit: bool
    ) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], pd.Index]:
        """Build (X, y, index). When ``for_fit`` is False, y is empty."""
        values: npt.NDArray[np.float64] = np.asarray(
            rv.astype(float).to_numpy(), dtype=np.float64
        )
        if np.any(values <= 0):
            raise ValueError("realized volatility series contains non-positive values")

        lag_d, lag_w, lag_m = self.lags
        n = len(values)
        min_length = lag_m + (self.horizon if for_fit else 0)
        if n < min_length + 1:
            raise ValueError(
                f"need at least {min_length + 1} observations for "
                f"lags={self.lags} horizon={self.horizon}, got {n}"
            )

        transformed = self._forward(values)
        rows: list[tuple[float, float, float]] = []
        targets: list[float] = []
        positions: list[int] = []

        last_origin = n - self.horizon if for_fit else n
        for t in range(lag_m - 1, last_origin):
            rv_daily = float(np.mean(transformed[t - lag_d + 1 : t + 1]))
            rv_weekly = float(np.mean(transformed[t - lag_w + 1 : t + 1]))
            rv_monthly = float(np.mean(transformed[t - lag_m + 1 : t + 1]))
            rows.append((rv_daily, rv_weekly, rv_monthly))
            positions.append(t)
            if for_fit:
                future = np.asarray(
                    values[t + 1 : t + 1 + self.horizon], dtype=np.float64
                )
                targets.append(float(np.mean(self._forward(future))))

        design = np.column_stack(
            [np.ones(len(rows)), np.asarray(rows, dtype=np.float64)]
        )
        target_array = np.asarray(targets, dtype=np.float64)
        return design, target_array, rv.index[positions]

    # -- fit / predict ----------------------------------------------------

    def fit(self, rv: pd.Series) -> HARForecaster:
        """Fit by OLS on in-sample data. Returns self for chaining.

        Fit on PLAN.md §5's parameter window (2016-2021) and validate on
        2022-2025; never refit on the validation span.
        """
        design, targets, _ = self._design(rv, for_fit=True)
        beta, residuals, rank, _ = np.linalg.lstsq(design, targets, rcond=None)
        if rank < design.shape[1]:
            raise ValueError(
                "HAR design matrix is rank-deficient — the daily, weekly and "
                "monthly regressors are collinear over this window"
            )
        self._beta = beta
        self._n_observations = len(targets)
        dof = max(self._n_observations - design.shape[1], 1)
        if residuals.size:
            self._residual_variance = float(residuals[0] / dof)
        else:  # pragma: no cover - only when observations == parameters
            fitted = design @ beta
            self._residual_variance = float(np.sum((targets - fitted) ** 2) / dof)
        return self

    @property
    def coefficients(self) -> dict[str, float]:
        """Fitted coefficients, named. Useful for sanity-checking persistence."""
        if self._beta is None:
            raise RuntimeError("model is not fitted")
        names = ("const", "rv_daily", "rv_weekly", "rv_monthly")
        return dict(zip(names, (float(b) for b in self._beta), strict=True))

    def predict(self, rv: pd.Series) -> pd.Series:
        """Forecast for every origin in `rv` with enough history.

        Indexed by the *origin* date, not the target date: the value at ``t``
        is the mean RV expected over ``t+1 … t+horizon``, which is the quantity
        comparable to an implied vol quoted at ``t``.
        """
        if self._beta is None:
            raise RuntimeError("model is not fitted; call fit() first")
        design, _, index = self._design(rv, for_fit=False)
        raw = design @ self._beta
        return pd.Series([self._inverse(float(v)) for v in raw], index=index)

    def forecast_latest(self, rv: pd.Series) -> HARForecast:
        """Forecast from the most recent observation — the live signal path."""
        if self._beta is None:
            raise RuntimeError("model is not fitted; call fit() first")
        design, _, _ = self._design(rv, for_fit=False)
        row = design[-1]
        volatility = self._inverse(float(row @ self._beta))
        return HARForecast(
            volatility=volatility,
            horizon=self.horizon,
            rv_daily=float(row[1]),
            rv_weekly=float(row[2]),
            rv_monthly=float(row[3]),
        )


# ---------------------------------------------------------------------------
# forecast evaluation
# ---------------------------------------------------------------------------


def qlike(actual: pd.Series, forecast: pd.Series) -> float:
    """QLIKE loss between realized and forecast volatility. Lower is better.

        L = mean( a/f - log(a/f) - 1 ),  a = actual variance, f = forecast variance

    This parameterisation is non-negative and zero only at ``a == f``. QLIKE is
    the Phase 2 acceptance metric rather than MSE because it is robust to the
    heavy right tail of the variance distribution: MSE lets a single
    Volmageddon day dominate the comparison, which is how an overfit model
    passes a backtest it should fail.

    Both series are volatilities; they are squared internally. Compared on
    their shared index, so a forecast series indexed by origin date must be
    aligned to the actual it is predicting before calling this.
    """
    joined = pd.concat(
        [actual.astype(float).rename("actual"), forecast.astype(float).rename("fcast")],
        axis=1,
        join="inner",
    ).dropna()
    if joined.empty:
        raise ValueError("actual and forecast share no overlapping index")
    if (joined <= 0).to_numpy().any():
        raise ValueError("QLIKE requires strictly positive volatilities")

    ratio = (joined["actual"] ** 2) / (joined["fcast"] ** 2)
    return float(np.mean(ratio - np.log(ratio) - 1.0))
