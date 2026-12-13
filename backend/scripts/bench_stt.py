"""Phase 1: VAD + STT latency and OTP digit accuracy.
  --synthetic  : OTPs spoken by Kokoro, no mic (smoke test only)
  --mic N      : you read N random OTPs aloud (default 50); this is the real accuracy test.
                 Your recordings are kept in tests/audio/ (your own test voice, git-ignored) so settings can be re-tuned offline.
  --replay     : re-run STT on tests/audio/ with the current settings, no mic needed.
  --prompt "x" : try an initial prompt (none by default: "The code is..." got echoed back as text)."""
import random
import statistics
import sys
import time

import numpy as np

from kvoice.core.config import ROOT, load
from kvoice.speech.digits import to_digits
from kvoice.speech.stt import STT

cfg = load()
n_digits = cfg["otp"]["length"]
PROMPT = sys.argv[sys.argv.index("--prompt") + 1] if "--prompt" in sys.argv else None
AUDIO = ROOT / "tests" / "audio"
stt = STT(cfg)
print("STT device:", stt.device)
stt.transcribe(np.zeros(16000, dtype=np.float32))  # warm-up


def run(get_audio, n, codes=None):
    ok, times = 0, []
    for i in range(n):
        code = codes[i] if codes else "".join(random.choices("0123456789", k=n_digits))
        audio = get_audio(code)
        t0 = time.perf_counter()
        text, conf = stt.transcribe(audio, PROMPT, otp=True)
        times.append((time.perf_counter() - t0) * 1000)
        got = to_digits(text)
        ok += got == code
        print(f"{i + 1:>3} want {code} got {got:<6} conf {conf:.2f} {times[-1]:.0f} ms  '{text}'")
    print(f"\nOTP accuracy {ok}/{n} = {ok / n:.0%}  (target 95%)")
    print(f"STT ms p50 {statistics.median(times):.0f}  max {max(times):.0f}")


if "--replay" in sys.argv:
    import soundfile as sf
    files = sorted(AUDIO.glob("*.wav"))
    run(lambda code: sf.read(next(f for f in files if f.stem.split("_")[1] == code), dtype="float32")[0], len(files),
        [f.stem.split("_")[1] for f in files])
elif "--synthetic" in sys.argv:
    import torch
    import torchaudio.functional as AF
    from kvoice.speech.tts import TTS
    tts = TTS(cfg)
    def speak(code):
        a = np.concatenate(list(tts.stream(" ".join(code))))
        return AF.resample(torch.from_numpy(a), 24000, 16000).numpy()
    run(speak, 10)
else:
    from kvoice.audio import Mic
    n = int(sys.argv[sys.argv.index("--mic") + 1]) if "--mic" in sys.argv else 50
    mic = Mic(cfg)
    def listen(code):
        print(f"\nRead this code once, then stop: {' '.join(code)}")
        mic.flush()
        t0 = time.perf_counter()
        a = None
        while a is None:
            a = mic.listen(otp=True)
        print(f"   utterance {len(a) / 16000:.1f} s, endpoint after {time.perf_counter() - t0:.1f} s")
        import soundfile as sf
        AUDIO.mkdir(parents=True, exist_ok=True)
        sf.write(AUDIO / f"{time.strftime('%H%M%S')}_{code}.wav", a, 16000)
        return a
    run(listen, n)
