"""Echo-safe barge-in check with the real mic and speaker. Plays agent lines; stay quiet for the first run,
then talk over the agent in the second. Prints whether playback was cut and what was heard."""
import time
from kvoice.audio import Mic, Player
from kvoice.core.config import load
from kvoice.speech.stt import STT
from kvoice.speech.tts import TTS

cfg = load()
tts, stt, mic, player = TTS(cfg), STT(cfg), Mic(cfg), Player(cfg["tts"]["rate"])
line = ("Here are your details: Varun Sharma, father's name Rajesh Sharma, email varun dot demo at example dot com, "
        "born twelve April nineteen ninety five. Are these correct?")
for run, hint in ((1, "STAY QUIET - agent must NOT cut itself off"), (2, "TALK OVER the agent after ~2 s")):
    print(f"\nRun {run}: {hint}", flush=True)
    time.sleep(1.5)
    cut = []
    player.play(c for c in tts.stream(line))
    t0 = time.time()
    audio = mic.listen(on_start=lambda: (cut.append(time.time() - t0), player.stop()), playing=lambda: player.playing)
    text = stt.transcribe(audio)[0] if audio is not None else ""
    print(f"  cut at: {cut[0]:.1f}s" if cut else "  agent finished uninterrupted", "| heard:", repr(text))
    player.wait()
