"""The trading loop: read signals, apply risk rules, place orders, send alerts."""
import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import risk
from .strategies import BUY, SELL, min_bars, signals

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")


def market_day() -> str:
    return datetime.now(NY).date().isoformat()


class Bot:
    def __init__(self, cfg, broker, notifier, state):
        self.cfg, self.broker, self.notifier, self.state = cfg, broker, notifier, state

    # ---- signals -------------------------------------------------------
    def _bars_needed(self) -> int:
        return max(min_bars(s, self.cfg.params_for(s)) for _, s in self.cfg.watchlist) + 5

    def current_signals(self) -> dict:
        """{symbol: (strategy, signal, last_close)} for the watchlist."""
        bars = self.broker.daily_bars([s for s, _ in self.cfg.watchlist], self._bars_needed())
        if not bars:
            log.error("Couldn't download any prices. Check your internet connection (or Yahoo/Alpaca is down); trying again next cycle")
            return {}
        out = {}
        for sym, strat in self.cfg.watchlist:
            df = bars.get(sym)
            params = self.cfg.params_for(strat)
            if df is None or len(df) < min_bars(strat, params):
                log.warning("%s: not enough history (%s bars), skipping", sym, 0 if df is None else len(df))
                continue
            out[sym] = (strat, signals(strat, df, params).iloc[-1], float(df["close"].iloc[-1]))
        return out

    # ---- one pass ------------------------------------------------------
    def run_cycle(self, today: str | None = None) -> list:
        today = today or market_day()
        cfg, r = self.cfg, self.cfg.risk
        acct = self.broker.account()
        positions = self.broker.positions()
        pending = self.broker.open_order_symbols()
        traded = self.state.data.setdefault("last_trade_day", {})
        trades_today = self.state.data.setdefault("trades", {}).setdefault(today, [])

        halted = risk.daily_loss_breached(acct["equity"], acct["last_equity"], r.max_daily_loss_pct)
        if halted and self.state.data.get("halted_day") != today:
            self.state.data["halted_day"] = today
            self.notifier.send(
                "Daily loss limit hit - no new buys today",
                f"Equity ${acct['equity']:,.2f} vs yesterday ${acct['last_equity']:,.2f}. "
                f"Limit is {r.max_daily_loss_pct:.0%}. Exits still run.",
            )

        sigs = self.current_signals()
        buying_power = acct["buying_power"]
        open_count = sum(1 for p in positions.values() if p["qty"] > 0)
        actions = []

        for sym, (strat, sig, price) in sigs.items():
            if sym in pending:
                log.info("%s: order already pending, skipping", sym)
                continue
            pos = positions.get(sym)
            if pos and pos["qty"] > 0:
                reason = risk.protective_exit(pos["avg_entry_price"], pos["current_price"], r.stop_loss_pct, r.take_profit_pct)
                if not reason and sig == SELL and traded.get(sym) != today:
                    reason = f"{strat} sell signal"
                if reason:
                    actions.append(("sell", sym, pos["qty"], pos["current_price"], reason, pos["unrealized_pl"]))
            elif not pos and sig == BUY:
                if halted:
                    log.info("%s: buy signal ignored, daily loss limit hit", sym)
                elif traded.get(sym) == today:
                    log.info("%s: already traded today, skipping buy", sym)
                elif open_count >= r.max_open_positions:
                    log.info("%s: buy signal ignored, %d positions open (max)", sym, open_count)
                else:
                    qty = risk.position_size(acct["equity"], buying_power, price, r.max_position_pct)
                    if qty < 1:
                        log.info("%s: not enough buying power for 1 share at $%.2f", sym, price)
                        continue
                    actions.append(("buy", sym, qty, price, f"{strat} buy signal", None))
                    buying_power -= qty * price
                    open_count += 1

        for side, sym, qty, price, reason, pl in actions:
            tag = "DRY RUN " if cfg.dry_run else ""
            try:
                order_id = "dry-run" if cfg.dry_run else self.broker.submit_market(sym, qty, side)
            except Exception as exc:  # noqa: BLE001
                log.error("%s %s failed: %s", side, sym, exc)
                self.notifier.send(f"Order FAILED: {side.upper()} {sym}", f"{qty} shares. Error: {exc}")
                continue
            traded[sym] = today
            line = f"{side.upper()} {qty:g} {sym} @ ~${price:,.2f} ({reason})"
            if pl is not None:
                line += f", P/L ${pl:,.2f}"
            trades_today.append(line)
            if cfg.email.send_on_trade:
                self.notifier.send(f"{tag}{side.upper()} {sym}", f"{tag}{line}\nOrder id: {order_id}\nMode: {cfg.mode}")
            else:
                log.info("%s%s", tag, line)

        self.state.data["last_cycle_day"] = today
        self.state.save()
        return actions

    # ---- daily summary -------------------------------------------------
    def summary_text(self, today: str) -> str:
        acct = self.broker.account()
        positions = self.broker.positions()
        change = acct["equity"] - acct["last_equity"]
        pct = change / acct["last_equity"] if acct["last_equity"] else 0
        lines = [
            f"Daily summary for {today} ({self.cfg.mode})",
            f"Equity: ${acct['equity']:,.2f} ({change:+,.2f}, {pct:+.2%})",
            f"Cash: ${acct['cash']:,.2f}   Buying power: ${acct['buying_power']:,.2f}",
            "",
            "Trades today:",
        ]
        lines += [f"  {t}" for t in self.state.data.get("trades", {}).get(today, [])] or ["  none"]
        lines += ["", "Open positions:"]
        for sym, p in sorted(positions.items()):
            lines.append(f"  {sym}: {p['qty']:g} @ ${p['avg_entry_price']:,.2f} -> ${p['current_price']:,.2f}  P/L ${p['unrealized_pl']:+,.2f}")
        if not positions:
            lines.append("  none")
        start = getattr(self.cfg, "starting_cash", 0) if self.cfg.broker == "sim" else 0
        if start:
            lines += ["", f"Since start: ${acct['equity'] - start:+,.2f} ({acct['equity'] / start - 1:+.2%}) on ${start:,.0f} pretend money"]
        return "\n".join(lines)

    def maybe_send_summary(self, today: str):
        if not self.cfg.email.send_daily_summary:
            return
        if self.state.data.get("last_cycle_day") == today and self.state.data.get("summary_sent_day") != today:
            self.notifier.send(f"Daily summary {today}", self.summary_text(today))
            self.state.data["summary_sent_day"] = today
            # keep the trade log small
            trades = self.state.data.get("trades", {})
            for day in sorted(trades)[:-30]:
                trades.pop(day)
            self.state.save()

    # ---- forever loop --------------------------------------------------
    def run_forever(self):
        mode = self.cfg.mode
        log.info("Stock bot started: %s, %d symbols, every %d min%s", mode, len(self.cfg.watchlist),
                 self.cfg.check_interval_minutes, ", DRY RUN" if self.cfg.dry_run else "")
        self.notifier.send(f"Bot started ({mode})", "Watching: " + ", ".join(f"{s} [{st}]" for s, st in self.cfg.watchlist))
        failures = 0
        while True:
            today = market_day()
            try:
                if self.broker.market_open():
                    self.run_cycle(today)
                else:
                    self.maybe_send_summary(today)
                failures = 0
            except Exception as exc:  # noqa: BLE001
                failures += 1
                log.exception("Cycle failed (%d in a row)", failures)
                if failures == 3:
                    self.notifier.send("Bot is failing", f"3 cycles in a row failed. Last error: {exc}")
            time.sleep(self.cfg.check_interval_minutes * 60)
