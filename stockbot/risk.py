"""Position sizing and protective exits. Pure functions so they are easy to test."""
import math


def position_size(equity: float, buying_power: float, price: float, max_position_pct: float) -> int:
    """Whole shares to buy: capped by % of equity and by available buying power."""
    if price <= 0:
        return 0
    budget = min(equity * max_position_pct, buying_power)
    return max(0, math.floor(budget / price))


def protective_exit(entry_price: float, current_price: float, stop_loss_pct: float, take_profit_pct: float):
    """Return 'stop_loss', 'take_profit' or None."""
    if entry_price <= 0:
        return None
    change = current_price / entry_price - 1
    if stop_loss_pct and change <= -stop_loss_pct:
        return "stop_loss"
    if take_profit_pct and change >= take_profit_pct:
        return "take_profit"
    return None


def daily_loss_breached(equity: float, last_equity: float, max_daily_loss_pct: float) -> bool:
    if last_equity <= 0 or not max_daily_loss_pct:
        return False
    return (equity / last_equity - 1) <= -max_daily_loss_pct
