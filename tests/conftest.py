import numpy as np
import pandas as pd
import pytest

from stockbot.config import Config, Email, Risk


def make_bars(closes, volume=1_000_000):
    closes = np.asarray(closes, dtype=float)
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="B", tz="UTC")
    vol = np.full(len(closes), volume, dtype=float) if np.isscalar(volume) else np.asarray(volume, float)
    return pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99, "close": closes, "volume": vol}, index=idx)


@pytest.fixture
def uptrend():
    # flat then steady rise: fast MA ends above slow MA, RSI stays < 70 thanks to pullbacks
    base = list(np.full(60, 100.0))
    rise = [100 + i * 0.5 + (2 if i % 3 == 0 else 0) * -1 for i in range(40)]
    return make_bars(base + rise)


@pytest.fixture
def downtrend():
    return make_bars(list(np.linspace(150, 100, 100)))


class FakeBroker:
    def __init__(self, bars, positions=None, equity=100_000, last_equity=100_000, pending=()):
        self.bars, self.pos, self.pending = bars, positions or {}, set(pending)
        self.acct = {"equity": equity, "last_equity": last_equity, "buying_power": equity, "cash": equity}
        self.orders = []

    def market_open(self):
        return True

    def account(self):
        return dict(self.acct)

    def positions(self):
        return dict(self.pos)

    def open_order_symbols(self):
        return set(self.pending)

    def daily_bars(self, symbols, n):
        return {s: self.bars[s] for s in symbols if s in self.bars}

    def submit_market(self, symbol, qty, side):
        self.orders.append((side, symbol, qty))
        return f"id-{len(self.orders)}"


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, subject, body):
        self.sent.append((subject, body))
        return True


class MemState:
    def __init__(self):
        self.data = {"last_trade_day": {}, "summary_sent_day": None, "last_cycle_day": None, "halted_day": None}

    def save(self):
        pass


@pytest.fixture
def cfg():
    return Config(
        api_key="k", secret_key="s",
        risk=Risk(max_position_pct=0.10, max_open_positions=2, max_daily_loss_pct=0.03, stop_loss_pct=0.07, take_profit_pct=0.20),
        strategy_params={"ma_rsi": {"fast": 10, "slow": 30, "rsi_period": 14, "rsi_max_entry": 80}},
        watchlist=[("AAA", "ma_rsi")],
        email=Email(enabled=False),
    )
