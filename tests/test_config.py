import pytest

from stockbot import config


def write(tmp_path, yaml_text, env_text):
    (tmp_path / "c.yaml").write_text(yaml_text)
    (tmp_path / ".env").write_text(env_text)
    return str(tmp_path / "c.yaml"), str(tmp_path / ".env")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ["ALPACA_API_KEY", "ALPACA_SECRET_KEY", "ALLOW_LIVE_TRADING"]:
        monkeypatch.delenv(k, raising=False)


def test_live_trading_requires_opt_in(tmp_path):
    c, e = write(tmp_path, "broker: alpaca\npaper: false\nwatchlist: [AAPL]\n", "ALPACA_API_KEY=a\nALPACA_SECRET_KEY=b\n")
    with pytest.raises(config.ConfigError, match="REAL MONEY"):
        config.load(c, e)


def test_watchlist_parsing(tmp_path):
    c, e = write(tmp_path, "watchlist: [aapl, {symbol: spy, strategy: mean_reversion}]\n", "ALPACA_API_KEY=a\nALPACA_SECRET_KEY=b\n")
    cfg = config.load(c, e)
    assert cfg.paper and cfg.watchlist == [("AAPL", "ma_rsi"), ("SPY", "mean_reversion")]


def test_bad_strategy_rejected(tmp_path):
    c, e = write(tmp_path, "watchlist: [{symbol: X, strategy: yolo}]\n", "ALPACA_API_KEY=a\nALPACA_SECRET_KEY=b\n")
    with pytest.raises(config.ConfigError, match="unknown strategy"):
        config.load(c, e)


def test_example_config_is_valid(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "a")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "b")
    cfg = config.load("config.example.yaml", str(tmp_path / "none.env"))
    assert len(cfg.watchlist) == 5


def test_sim_needs_no_keys(tmp_path):
    c, e = write(tmp_path, "broker: sim\nstarting_cash: 5000\nwatchlist: [SPY]\n", "")
    cfg = config.load(c, e)
    assert cfg.broker == "sim" and cfg.starting_cash == 5000 and cfg.mode == "PRETEND MONEY"


def test_alpaca_needs_keys(tmp_path):
    c, e = write(tmp_path, "broker: alpaca\nwatchlist: [SPY]\n", "")
    with pytest.raises(config.ConfigError, match="ALPACA_API_KEY"):
        config.load(c, e)
