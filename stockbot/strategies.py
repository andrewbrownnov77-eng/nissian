"""Strategies turn daily OHLCV bars into a per-bar signal: BUY, SELL or HOLD.

Each strategy is vectorised over the whole history, so the same code drives
live trading (last bar) and backtesting (every bar).
"""
import pandas as pd

from . import indicators as ind

BUY, SELL, HOLD = "buy", "sell", "hold"


def _combine(buy: pd.Series, sell: pd.Series, index) -> pd.Series:
    sig = pd.Series(HOLD, index=index, dtype=object)
    sig[sell.fillna(False).astype(bool)] = SELL
    sig[buy.fillna(False).astype(bool)] = BUY
    return sig


def ma_rsi(df, fast=20, slow=50, rsi_period=14, rsi_max_entry=70):
    """Trend following: hold while fast MA > slow MA; don't enter when overbought."""
    f, s = ind.sma(df["close"], fast), ind.sma(df["close"], slow)
    r = ind.rsi(df["close"], rsi_period)
    return _combine((f > s) & (r < rsi_max_entry), f < s, df.index)


def breakout(df, lookback=20, volume_mult=1.5, exit_ma=10):
    """Buy a close above the prior N-day high on heavy volume; exit below a short MA."""
    prior_high = df["high"].shift(1).rolling(lookback, min_periods=lookback).max()
    avg_vol = df["volume"].shift(1).rolling(lookback, min_periods=lookback).mean()
    buy = (df["close"] > prior_high) & (df["volume"] > volume_mult * avg_vol)
    sell = df["close"] < ind.sma(df["close"], exit_ma)
    return _combine(buy, sell, df.index)


def mean_reversion(df, rsi_period=14, rsi_entry=30, bb_period=20, bb_std=2.0):
    """Buy oversold dips below the lower Bollinger band; sell back at the middle band."""
    lower, mid, _ = ind.bollinger(df["close"], bb_period, bb_std)
    r = ind.rsi(df["close"], rsi_period)
    return _combine((r < rsi_entry) & (df["close"] < lower), df["close"] >= mid, df.index)


STRATEGIES = {"ma_rsi": ma_rsi, "breakout": breakout, "mean_reversion": mean_reversion}


def min_bars(name: str, params: dict) -> int:
    """Bars of history a strategy needs before its signal means anything."""
    p = params
    return {
        "ma_rsi": max(p.get("slow", 50), p.get("rsi_period", 14)) + 2,
        "breakout": max(p.get("lookback", 20), p.get("exit_ma", 10)) + 2,
        "mean_reversion": max(p.get("bb_period", 20), p.get("rsi_period", 14)) + 2,
    }[name]


def signals(name: str, df: pd.DataFrame, params: dict) -> pd.Series:
    if name not in STRATEGIES:
        raise ValueError(f"Unknown strategy {name!r}. Choose from {sorted(STRATEGIES)}")
    return STRATEGIES[name](df, **params)
