"""Kokoro TTS. Streams sentence by sentence; scripted lines are pre-rendered at startup.
shortcut: no Piper fallback yet; add it if Kokoro/eSpeak fails on the demo machine."""
import numpy as np
from kokoro import KPipeline


class TTS:
    def __init__(self, cfg):
        self.c = cfg["tts"]
        self.pipe = KPipeline(lang_code=self.c["lang"], repo_id="hexgrad/Kokoro-82M")
        self.cache = {}

    def stream(self, text, slow=False):
        """Yields float32 chunks at 24 kHz, one per sentence. Cached lines come back at once."""
        speed = self.c["slow_speed"] if slow else self.c["speed"]
        if not slow and text in self.cache:
            yield self.cache[text]
            return
        for r in self.pipe(text, voice=self.c["voice"], speed=speed, split_pattern=r"(?<=[.!?])\s+"):
            if r.audio is not None:
                yield r.audio.numpy().astype(np.float32)

    def warm(self, lines):
        for t in lines:
            self.cache[t] = np.concatenate(list(self.stream(t)))
