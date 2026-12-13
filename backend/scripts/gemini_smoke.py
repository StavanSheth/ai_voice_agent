"""Drives the journey with the real Gemini on odd and Hinglish input; prints intent, reply and latency. ~12 calls."""
from dotenv import load_dotenv
from kvoice.brain import Brain
from kvoice.core.config import ROOT, load
from kvoice.journey import Journey
from kvoice.mocks import Mocks

load_dotenv(ROOT.parent / ".env")
cfg = load("happy")
b = Brain(cfg)
j = Journey(cfg, Mocks(cfg), b)
steps = ["__start__", "haan bilkul sahi hai", "tap:submit", "{otp}", "yes",
         "mera email galat hai, varun dot sharma at gmail dot com kar do", "haan ab theek hai", "tap:apply_now",
         "tap:read_accept", "tap:allow_sms", "tap:allow_location", "tap:allow_phone",
         "main ek software engineer hoon, naukri karta hoon, mahine ka pachas hazaar", "what is CIBIL score?",
         "bhai cricket score kya hua", "uh the the... [TV noise] breaking news tonight", "bank mein aata hai", "do log kamate hain",
         "medical ke liye chahiye", "haan"]
for raw in steps:
    code = (j.state().get("otp") or {}).get("code", "")
    b.last_ms = None
    out = j.turn(raw.replace("{otp}", " ".join(code)))
    ms = ("ERR " if b.last_error else "") + (f"{b.last_ms:.0f}ms" if b.last_ms else "rules")
    print(f"[{out['screen']}:{out['step']}] {raw!r:60.60} {ms:>7} -> {' | '.join(out['reply'])[:150]}")
print("income:", j.state()["data"].get("income"), "| personal email:", j.state()["data"]["personal"]["email"])
