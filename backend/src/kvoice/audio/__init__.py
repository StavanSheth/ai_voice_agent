"""Mic capture with Silero VAD endpointing, and interruptible playback (barge-in)."""
import queue
import threading
import time

import numpy as np
import sounddevice as sd
import torch
from silero_vad import load_silero_vad


class Mic:
    """Always-open 16 kHz mono input. listen() returns one utterance, or None on silence."""

    def __init__(self, cfg):
        self.c = cfg["audio"]
        self.vad = load_silero_vad()
        self.q = queue.Queue()
        self.stream = sd.InputStream(samplerate=self.c["in_rate"], channels=1, dtype="float32",
                                     blocksize=self.c["block"], callback=lambda d, *_: self.q.put(d[:, 0].copy()))
        self.stream.start()

    def speech_prob(self, frame):
        return self.vad(torch.from_numpy(frame), self.c["in_rate"]).item()

    def flush(self):
        while not self.q.empty():
            self.q.get_nowait()

    def listen(self, otp=False, on_start=None, abort=None, playing=None):
        """Blocks until an utterance ends. on_start fires when speech begins (barge-in hook).
        abort() true -> drop what was heard and return None (the agent was stopped).
        playing() true -> the agent is talking: only clearly louder-than-echo speech starts a turn (echo-safe barge-in)."""
        c, rate, block = self.c, self.c["in_rate"], self.c["block"]
        end_frames = int((c["endpoint_otp_s"] if otp else c["endpoint_s"]) * rate / block)
        pre, frames, silent, started = [], [], 0, False
        echo, hits, last_play, warm = 1e-4, 0, 0.0, 0
        t0 = time.time()
        self.vad.reset_states()
        while True:
            try:
                f = self.q.get(timeout=1)
            except queue.Empty:  # mic stream stalled; don't hang forever
                if time.time() - t0 > c["no_speech_s"] and not started:
                    return None
                continue
            if abort and abort():
                return None
            prob = self.speech_prob(f)
            speech = prob >= c["vad_threshold"]
            if not started:
                pre = (pre + [f])[-8:]  # keep ~250 ms before speech so first syllable isn't cut
                if playing and playing():
                    # shortcut: loudness gate, not real echo cancellation; a headset or WebRTC AEC is the upgrade
                    last_play, rms = time.time(), float(np.sqrt(np.mean(f ** 2)))
                    warm += 1
                    if warm <= 10:  # first ~0.3 s of agent audio: learn its echo level, never barge
                        echo = max(echo, rms) if warm == 1 else 0.8 * echo + 0.2 * rms
                        continue
                    loud = prob >= c.get("barge_vad", 0.85) and rms > c.get("barge_ratio", 2.5) * echo
                    hits = hits + 1 if loud else 0
                    if not loud:
                        echo = 0.95 * echo + 0.05 * rms  # running level of the agent's own voice in the mic
                    speech = hits >= c.get("barge_frames", 8)
                    if not speech:
                        t0 = time.time()
                        continue
                elif time.time() - last_play < c.get("echo_tail_s", 0.4):
                    warm = 0
                    continue
                if speech:
                    started, frames = True, pre[:]
                    if on_start:
                        on_start()
                elif time.time() - t0 > c["no_speech_s"]:
                    return None
                continue
            frames.append(f)
            silent = 0 if speech else silent + 1
            if silent >= end_frames or len(frames) * block > c["max_utterance_s"] * rate:
                return np.concatenate(frames)


class Player:
    """Plays chunks in a thread; stop() cuts playback at once (barge-in)."""

    def __init__(self, rate):
        self.rate, self._stop, self.thread = rate, threading.Event(), None

    def play(self, chunks):
        self.stop()
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, args=(chunks,), daemon=True)
        self.thread.start()

    def _run(self, chunks):
        with sd.OutputStream(samplerate=self.rate, channels=1, dtype="float32") as out:
            for ch in chunks:
                for i in range(0, len(ch), 2400):  # 100 ms writes so stop() reacts fast
                    if self._stop.is_set():
                        return
                    out.write(np.ascontiguousarray(ch[i:i + 2400], dtype="float32"))

    def stop(self):
        self._stop.set()
        if self.thread:
            self.thread.join()

    @property
    def playing(self):
        return bool(self.thread and self.thread.is_alive())

    def wait(self):
        if self.thread:
            self.thread.join()
