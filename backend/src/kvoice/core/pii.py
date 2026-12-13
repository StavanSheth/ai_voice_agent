"""Detects and masks ID-like text before it is logged or sent to the LLM."""
import re

from kvoice.speech.digits import to_digits

PAN = re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")
RUN = re.compile(r"\d[\d \-]*\d")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b")


def _long_runs(text):
    return [r for r in RUN.findall(text) if len(re.sub(r"\D", "", r)) >= 9]


def is_sensitive(text, allowed=()):
    """True for a PAN, Aadhaar or account-like number that is not one of the demo values."""
    allowed = {a.upper() for a in allowed}
    if any(p.upper() not in allowed for p in PAN.findall(text)):
        return True
    runs = [re.sub(r"\D", "", r) for r in _long_runs(text)]
    spoken = to_digits(text)  # catches numbers said as words
    if len(spoken) >= 9:
        runs.append(spoken)
    return any(r not in allowed for r in runs)


def mask(text, secrets=None):
    """secrets: {value: placeholder} for known identity values (names, address...)."""
    for v, tag in sorted((secrets or {}).items(), key=lambda x: -len(x[0])):
        text = re.sub(re.escape(v), tag, text, flags=re.I)
    text = EMAIL.sub("[EMAIL]", DATE.sub("[DATE]", text))
    text = PAN.sub("[masked]", text)
    for r in _long_runs(text):
        text = text.replace(r, "[masked]")
    return text


def mask_data(d):
    """For the database: keep enough to debug, not enough to identify. PAN ABxxxxxx4D, email v***@gmail.com."""
    if isinstance(d, dict):
        return {k: mask_data(v) if k not in ("first_name", "last_name", "father_name", "flat", "line1", "landmark")
                else (str(v)[:1] + "***" if v else v) for k, v in d.items()}
    if isinstance(d, list):
        return [mask_data(x) for x in d]
    if isinstance(d, str):
        if PAN.fullmatch(d):
            return d[:2] + "xxxxxx" + d[-2:]
        if EMAIL.fullmatch(d):
            return d[0] + "***@" + d.split("@")[1]
        if re.fullmatch(r"\d{10}", d):
            return d[:2] + "xxxxxx" + d[-2:]
        if DATE.fullmatch(d):
            return d[:4] + "-xx-xx"
    return d
