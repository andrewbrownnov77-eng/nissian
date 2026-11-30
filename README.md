# nissian: stock bot

An automated **paper-trading** bot for US stocks. It trades through [Alpaca](https://alpaca.markets) with fake money and emails you every trade plus a daily summary.

> Paper trading is the default. Switching to real money takes two deliberate settings (see the end of this file). Nothing here is financial advice: these strategies are simple examples, and backtests don't predict future results.

## What it does

Every 15 minutes while the market is open, it:

1. Pulls daily price bars for your watchlist.
2. Runs each stock's strategy and gets a signal: **BUY**, **SELL** or **HOLD**.
3. Applies risk rules, then places market orders.
4. Emails you each trade. After the close it emails a daily summary.

### Strategies (choose one per stock)

| Name | Buys when | Sells when |
|---|---|---|
| `ma_rsi` (default) | 20-day MA above 50-day MA and RSI below 70 | 20-day MA drops below 50-day MA |
| `breakout` | Close above the prior 20-day high on 1.5x average volume | Close below the 10-day MA |
| `mean_reversion` | RSI below 30 and close below the lower Bollinger band | Close back at the middle band |

### Risk rules (all in `config.yaml`)

- No more than **10% of equity** in any one stock, and **5 positions** at most.
- **Stop loss at -7%** and **take profit at +20%**. These always run, whatever the strategy says.
- **Daily loss limit of -3%**: once hit, no new buys for the rest of the day (sells still run), and you get an email.
- Trades each stock at most once a day and never sends a second order while one is still pending, so a restart can't double-buy.
- `dry_run: true` emails the signals but places no orders.

## Setup (about 10 minutes)

**1. Get Alpaca paper keys (free).** Sign up at https://app.alpaca.markets, switch to **Paper Trading**, and generate API keys.

**2. Get a Gmail app password.** Turn on 2-step verification, then create an app password at https://myaccount.google.com/apppasswords. Other providers work too; set `SMTP_HOST` and `SMTP_PORT`.

**3. Install and configure:**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # paste your keys and email settings
cp config.example.yaml config.yaml   # edit the watchlist and risk settings
```

`.env` and `config.yaml` are gitignored, so your keys are never committed.

**4. Try it:**

```bash
python -m stockbot test-email          # check that alerts reach you
python -m stockbot signals             # current signal for each stock, no orders
python -m stockbot backtest AAPL       # how the strategy did over 3 years
python -m stockbot backtest SPY --strategy mean_reversion --years 5 --trades
python -m stockbot summary             # account and positions
```

**5. Run it:**

```bash
python -m stockbot once     # one trading pass now (market must be open; --force to queue anyway)
python -m stockbot run      # run forever
```

To keep it running, leave `run` going on an always-on machine (a small VPS, or `tmux`/`nohup`), or use a systemd service. Logs are written to `logs/stockbot.log`.

## Tests

```bash
pytest -q
```

The tests use a fake broker, so they need no keys or network. They cover indicators, every strategy, position sizing, stop loss and take profit, the daily loss limit, the position cap, pending-order and once-a-day guards, dry run, and the live-trading lock.

## Going live (real money)

Run on paper for weeks first. When you're ready, you need **both**:

1. `paper: false` in `config.yaml`
2. `ALLOW_LIVE_TRADING=YES` in `.env`, along with **live** Alpaca keys

If only one is set, the bot refuses to start.

## Layout

```
stockbot/
  indicators.py   SMA, RSI, Bollinger bands
  strategies.py   ma_rsi, breakout, mean_reversion
  risk.py         sizing, stop loss / take profit, daily loss limit
  bot.py          trading loop and daily summary
  broker.py       Alpaca wrapper
  notifier.py     email (SMTP)
  backtest.py     daily backtester
  config.py       loads config.yaml and .env and validates them
  state.py        state file that survives restarts
```
