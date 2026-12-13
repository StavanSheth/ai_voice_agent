"""Self-test without a person: Kokoro speaks OTPs through the speaker, the mic records, Whisper transcribes.
Needs speakers (not headphones). Tests the real acoustic path, not a human accent."""
import random
import time

import numpy as np
import sounddevice as sd
import torch
import torchaudio.functional as AF

from kvoice.core.config import load
from kvoice.speech.digits import to_digits
from kvoice.speech.stt import STT
from kvoice.speech.tts import TTS

cfg = load()
tts, stt = TTS(cfg), STT(cfg)
ok, n = 0, 10
for i in range(n):
    code = "".join(random.choices("0123456789", k=cfg["otp"]["length"]))
    a = np.concatenate(list(tts.stream(" ".join(code))))
    a = np.concatenate([np.zeros(6000, np.float32), a, np.zeros(9600, np.float32)])
    rec = sd.playrec(a[:, None], samplerate=24000, channels=1, dtype="float32")
    sd.wait()
    audio = AF.resample(torch.from_numpy(rec[:, 0].copy()), 24000, 16000).numpy()
    t0 = time.perf_counter()
    text, conf = stt.transcribe(audio, "The code is 4 7 1 9.")
    got = to_digits(text)
    ok += got == code
    print(f"{i + 1:>2} want {code} got {got:<6} conf {conf:.2f} peak {abs(rec).max():.2f} {(time.perf_counter() - t0) * 1000:.0f} ms '{text}'")
print(f"loopback OTP accuracy {ok}/{n}")
