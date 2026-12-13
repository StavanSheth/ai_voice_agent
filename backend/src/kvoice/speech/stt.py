"""faster-whisper on GPU, CPU fallback. Returns text and a 0-1 confidence."""
import math
import re

import torch  # noqa: F401  loads the CUDA/cuDNN DLLs that CTranslate2 needs on Windows
from faster_whisper import WhisperModel

from kvoice.core.config import ROOT


# Whisper's classic inventions on noise, breath or room sound (seen live: "Thank you.", "Like.", "I'll see you next time.")
HALLUCINATIONS = {"you", "thank you", "thanks for watching", "thank you for watching", "bye", "like", "so",
                  "i'll see you next time", "thank you very much", "thank you so much", "amen", "see you next time", "until then", "okay", "oh", "uh", "um", "hmm"}


class STT:
    def __init__(self, cfg):
        c = cfg["stt"]
        self.c = c
        try:
            self.model = WhisperModel(c["model"], device=c["device"], compute_type=c["compute_type"],
                                      download_root=str(ROOT / "models"))
            self.device = c["device"]
        except Exception as e:  # missing CUDA/cuDNN: fall back to CPU, as the plan says
            print(f"STT GPU load failed ({e}); using {c['fallback_model']} on CPU")
            self.model = WhisperModel(c["fallback_model"], device="cpu", compute_type=c["fallback_compute"],
                                      download_root=str(ROOT / "models"))
            self.device = "cpu"

    def transcribe(self, audio, prompt=None, otp=False, hotwords=None):
        """hotwords: the words the current screen expects (options), to bias spelling: "Salaried" not "Salary reading"."""
        if len(audio) < 0.3 * 16000 or float(abs(audio).max()) < 0.01:  # too short or silent: Whisper would invent text
            return "", 0.0
        segs, _ = self.model.transcribe(audio, language="en", beam_size=self.c["otp_beam_size" if otp else "beam_size"],
                                        initial_prompt=prompt, hotwords=None if otp else hotwords,
                                        without_timestamps=True, condition_on_previous_text=False)
        segs = [s for s in segs if s.no_speech_prob < 0.6]  # Whisper itself thinks there was no speech
        text = " ".join(s.text.strip() for s in segs).strip()
        conf = math.exp(sum(s.avg_logprob for s in segs) / len(segs)) if segs else 0.0
        if re.sub(r"[^a-z' ]", "", text.lower()).strip() in HALLUCINATIONS and conf < 0.75:
            return "", 0.0
        return text, conf
