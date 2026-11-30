"""Command line: python -m stockbot {run,once,signals,summary,backtest,test-email}"""
import argparse
import logging
import sys
from pathlib import Path

from . import backtest, config


def setup_logging():
    Path("logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler("logs/stockbot.log")],
    )


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stockbot")
    ap.add_argument("--config", default="config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="run forever, checking every check_interval_minutes")
    once = sub.add_parser("once", help="run a single trading cycle now")
    once.add_argument("--force", action="store_true", help="run even if the market is closed (orders queue for the open)")
    sub.add_parser("signals", help="print current signals, place no orders")
    sub.add_parser("summary", help="print the account summary")
    sub.add_parser("test-email", help="send a test email")
    bt = sub.add_parser("backtest", help="backtest a symbol on daily bars")
    bt.add_argument("symbol")
    bt.add_argument("--strategy")
    bt.add_argument("--years", type=float, default=3)
    bt.add_argument("--trades", action="store_true", help="list every trade")
    args = ap.parse_args(argv)

    setup_logging()
    try:
        cfg = config.load(args.config)
    except config.ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    from .bot import Bot, market_day
    from .notifier import EmailNotifier
    from .state import State

    if cfg.broker == "sim":
        from .sim_broker import SimBroker
        broker = SimBroker(cfg)
    else:
        from .broker import AlpacaBroker
        broker = AlpacaBroker(cfg)
    notifier = EmailNotifier(cfg.email)
    bot = Bot(cfg, broker, notifier, State())

    if args.cmd == "run":
        bot.run_forever()
    elif args.cmd == "once":
        if not args.force and not broker.market_open():
            print("Market is closed. Use --force to run anyway.")
            return 0
        actions = bot.run_cycle()
        print(f"{len(actions)} order(s)" + ("" if not actions else ":"))
        for a in actions:
            print("  ", a[0].upper(), a[2], a[1], "-", a[4])
    elif args.cmd == "signals":
        for sym, (strat, sig, price) in bot.current_signals().items():
            print(f"{sym:6} {strat:15} {sig.upper():5} last ${price:,.2f}")
    elif args.cmd == "summary":
        print(bot.summary_text(market_day()))
    elif args.cmd == "test-email":
        ok = notifier.send("Test email", "If you can read this, email alerts work.")
        print("Sent." if ok else "Not sent; check SMTP settings in .env and logs/stockbot.log")
        return 0 if ok else 1
    elif args.cmd == "backtest":
        sym = args.symbol.upper()
        strat = args.strategy or dict(cfg.watchlist).get(sym, cfg.default_strategy)
        bars = broker.daily_bars([sym], int(args.years * 252)).get(sym)
        if bars is None or bars.empty:
            print(f"No data for {sym}")
            return 1
        res = backtest.run(bars, strat, cfg.params_for(strat), cfg.risk.stop_loss_pct, cfg.risk.take_profit_pct)
        print(f"{sym} / {strat}, {bars.index[0]:%Y-%m-%d} to {bars.index[-1]:%Y-%m-%d} ({len(bars)} bars)")
        print(res)
        if args.trades:
            print("\n".join(res.log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
