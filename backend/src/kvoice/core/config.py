"""Loads config, copy, FAQ, fixtures and the chosen scenario into one plain dict."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]


def _y(rel):
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def flatten(items):
    for i in items:
        yield from (flatten(i) if isinstance(i, list) else [i])


def load(scenario=None):
    cfg = _y("config/app.yaml")
    cfg["copy"] = _y("config/copy/scripts.yaml")
    cfg["faq"] = _y("config/faq.yaml")
    for k in ("persona", "banks", "lenders", "pincodes"):
        cfg[k] = _y(f"fixtures/{k}.yaml")
    name = scenario or cfg["scenario"]
    sc = _y("fixtures/scenarios.yaml")["scenarios"][name]
    sc["inputs"] = list(flatten(sc.get("inputs", [])))
    ov = sc.get("overrides", {})
    cfg.update(scenario=name, scenario_run=sc, overrides=ov)
    cfg["persona"].update(ov.get("persona", {}))
    cfg["otp"]["expiry_s"] = ov.get("otp_expiry_s", cfg["otp"]["expiry_s"])
    return cfg
