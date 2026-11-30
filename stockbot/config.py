"""Load config.yaml + .env and validate them before anything trades."""
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .strategies import STRATEGIES


@dataclass
class Risk:
    max_position_pct: float = 0.10
    max_open_positions: int = 5
    max_daily_loss_pct: float = 0.03
    stop_loss_pct: float = 0.07
    take_profit_pct: float = 0.20


@dataclass
class Email:
    enabled: bool = True
    send_on_trade: bool = True
    send_daily_summary: bool = True
    host: str = ""
    port: int = 587
    user: str = ""
    password: str = ""
    to: str = ""


@dataclass
class Config:
    api_key: str = ""
    secret_key: str = ""
    broker: str = "sim"          # "sim" = built-in pretend account, "alpaca" = Alpaca
    starting_cash: float = 10_000.0
    paper: bool = True
    dry_run: bool = False
    check_interval_minutes: int = 15
    data_feed: str = "iex"
    risk: Risk = field(default_factory=Risk)
    default_strategy: str = "ma_rsi"
    strategy_params: dict = field(default_factory=dict)
    watchlist: list = field(default_factory=list)  # list of (symbol, strategy)
    email: Email = field(default_factory=Email)

    @property
    def mode(self) -> str:
        if self.broker == "sim":
            return "PRETEND MONEY"
        return "PAPER" if self.paper else "LIVE (REAL MONEY)"

    def params_for(self, strategy: str) -> dict:
        return dict(self.strategy_params.get(strategy) or {})


class ConfigError(ValueError):
    pass


def load(path: str = "config.yaml", env_path: str = ".env") -> Config:
    load_dotenv(env_path)
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"{path} not found. Copy config.example.yaml to {path} and edit it.")
    raw = yaml.safe_load(p.read_text()) or {}

    broker = str(raw.get("broker", "sim")).lower()
    if broker not in ("sim", "alpaca"):
        raise ConfigError('broker must be "sim" or "alpaca"')
    starting_cash = float(raw.get("starting_cash", 10_000))
    if starting_cash <= 0:
        raise ConfigError("starting_cash must be more than 0")

    key, secret = os.getenv("ALPACA_API_KEY", ""), os.getenv("ALPACA_SECRET_KEY", "")
    if broker == "alpaca" and (not key or not secret or key.startswith("your-")):
        raise ConfigError("broker is alpaca: set ALPACA_API_KEY and ALPACA_SECRET_KEY in .env")

    paper = bool(raw.get("paper", True))
    if broker == "alpaca" and not paper and os.getenv("ALLOW_LIVE_TRADING", "").upper() != "YES":
        raise ConfigError(
            "config.yaml has paper: false (REAL MONEY) but ALLOW_LIVE_TRADING is not YES in .env. "
            "Refusing to start."
        )

    default = raw.get("default_strategy", "ma_rsi")
    watchlist = []
    for item in raw.get("watchlist") or []:
        sym, strat = (item, default) if isinstance(item, str) else (item["symbol"], item.get("strategy", default))
        if strat not in STRATEGIES:
            raise ConfigError(f"{sym}: unknown strategy {strat!r}. Choose from {sorted(STRATEGIES)}")
        watchlist.append((sym.upper().strip(), strat))
    if not watchlist:
        raise ConfigError("watchlist is empty")

    risk = Risk(**(raw.get("risk") or {}))
    if not 0 < risk.max_position_pct <= 1:
        raise ConfigError("risk.max_position_pct must be between 0 and 1")
    if risk.max_open_positions < 1:
        raise ConfigError("risk.max_open_positions must be at least 1")

    e = raw.get("email") or {}
    email = Email(
        enabled=bool(e.get("enabled", True)),
        send_on_trade=bool(e.get("send_on_trade", True)),
        send_daily_summary=bool(e.get("send_daily_summary", True)),
        host=os.getenv("SMTP_HOST", "smtp.gmail.com"),
        port=int(os.getenv("SMTP_PORT", "587")),
        user=os.getenv("SMTP_USER", ""),
        password=os.getenv("SMTP_PASSWORD", ""),
        to=os.getenv("ALERT_TO", "") or os.getenv("SMTP_USER", ""),
    )

    return Config(
        api_key=key,
        secret_key=secret,
        broker=broker,
        starting_cash=starting_cash,
        paper=paper,
        dry_run=bool(raw.get("dry_run", False)),
        check_interval_minutes=max(1, int(raw.get("check_interval_minutes", 15))),
        data_feed=raw.get("data_feed", "iex"),
        risk=risk,
        default_strategy=default,
        strategy_params=raw.get("strategy_params") or {},
        watchlist=watchlist,
        email=email,
    )
