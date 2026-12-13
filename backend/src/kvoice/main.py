"""Text console for the journey, no UI or audio. Type tap:<target> for taps. The real app is kvoice.server.
  python -m kvoice.main [--scenario NAME]"""
import argparse
import time

from kvoice.core.config import load
from kvoice.core.logging import log_turn
from kvoice.journey import Journey
from kvoice.mocks import Mocks


def show(out):
    for e in out["events"]:
        if e["type"] == "popup" and "code" in e:
            print(f"  [SMS popup] code {e['code']}")
        elif e["type"] in ("popup", "enable", "show_screen", "end"):
            print(f"  [{e['type']}] {e.get('screen') or e.get('popup') or e.get('target') or e.get('outcome')}")
    for line in out["reply"]:
        print(f"AGENT: {line}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario")
    args = ap.parse_args()
    cfg = load(args.scenario)
    j = Journey(cfg, Mocks(cfg))
    text = "__start__"
    while True:
        t0 = time.perf_counter()
        out = j.turn(text)
        log_turn(text, out, (time.perf_counter() - t0) * 1000)
        show(out)
        try:
            text = input("YOU: ")
        except (EOFError, KeyboardInterrupt):
            break


if __name__ == "__main__":
    main()
