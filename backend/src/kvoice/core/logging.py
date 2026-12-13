"""One JSON line per turn, PII-masked. Transcripts only, never audio."""
import json
import time

from kvoice.core.config import ROOT
from kvoice.core.pii import mask

LOG = ROOT / "logs" / "turns.jsonl"


def log_turn(user, state, ms):
    LOG.parent.mkdir(exist_ok=True)
    rec = {"ts": time.time(), "user": mask(user), "screen": state.get("screen"), "step": state.get("step"),
           "reply": [mask(r) for r in state.get("reply", [])], "retries": state.get("retries"),
           "outcome": state.get("outcome"), "ms": round(ms)}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, default=str) + "\n")
