"""Thin wrapper over alpaca-py so the bot logic can be tested with a fake broker."""
from datetime import datetime, timedelta, timezone

import pandas as pd
from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, QueryOrderStatus, TimeInForce
from alpaca.trading.requests import GetOrdersRequest, MarketOrderRequest


class AlpacaBroker:
    def __init__(self, cfg):
        self.trading = TradingClient(cfg.api_key, cfg.secret_key, paper=cfg.paper)
        self.data = StockHistoricalDataClient(cfg.api_key, cfg.secret_key)
        self.feed = DataFeed(cfg.data_feed)

    def market_open(self) -> bool:
        return bool(self.trading.get_clock().is_open)

    def account(self) -> dict:
        a = self.trading.get_account()
        if a.trading_blocked or a.account_blocked:
            raise RuntimeError("Alpaca account is blocked from trading")
        return {
            "equity": float(a.equity),
            "last_equity": float(a.last_equity),
            "buying_power": float(a.buying_power),
            "cash": float(a.cash),
        }

    def positions(self) -> dict:
        return {
            p.symbol: {
                "qty": float(p.qty),
                "avg_entry_price": float(p.avg_entry_price),
                "current_price": float(p.current_price),
                "unrealized_pl": float(p.unrealized_pl),
            }
            for p in self.trading.get_all_positions()
        }

    def open_order_symbols(self) -> set:
        orders = self.trading.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN))
        return {o.symbol for o in orders}

    def daily_bars(self, symbols, bars_needed: int) -> dict:
        start = datetime.now(timezone.utc) - timedelta(days=int(bars_needed * 1.6) + 10)
        req = StockBarsRequest(symbol_or_symbols=list(symbols), timeframe=TimeFrame.Day, start=start, feed=self.feed)
        df = self.data.get_stock_bars(req).df
        out = {}
        if df.empty:
            return out
        for sym in symbols:
            if sym in df.index.get_level_values(0):
                out[sym] = df.xs(sym, level=0)[["open", "high", "low", "close", "volume"]].sort_index()
        return out

    def submit_market(self, symbol: str, qty: float, side: str) -> str:
        order = self.trading.submit_order(
            MarketOrderRequest(
                symbol=symbol,
                qty=qty,
                side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
                time_in_force=TimeInForce.DAY,
            )
        )
        return str(order.id)


def bars_to_frame(rows) -> pd.DataFrame:
    """Helper for tests/backtests: list of dicts -> OHLCV frame."""
    return pd.DataFrame(rows)[["open", "high", "low", "close", "volume"]]
