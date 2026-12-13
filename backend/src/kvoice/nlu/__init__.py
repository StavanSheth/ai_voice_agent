"""Rule router: classifies an utterance before the screen sees it. Priority: control, sensitive,
language, navigation, spoken consent, frustration, off-topic, question, then the expected answer."""
import re

from rapidfuzz import fuzz, process

from kvoice.core.pii import is_sensitive

RULES = [
    ("hush", r"^\W*(please )?(stop|stopping|stop it|stop please|stop talking|pause|ruko|ruk jao|chup|chup karo|be quiet|shut up|shh+)\W*$"),
    ("stop", r"\b(end (the )?(session|call|application)|quit|goodbye|bye bye|exit)\b"),
    ("repeat", r"\b(repeat|say (that|it) again|pardon|come again)\b"),
    ("slower", r"\b(slower|slow down|too fast)\b"),
    ("wait", r"^(wait|hold on|one (sec|second|minute)|give me a (sec|second|minute))\b"),
    ("restart", r"\b(start over|restart|start again|from the beginning)\b"),
    ("back", r"\bgo back\b|\bprevious (screen|step)\b|^back$"),
    ("skip_ahead", r"\b(skip ahead|jump to|show me the offers?|skip to)\b"),
    ("spoken_consent", r"\b(accept (it|them|all|for me)|tick (it|them)|you (accept|agree|tap|tick|allow|approve)"
                       r"|(agree|allow|approve) (it )?(for|on behalf of) me|i agree|i consent|i approve)\b"),
    ("human", r"\b(connect\w*|transfer\w*|talk|speak)\b.*\b(human|person|agent|expert|executive|customer care)\b"),
    ("frustration", r"\b(stupid|useless|annoying|frustrat\w*|waste of time|hate this|ridiculous)\b"),
    ("off_topic", r"\b(will i get|get approved|chances|guarantee\w*|best (loan|lender|offer)|which (loan|lender|offer) (is|should)"
                  r"|invest\w*|stock|weather|cricket|movie)\b"),
]
HINDI = re.compile(r"[ऀ-ॿ]")  # Devanagari script only; Hinglish in Latin letters is understood (Gemini, yes/no words)
QUESTION = re.compile(r"\?|^(what|why|how|who|where|when|is|are|can|could|will|would|do|does|should)\b", re.I)
NO = re.compile(r"\b(no|nope|nah|wrong|incorrect|not (right|correct)|that's not|nahi|nahin|nai|galat)\b", re.I)
YES = re.compile(r"\b(yes|yeah|yep|yup|correct|right|sure|ok|okay|confirm|go ahead|that's it|haan|haa|ha|ji|theek|thik|sahi|chalega|move forward|move ahead|go on|proceed|aage)\b", re.I)


def is_no(t):
    return bool(NO.search(t))


def is_yes(t):
    return bool(YES.search(t)) and not is_no(t)


def match_option(text, options, cutoff=75):
    r = process.extractOne(text.lower(), [o.lower() for o in options], scorer=fuzz.WRatio, score_cutoff=cutoff)
    return options[r[2]] if r else None


def classify(text, cfg):
    """Returns (intent, arg). 'answer' means: let the current screen handle it."""
    t = text.strip()
    if not t:
        return "silence", None
    if t == "__unclear__":  # STT confidence below threshold
        return "unclear", None
    tl = t.lower()
    p = cfg["persona"]
    found = [name for name, rx in RULES[:5] if re.search(rx, tl)]
    if found:
        return found[0], None
    if is_sensitive(t, allowed=(p["mobile"], p["pan"])):
        return "sensitive", None
    if HINDI.search(t):
        return "other_language", None
    for name, rx in RULES[5:]:
        if re.search(rx, tl):
            return name, None
    if QUESTION.search(t):
        for item in cfg["faq"]:
            if any(re.search(rf"\b{re.escape(k)}\b", tl) for k in item["keys"]):
                return "faq", item["answer"]
        return "question", None
    return "answer", None
