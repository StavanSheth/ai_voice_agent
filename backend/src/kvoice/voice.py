"""Turn loop: mic -> STT -> journey -> UI events + TTS. Taps and typed text from the app use the same queue,
so turns are handled one at a time. Barge-in: speech start stops playback. Each run is one DB session."""
import queue
import re
import threading
import time
import uuid

from rapidfuzz import fuzz

from kvoice.nlu import is_no, is_yes, match_option

# heard on its own, these are noise or politeness, never an answer (seen live: "Ciao.", "Sorry.", "I'm sorry, I'm sorry.")
FILLER = {"sorry", "im sorry", "im sorry im sorry", "ciao", "hmm", "huh", "ah", "uh", "um", "excuse me", "oh sorry", "okay sorry"}

TAP_WAIT = {"home", "permissions", "consent"}  # screens waiting for a tap, so silence is not nagged
TAP_STEPS = {"submit", "authorise", "consent", "dialogs"}


class VoiceLoop:
    def __init__(self, cfg, journey, ui, db=None, stt=None, tts=None, mic=None, player=None):
        self.cfg, self.j, self.ui, self.db = cfg, journey, ui, db
        self.stt, self.tts, self.mic, self.player = stt, tts, mic, player
        self.inq, self.slow, self.sid, self.said = queue.Queue(), False, None, ""
        self.muted, self.last_lines = False, []

    # ---- inputs, from any thread ----
    def tap(self, target):
        self.inq.put(("tap", f"tap:{target}"))

    def text(self, t):
        self.ui.post("you", t)
        self.inq.put(("text", t))

    def input(self, field, value):
        """A value typed into a form field: same checks as speech, no Gemini needed."""
        self.ui.post("you", f"(typed) {value if field != 'pan' else '[PAN]'}")
        self.inq.put(("typed", f"set:{field}={value.replace(chr(10), ' ')}"))

    def set_muted(self, on):
        """Stop button: silence the agent now and stop listening, until resumed. Taps and typing still work."""
        self.muted = on
        if on and self.player:
            self.player.stop()
        self.ui.post("status", "stopped" if on else "listening")

    def new_session(self):
        self.inq.put(("system", "__new__"))

    # ---- worker ----
    def handle(self, text, source="system"):
        if text == "__new__" or self.sid is None:
            self.sid, self.slow = uuid.uuid4().hex[:12], False
            if self.player:
                self.player.stop()
            if self.db:
                self.db.start_session(self.sid, self.cfg["scenario"])
            self.ui.post("session", self.sid)
            text = "__start__"
        t0 = time.perf_counter()
        out = self.j.turn(text, self.sid)
        if self.db:
            self.db.turn(self.sid, source, text, out, (time.perf_counter() - t0) * 1000)
        self.ui.post("events", out["events"])
        self.ui.post("hushed", bool(out.get("hushed")))
        self.slow = self.slow or any(e["type"] == "tts_rate" for e in out["events"])
        if out["reply"]:
            self.said = " ".join(out["reply"])
            self.last_lines = list(out["reply"])
            if self.player and not self.muted:
                self.player.play(self._spoken(out["reply"]))
            else:
                for line in out["reply"]:
                    self.ui.post("agent", line)
        return out

    def _spoken(self, lines):
        """Audio chunks; each subtitle line is posted when its first chunk is played, so text and voice stay in step."""
        for line in lines:
            first = True
            for c in self.tts.stream(line, self.slow):
                if first:
                    self.ui.post("agent", line)
                    first = False
                yield c

    def _silence_ok(self):
        s = self.j.state(self.sid)
        return not (s.get("ended") or s.get("hushed") or self.muted or (self.player and self.player.playing) or s.get("screen") in TAP_WAIT
                    or s.get("step") in TAP_STEPS or s.get("pending") == self.j.line("wait"))

    def _hotwords(self):
        """Words the current screen expects, so Whisper spells them right ("Salaried", not "Salary reading")."""
        if not self.sid:
            return None
        c = self.j.context(self.j.state(self.sid))
        words = list(c.get("options", []))
        for v in c.get("fields", {}).values():
            words += v if isinstance(v, list) else []
        return ", ".join(["yes", "no", "change", "CIBIL", "KYC", "EMI", "RING", *words])

    def _answer_like(self, text):
        """Yes/no, a number, or one of the options the screen asked for: a reply, even if the agent just said those words."""
        opts = [w.strip() for w in (self._hotwords() or "").split(",") if w.strip() and w.strip() not in ("yes", "no", "change")]
        return is_yes(text) or is_no(text) or bool(re.search(r"\d", text)) or bool(opts and match_option(text, opts, 85))

    def _busy(self):
        return self.muted or self.player.playing

    def _listen(self):
        barge = self.cfg["audio"].get("barge_in", False)
        while True:
            if self.muted or (not barge and self._busy()):  # half-duplex: never listen while the agent talks
                self.ui.post("status", "stopped" if self.muted else "speaking")
                while self._busy():
                    time.sleep(0.05)
                time.sleep(self.cfg["audio"].get("echo_tail_s", 0.5))
                self.mic.flush()
                continue
            st = self.j.state(self.sid) if self.sid else {}
            otp = st.get("step") in ("otp", "otp_confirm")
            # numbers: wait longer before ending the turn and decode carefully, so fast or paused digits aren't cut
            numbers = otp or st.get("screen") == "mobile" or (st.get("screen") == "income" and isinstance(st.get("step"), int)
                                                               and bool(self.cfg["income_fields"][st["step"]].get("number")))
            self.ui.post("status", "listening")
            cut = []

            def interrupt():
                if self.player.playing:
                    cut.append(self.last_lines)
                self.player.stop()
            audio = self.mic.listen(otp=numbers, on_start=interrupt if barge else None,
                                    abort=(lambda: self.muted) if barge else self._busy,
                                    playing=(lambda: self.player.playing) if barge else None)
            if audio is None and (self.muted or (not barge and self._busy())):
                continue
            if audio is None:
                if self.sid and self._silence_ok():
                    self.inq.put(("voice", ""))
                continue
            self.ui.post("status", "thinking")
            text, conf = self.stt.transcribe(audio, otp=numbers, hotwords=self._hotwords())
            # no headset: drop near-copies of the agent's own line ("Are you still?", "Thanks"), but never a real answer:
            # "Self employed" is inside "You can say Salaried, Self employed..." and must get through
            echo = (self.said and fuzz.partial_ratio(text.lower(), self.said.lower()) > 85
                    and not self._answer_like(text))
            # a mumble that cut the agent off is almost always its own echo: resume, don't say "Sorry, I didn't catch that"
            # on noise, Whisper sometimes reads back its own hint list ("yes, no, change", "Travel, Business Purpose,")
            parts = [x.strip().lower() for x in text.strip(" .").split(",") if x.strip()]
            hint = {w.strip().lower() for w in (self._hotwords() or "").split(",")}
            if len(parts) >= 3 and all(x in hint for x in parts[:-1]):
                text = ""
            if echo or (cut and conf < self.cfg["stt"]["min_confidence"]) or re.sub(r"[^a-z ]", "", text.lower()).strip() in FILLER:
                text = ""
            if not text:
                if cut and cut[0]:  # cut off by noise or filler: say the line again instead of going silent
                    self.player.play(self._spoken(cut[0]))
                continue
            self.ui.post("you", text)
            self.inq.put(("voice", text if conf >= self.cfg["stt"]["min_confidence"] else "__unclear__"))

    def _work(self):
        self.handle("__new__")
        while True:
            source, text = self.inq.get()
            try:
                self.handle(text, source)
            except Exception as e:  # one bad turn must not kill the demo
                self.ui.post("agent", f"[error: {e.__class__.__name__}: {e}]")

    def start(self):
        threading.Thread(target=self._work, daemon=True).start()
        if self.mic:
            threading.Thread(target=self._listen, daemon=True).start()
        else:
            self.ui.post("status", "text")
