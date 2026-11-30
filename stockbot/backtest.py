"""Simple long-only daily backtest: trade at the close, same rules as live."""
from dataclasses import dataclass

import pandas as pd

from . import risk
from .strategies import BUY, SELL, signals


@dataclass
class Result:
    total_return: float
    buy_hold_return: float
    trades: int
    win_rate: float
    max_drawdown: float
    log: list

    def __str__(self):
        out = [
            f"Strategy return:   {self.total_return:+.2%}",
            f"Buy & hold return: {self.buy_hold_return:+.2%}",
            f"Round trips:       {self.trades}",
            f"Win rate:          {self.win_rate:.0%}" if self.trades else "Win rate:          n/a",
            f"Max drawdown:      {self.max_drawdown:.2%}",
        ]
        return "\n".join(out)


def run(df: pd.DataFrame, strategy: str, params: dict, stop_loss_pct=0.0, take_profit_pct=0.0, fee_pct=0.0005) -> Result:
    sig = signals(strategy, df, params)
    close = df["close"]
    cash, shares, entry = 1.0, 0.0, 0.0
    equity, wins, trades, log = [], 0, 0, []
    for ts, price, s in zip(df.index, close, sig):
        if shares:
            reason = risk.protective_exit(entry, price, stop_loss_pct, take_profit_pct) or ("signal" if s == SELL else None)
            if reason:
                cash = shares * price * (1 - fee_pct)
                trades += 1
                wins += price > entry
                log.append(f"{ts:%Y-%m-%d} SELL @ {price:.2f} ({reason}, {price / entry - 1:+.1%})")
                shares = 0.0
        elif s == BUY:
            shares, entry, cash = cash * (1 - fee_pct) / price, price, 0.0
            log.append(f"{ts:%Y-%m-%d} BUY  @ {price:.2f}")
        equity.append(cash + shares * price)
    eq = pd.Series(equity, index=df.index)
    drawdown = (eq / eq.cummax() - 1).min() if len(eq) else 0.0
    return Result(
        total_return=eq.iloc[-1] - 1 if len(eq) else 0.0,
        buy_hold_return=close.iloc[-1] / close.iloc[0] - 1 if len(close) else 0.0,
        trades=trades,
        win_rate=wins / trades if trades else 0.0,
        max_drawdown=float(drawdown),
        log=log,
    )
