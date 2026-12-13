"""Phase 2: TTS timing. Time to first audio for a new line (target under 300 ms), cache warm-up time,
and plays a few lines so you can judge the voice. --voice NAME tries another Kokoro voice."""
import sys
import time

from kvoice.audio import Player
from kvoice.core.config import load
from kvoice.journey import Journey
from kvoice.mocks import Mocks
from kvoice.speech.tts import TTS

cfg = load()
if "--voice" in sys.argv:
    cfg["tts"]["voice"] = sys.argv[sys.argv.index("--voice") + 1]
tts = TTS(cfg)
list(tts.stream("Warm up."))

j = Journey(cfg, Mocks(cfg))
static = []
for k in cfg["copy"]:
    try:
        static.append(j.line(k))
    except (KeyError, IndexError):
        pass  # line needs runtime values; synthesised live
t0 = time.perf_counter()
tts.warm(static)
print(f"pre-rendered {len(static)} scripted lines in {time.perf_counter() - t0:.1f} s")

firsts = []
for text in ["I heard 4 7 1 9. Is that correct?", "Good news, 3 lenders matched. Alpha Finance, up to 1.5 lakh rupees at 18 percent a year.",
             "Your data is encrypted and used only for this loan application."]:
    t0 = time.perf_counter()
    next(tts.stream(text))
    firsts.append((time.perf_counter() - t0) * 1000)
    print(f"first audio {firsts[-1]:.0f} ms  '{text[:50]}'")
t0 = time.perf_counter()
next(tts.stream(static[0]))
print(f"cached line {(time.perf_counter() - t0) * 1000:.1f} ms")

p = Player(cfg["tts"]["rate"])
for text in [static[0], "I heard 4 7 1 9. Is that correct?"]:
    p.play(tts.stream(text))
    p.wait()
