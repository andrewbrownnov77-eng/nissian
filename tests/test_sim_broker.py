from datetime import datetime

import pytest

from stockbot.bot import Bot
from stockbot.sim_broker import NY, SimBroker
from tests.conftest import FakeNotifier, MemState, make_bars


def fixed(dt):
    return lambda: dt


@pytest.fixture
def market(uptrend):
    prices = {"AAA": uptrend}
    return prices, (lambda syms, n: {s: prices[s] for s in syms if s in prices})


def test_starts_with_pretend_cash(cfg, tmp_path, market):
    cfg.starting_cash = 25_000
    b = SimBroker(cfg, fetch=market[1], path=tmp_path / "a.json")
    assert b.account()["equity"] == 25_000 and b.positions() == {}


def test_buy_sell_round_trip_and_persistence(cfg, tmp_path, market):
    prices, fetch = market
    path = tmp_path / "a.json"
    b = SimBroker(cfg, fetch=fetch, path=path)
    px = prices["AAA"]["close"].iloc[-1]
    b.submit_market("AAA", 10, "buy")
    assert b.account()["cash"] == pytest.approx(10_000 - 10 * px)
    # restart: state reloads from disk
    b2 = SimBroker(cfg, fetch=fetch, path=path)
    assert b2.positions()["AAA"]["qty"] == 10
    prices["AAA"] = make_bars(list(prices["AAA"]["close"]) + [px * 1.1])
    assert b2.positions()["AAA"]["unrealized_pl"] == pytest.approx(10 * px * 0.1)
    b2.submit_market("AAA", 10, "sell")
    assert b2.positions() == {}
    assert b2.account()["equity"] == pytest.approx(10_000 + 10 * px * 0.1)


def test_rejects_overspend_and_selling_unheld(cfg, tmp_path, market):
    b = SimBroker(cfg, fetch=market[1], path=tmp_path / "a.json")
    with pytest.raises(RuntimeError, match="Not enough"):
        b.submit_market("AAA", 1_000_000, "buy")
    with pytest.raises(RuntimeError, match="not held"):
        b.submit_market("AAA", 1, "sell")


@pytest.mark.parametrize("dt,open_", [
    (datetime(2026, 12, 1, 10, 0, tzinfo=NY), True),     # Tuesday morning
    (datetime(2026, 12, 1, 16, 30, tzinfo=NY), False),   # after close
    (datetime(2026, 12, 5, 11, 0, tzinfo=NY), False),    # Saturday
])
def test_market_hours(cfg, tmp_path, market, dt, open_):
    assert SimBroker(cfg, fetch=market[1], path=tmp_path / "a.json", now=fixed(dt)).market_open() is open_


def test_full_cycle_on_pretend_money(cfg, tmp_path, market):
    b = SimBroker(cfg, fetch=market[1], path=tmp_path / "a.json")
    notes = FakeNotifier()
    bot = Bot(cfg, b, notes, MemState())
    actions = bot.run_cycle("2026-12-01")
    assert [a[0] for a in actions] == ["buy"]
    assert "AAA" in b.positions()
    assert b.account()["cash"] < 10_000
    assert "PRETEND MONEY" in bot.summary_text("2026-12-01")
