"""Phase 0: environment check. --roundtrip records 3 s from the mic and plays it back."""
import shutil
import sys

import sounddevice as sd

print("python", sys.version.split()[0])
import torch
print("torch", torch.__version__, "cuda", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "")
import ctranslate2
print("ctranslate2", ctranslate2.__version__, "cuda devices", ctranslate2.get_cuda_device_count())
print("espeak-ng", shutil.which("espeak-ng") or "not on PATH (kokoro bundles espeakng-loader, usually fine)")
print("default input :", sd.query_devices(kind="input")["name"])
print("default output:", sd.query_devices(kind="output")["name"])

if "--roundtrip" in sys.argv:
    print("Recording 3 s: say something...")
    rec = sd.rec(3 * 16000, samplerate=16000, channels=1, dtype="float32")
    sd.wait()
    print(f"peak level {abs(rec).max():.3f} (near 0 means the mic is silent or muted)")
    print("Playing it back...")
    sd.play(rec, 16000)
    sd.wait()
    print("Round trip done. Did you hear yourself?")
