"""Tiny JSON state file so restarts don't double-trade or re-send summaries."""
import json
from pathlib import Path


class State:
    def __init__(self, path="state/state.json"):
        self.path = Path(path)
        self.data = {"last_trade_day": {}, "summary_sent_day": None, "last_cycle_day": None, "halted_day": None}
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text()))
            except json.JSONDecodeError:
                pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2))
        tmp.replace(self.path)
