"""Built-in pretend-money account: no broker signup, no API keys.

Prices come from Yahoo Finance (free, via yfinance). Orders fill instantly at the
latest price. Cash and positions live in state/sim_account.json, so the account
survives restarts. Delete that file to start over.
"""
import json
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

NY = ZoneInfo("America/New_York")


def yahoo_daily_bars(symbols, bars_needed: int) -> dict:
    import yfinance as yf

    days = int(bars_needed * 1.6) + 10
    raw = yf.download(list(symbols), period=f"{days}d", interval="1d", group_by="ticker",
                      auto_adjust=True, progress=False, threads=True)
    out = {}
    for sym in symbols:
        try:
            df = raw[sym] if isinstance(raw.columns, pd.MultiIndex) else raw
        except KeyError:
            continue
        df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
        if not df.empty:
            out[sym] = df.sort_index()
    return out


class SimBroker:
    def __init__(self, cfg, fetch=yahoo_daily_bars, path="state/sim_account.json", now=None):
        self.cfg, self.fetch, self.path = cfg, fetch, Path(path)
        self._now = now or (lambda: datetime.now(NY))
        if self.path.exists():
            self.acct = json.loads(self.path.read_text())
        else:
            c = float(cfg.starting_cash)
            self.acct = {"starting_cash": c, "cash": c, "positions": {}, "last_equity": c, "equity_day": None}
            self._save()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.acct, indent=2))
        tmp.replace(self.path)

    def market_open(self) -> bool:
        """Regular hours, Mon-Fri 9:30-16:00 New York. Holidays aren't modelled;
        on a holiday prices simply don't move, so signals don't change."""
        now = self._now()
        return now.weekday() < 5 and dtime(9, 30) <= now.time() < dtime(16, 0)

    def _prices(self, symbols) -> dict:
        if not symbols:
            return {}
        bars = self.fetch(list(symbols), 5)
        return {s: float(df["close"].iloc[-1]) for s, df in bars.items() if len(df)}

    def positions(self) -> dict:
        held = self.acct["positions"]
        prices = self._prices(held.keys())
        out = {}
        for sym, p in held.items():
            px = prices.get(sym, p["avg_entry_price"])
            out[sym] = {"qty": p["qty"], "avg_entry_price": p["avg_entry_price"], "current_price": px,
                        "unrealized_pl": (px - p["avg_entry_price"]) * p["qty"]}
        return out

    def account(self) -> dict:
        equity = self.acct["cash"] + sum(p["qty"] * p["current_price"] for p in self.positions().values())
        today = self._now().date().isoformat()
        if self.acct.get("equity_day") != today:  # new day: today's P/L is measured from here
            if self.acct.get("equity_day") is not None:
                self.acct["last_equity"] = self.acct.get("equity", equity)
            self.acct["equity_day"] = today
        self.acct["equity"] = equity
        self._save()
        return {"equity": equity, "last_equity": self.acct["last_equity"], "buying_power": self.acct["cash"], "cash": self.acct["cash"]}

    def open_order_symbols(self) -> set:
        return set()  # fills are instant

    def daily_bars(self, symbols, bars_needed: int) -> dict:
        return self.fetch(list(symbols), bars_needed)

    def submit_market(self, symbol: str, qty: float, side: str) -> str:
        price = self._prices([symbol]).get(symbol)
        if price is None:
            raise RuntimeError(f"No price for {symbol}")
        pos = self.acct["positions"].get(symbol)
        if side == "buy":
            cost = qty * price
            if cost > self.acct["cash"] + 1e-9:
                raise RuntimeError(f"Not enough pretend cash: need ${cost:,.2f}, have ${self.acct['cash']:,.2f}")
            self.acct["cash"] -= cost
            if pos:
                total = pos["qty"] + qty
                pos["avg_entry_price"] = (pos["avg_entry_price"] * pos["qty"] + cost) / total
                pos["qty"] = total
            else:
                self.acct["positions"][symbol] = {"qty": qty, "avg_entry_price": price}
        else:
            if not pos or pos["qty"] < qty - 1e-9:
                raise RuntimeError(f"Can't sell {qty} {symbol}: not held")
            self.acct["cash"] += qty * price
            pos["qty"] -= qty
            if pos["qty"] <= 1e-9:
                del self.acct["positions"][symbol]
        self.acct.setdefault("history", []).append(
            {"time": self._now().isoformat(timespec="seconds"), "side": side, "symbol": symbol, "qty": qty, "price": price})
        self._save()
        return f"sim-{len(self.acct['history'])}"
