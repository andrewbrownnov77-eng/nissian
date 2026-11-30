import numpy as np

from stockbot import indicators as ind
from stockbot.strategies import BUY, SELL, signals
from tests.conftest import make_bars


def test_rsi_bounds_and_extremes():
    up = make_bars(np.arange(1, 60))["close"]
    down = make_bars(np.arange(60, 1, -1))["close"]
    assert ind.rsi(up).iloc[-1] == 100
    assert ind.rsi(down).iloc[-1] < 1
    r = ind.rsi(make_bars(100 + np.sin(np.arange(200)) * 5)["close"]).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_ma_rsi_buy_in_uptrend_sell_in_downtrend(uptrend, downtrend):
    p = {"fast": 10, "slow": 30, "rsi_period": 14, "rsi_max_entry": 80}
    assert signals("ma_rsi", uptrend, p).iloc[-1] == BUY
    assert signals("ma_rsi", downtrend, p).iloc[-1] == SELL


def test_ma_rsi_blocks_overbought_entry(uptrend):
    p = {"fast": 10, "slow": 30, "rsi_period": 14, "rsi_max_entry": 1}
    assert signals("ma_rsi", uptrend, p).iloc[-1] != BUY


def test_breakout_needs_volume():
    closes = [100.0] * 30 + [110.0]
    quiet = make_bars(closes, volume=[1e6] * 31)
    loud = make_bars(closes, volume=[1e6] * 30 + [3e6])
    p = {"lookback": 20, "volume_mult": 1.5, "exit_ma": 10}
    assert signals("breakout", loud, p).iloc[-1] == BUY
    assert signals("breakout", quiet, p).iloc[-1] != BUY


def test_mean_reversion_buys_crash_sells_recovery():
    p = {"rsi_period": 14, "rsi_entry": 30, "bb_period": 20, "bb_std": 2.0}
    crash = make_bars([100.0 + (i % 2) for i in range(40)] + [95, 90, 85])
    assert signals("mean_reversion", crash, p).iloc[-1] == BUY
    recovered = make_bars([100.0 + (i % 2) for i in range(40)] + [95, 90, 85, 95, 101, 103])
    assert signals("mean_reversion", recovered, p).iloc[-1] == SELL


def test_no_signal_without_enough_history():
    df = make_bars(np.linspace(100, 120, 20))
    assert (signals("ma_rsi", df, {"fast": 10, "slow": 30}) != BUY).all()
