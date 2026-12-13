from kvoice.core.config import load
from kvoice.journey import Journey
from kvoice.mocks import Mocks


def play(name, inputs=None):
    """Runs a scenario's scripted inputs; returns (journey, last state)."""
    cfg = load(name)
    j = Journey(cfg, Mocks(cfg))
    out = None
    for raw in inputs if inputs is not None else cfg["scenario_run"]["inputs"]:
        code = (j.state().get("otp") or {}).get("code", "") if out else ""
        bad = str((int(code[0]) + 1) % 10) + code[1:] if code else ""
        out = j.turn(raw.replace("{otp}", " ".join(code)).replace("{bad_otp}", " ".join(bad)))
    return j, out
