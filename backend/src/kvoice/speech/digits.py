"""Turns spoken digits and amounts into numbers. Rules only, no ML."""
import re

WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3", "four": "4",
         "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
         # Hindi, as Whisper writes it in Latin letters
         "shunya": "0", "ek": "1", "do": "2", "teen": "3", "tin": "3", "char": "4", "chaar": "4", "paanch": "5", "panch": "5",
         "chhe": "6", "chhah": "6", "che": "6", "saat": "7", "sat": "7", "aath": "8", "ath": "8", "nau": "9"}
REPEAT = {"double": 2, "triple": 3}


def to_digits(text):
    """'double five 1 two' -> '5512'. shortcut: homophones like 'for'/'to' are ignored, add them if STT emits them."""
    out, n = [], 1
    for tok in re.findall(r"\d|[a-z]+", text.lower()):
        if tok in REPEAT:
            n = REPEAT[tok]
            continue
        d = tok if tok.isdigit() else WORDS.get(tok)
        if d:
            out.append(d * n)
        n = 1
    return "".join(out)


def parse_amount(text):
    """'1.5 lakh' -> 150000, '50,000' -> 50000, '60k' -> 60000. shortcut: number words like 'fifty thousand' not parsed; Whisper usually writes digits."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(lakhs?|lacs?|k\b|thousand)?", text.lower().replace(",", ""))
    if not m:
        return None
    unit = m.group(2) or ""
    mult = 100000 if unit.startswith("la") else 1000 if unit in ("k", "thousand") else 1
    return int(float(m.group(1)) * mult)


def parse_tenure(text):
    m = re.search(r"(\d+)\s*months?", text.lower())
    return int(m.group(1)) if m else None


def spoken_inr(n):
    if n >= 100000:
        return f"{n / 100000:g} lakh rupees"
    return f"{n // 1000} thousand rupees" if n % 1000 == 0 else f"{n} rupees"
