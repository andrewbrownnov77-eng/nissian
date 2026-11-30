import pytest

from stockbot import backtest, risk
from stockbot.bot import Bot
from tests.conftest import FakeBroker, FakeNotifier, MemState


def test_position_size():
    assert risk.position_size(100_000, 100_000, 50, 0.10) == 200
    assert risk.position_size(100_000, 1_000, 50, 0.10) == 20  # capped by buying power
    assert risk.position_size(100_000, 100_000, 0, 0.10) == 0


@pytest.mark.parametrize("entry,now,expected", [(100, 92, "stop_loss"), (100, 121, "take_profit"), (100, 105, None)])
def test_protective_exit(entry, now, expected):
    assert risk.protective_exit(entry, now, 0.07, 0.20) == expected


def test_daily_loss():
    assert risk.daily_loss_breached(96_000, 100_000, 0.03)
    assert not risk.daily_loss_breached(98_000, 100_000, 0.03)


def mk(cfg, bars, **kw):
    b, n, s = FakeBroker(bars, **kw), FakeNotifier(), MemState()
    return Bot(cfg, b, n, s), b, n, s


def test_buys_on_signal_and_is_idempotent(cfg, uptrend):
    bot, broker, notes, state = mk(cfg, {"AAA": uptrend})
    bot.run_cycle("2026-12-01")
    assert len(broker.orders) == 1 and broker.orders[0][:2] == ("buy", "AAA")
    qty = broker.orders[0][2]
    assert qty * uptrend["close"].iloc[-1] <= 10_000  # 10% of equity
    assert any("BUY AAA" in s for s, _ in notes.sent)
    bot.run_cycle("2026-12-01")  # same day, broker still shows no position -> must not buy again
    assert len(broker.orders) == 1


def test_no_buy_when_order_pending(cfg, uptrend):
    bot, broker, *_ = mk(cfg, {"AAA": uptrend}, pending={"AAA"})
    bot.run_cycle("2026-12-01")
    assert broker.orders == []


def test_daily_loss_halts_buys(cfg, uptrend):
    bot, broker, notes, _ = mk(cfg, {"AAA": uptrend}, equity=95_000, last_equity=100_000)
    bot.run_cycle("2026-12-01")
    assert broker.orders == []
    assert any("Daily loss" in s for s, _ in notes.sent)


def test_max_positions(cfg, uptrend):
    cfg.watchlist = [("AAA", "ma_rsi"), ("BBB", "ma_rsi"), ("CCC", "ma_rsi")]
    bot, broker, *_ = mk(cfg, {"AAA": uptrend, "BBB": uptrend, "CCC": uptrend})
    bot.run_cycle("2026-12-01")
    assert len(broker.orders) == 2


def test_sell_signal_and_stop_loss(cfg, downtrend, uptrend):
    held = {"AAA": {"qty": 10, "avg_entry_price": 140, "current_price": 101, "unrealized_pl": -390}}
    bot, broker, *_ = mk(cfg, {"AAA": downtrend}, positions=held)
    bot.run_cycle("2026-12-01")
    assert broker.orders == [("sell", "AAA", 10)]
    # stop loss fires even when the strategy still says hold/buy
    held = {"AAA": {"qty": 5, "avg_entry_price": 200, "current_price": 110, "unrealized_pl": -450}}
    bot, broker, *_ = mk(cfg, {"AAA": uptrend}, positions=held)
    bot.run_cycle("2026-12-01")
    assert broker.orders == [("sell", "AAA", 5)]


def test_dry_run_places_nothing(cfg, uptrend):
    cfg.dry_run = True
    bot, broker, notes, _ = mk(cfg, {"AAA": uptrend})
    assert len(bot.run_cycle("2026-12-01")) == 1
    assert broker.orders == []


def test_summary_sent_once(cfg, uptrend):
    cfg.email.send_daily_summary = True
    bot, broker, notes, state = mk(cfg, {"AAA": uptrend})
    bot.run_cycle("2026-12-01")
    bot.maybe_send_summary("2026-12-01")
    bot.maybe_send_summary("2026-12-01")
    assert sum("Daily summary" in s for s, _ in notes.sent) == 1


def test_backtest_runs(uptrend, downtrend):
    import pandas as pd
    df = pd.concat([uptrend, downtrend.set_index(downtrend.index + pd.Timedelta(days=400))])
    res = backtest.run(df, "ma_rsi", {"fast": 10, "slow": 30, "rsi_max_entry": 80}, 0.07, 0.2)
    assert res.trades >= 1
    assert -1 < res.max_drawdown <= 0
