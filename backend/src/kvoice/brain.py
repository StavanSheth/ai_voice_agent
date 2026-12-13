"""Gemini understanding agent: one call per user turn. Turns English/Hindi/Hinglish speech or typing into
an intent, a plain-English answer the screen understands, extracted form fields, and answers to loan questions.
Returns None on timeout, error or rate limit, so the journey falls back to its rules. Text is PII-masked first;
OTP turns never come here (the journey checks them locally)."""
import collections
import concurrent.futures
import json
import os
import time

from kvoice.core.pii import mask

INTENTS = {"answer", "edit", "question", "stop", "repeat", "slower", "wait", "restart", "back", "skip_ahead",
           "spoken_consent", "frustration", "off_topic", "unclear"}

SYSTEM = """You are the understanding layer of the RING (by Kissht) voice assistant that guides a user through a personal-loan application.
Input is JSON: the current screen, what the assistant just asked, the options or fields it expects, and user_said
(from speech-to-text, so expect mis-heard words; or typed). The user may speak English, Hindi or Hinglish.
Reply with JSON only: {"intent": ..., "answer": ..., "fields": {...}, "reply": ..., "say": ...}

intent, one of:
- answer: the user responds to what was asked (including yes/no; haan, ji, theek hai, chalega = yes; nahi, galat = no).
- edit: the user wants to change or correct a detail (even one from an earlier screen, or the one just asked about):
  "my email is wrong, it's ...", "make income 60 thousand", "change profession to teacher", "pincode is 400702".
  Put the new values in fields using keys from editable_fields.
- question: the user asks something about loans, lending, interest, EMI, credit score, KYC, PAN, CKYC, credit bureau,
  account aggregator, data safety, the RING/Kissht app, this application or customer service.
- stop, repeat, slower, wait, restart, back: control requests.
- skip_ahead: wants to jump to a later step.
- spoken_consent: tries to give consent or permission by voice or asks you to accept, tick, allow or approve for them.
- frustration: angry or abusive.
- off_topic: anything outside loans/lending/RING customer help, or asks you to promise approval or give investment advice.
Placeholders like [FIRST_NAME], [EMAIL], [MOBILE], [PAN], [DATE] stand for the user's private details; never ask for
or invent them, and never put a placeholder into fields.
- unclear: "sorry", "ciao", "hmm" or other filler on its own (it is never yes); noise, background TV or other people, half sentences, nonsense, or text that does not fit the question.

answer (only for intent=answer): the response as short plain English the form understands, e.g. "yes", "no",
"Salaried", "50000", "verify income", "skip verification", "HDFC Bank", "SMFG and Aditya Birla, 150000 for 18 months",
"select all lenders", "done", "change my email". Use an option's exact spelling when one fits.
fields (only for intent=answer): form fields the user gave, using only the keys listed in "fields" of the input.
Only values the user actually said in user_said; never copy values from assistant_asked. A plain "yes"/"correct" has no fields.
Numbers as integers (50k, pachas hazaar -> 50000; 1.5 lakh -> 150000), emails lowercase with @ and dots, dates YYYY-MM-DD.
reply (only for intent=question): at most 2 short, friendly English sentences. Never promise approval, never ask for
real ID or account numbers, never give investment advice. If unsure, say a RING expert can help.
say: one short, warm, natural spoken sentence (max 15 words) reacting to the user like a helpful human agent would.
- intent=answer and the answer fits what was asked: a brief acknowledgement only ("Got it, thanks!", "Perfect.",
  "Done, I've updated your email."). Do not ask the next question; the app adds it. If it does not fit, say "".
- unclear, off_topic, frustration, spoken_consent, skip_ahead: your own friendly redirect that ends by re-asking
  what the assistant asked, in fresh words (do not repeat it word for word). For spoken_consent, say they need to
  tap it themselves on the screen. For frustration, be empathetic and ask if they would like a RING expert (never say you are connecting them).
- question: "" (use reply).
Vary your wording; never sound scripted. Always reply in English, whatever language the user used."""


def payload(text, ctx, secrets=None):
    """Exactly what is sent to Gemini: the turn and its context, with identity values swapped for placeholders."""
    return mask(json.dumps({**ctx, "user_said": text}, ensure_ascii=False), secrets)


class Brain:
    def __init__(self, cfg, client=None):
        g = cfg["gemini"]
        self.model, self.timeout = g["model"], g["timeout_s"]
        self.rpm = g.get("rpm") or 14  # measured free-tier limit is 15/min; one spare
        self.calls = collections.deque()
        self.last_ms, self.last_error = None, None
        self.pool = concurrent.futures.ThreadPoolExecutor(2)
        if client is None and os.environ.get("GEMINI_API_KEY"):
            from google import genai
            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"timeout": 10_000})  # API minimum is 10 s; our own 4 s cut-off is below
        self.client = client

    def _slot(self):
        now = time.time()
        while self.calls and now - self.calls[0] > 60:
            self.calls.popleft()
        if len(self.calls) >= self.rpm:
            return False
        self.calls.append(now)
        return True

    def understand(self, text, ctx, secrets=None):
        if not self.client or not self._slot():
            return None
        from google.genai import types
        t0 = time.perf_counter()
        try:
            r = self.pool.submit(
                self.client.models.generate_content,
                model=self.model, contents=payload(text, ctx, secrets),
                config=types.GenerateContentConfig(system_instruction=SYSTEM, response_mime_type="application/json",
                                                   temperature=0, max_output_tokens=400)).result(timeout=self.timeout)
            out, self.last_error = json.loads(r.text), None
        except Exception as e:  # timeout, 429, bad JSON: the rules take this turn
            self.last_error = f"{type(e).__name__}: {str(e)[:120]}"
            return None
        finally:
            self.last_ms = (time.perf_counter() - t0) * 1000
        if not isinstance(out, dict) or out.get("intent") not in INTENTS:
            return None
        if not isinstance(out.get("fields"), dict):
            out["fields"] = {}
        return out
