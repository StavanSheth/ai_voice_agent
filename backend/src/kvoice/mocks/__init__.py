"""Local stand-ins for every service except Gemini. No network. Scenario overrides switch failures on.
shortcut: CKYC, bureau, WhatsApp and AA statement are not modelled beyond what the screens need; add stubs when a screen reads them."""
import random
import re

PAN_FORMAT = re.compile(r"[A-Z]{5}\d{4}[A-Z]")


def emi(principal, annual_rate, months):
    r = annual_rate / 1200
    return round(principal * r * (1 + r) ** months / ((1 + r) ** months - 1))


class Mocks:
    def __init__(self, cfg):
        self.cfg, self.ov = cfg, cfg["overrides"]

    def otp_issue(self):
        return "".join(random.choices("0123456789", k=self.cfg["otp"]["length"]))

    def mobile_ok(self, number):
        # "*" in the allowlist: any valid Indian mobile works (the user may type their own; OTP is mock anyway)
        ok = number in self.cfg["allowlist"] or ("*" in self.cfg["allowlist"] and re.fullmatch(r"[6-9]\d{9}", number))
        return self.ov.get("mobile_allowlisted", True) and bool(ok)

    def pan_check(self, pan):
        """Returns valid, invalid or name_mismatch."""
        if not PAN_FORMAT.fullmatch(pan):
            return "invalid"
        return self.ov.get("pan_result", "valid")

    def pincode(self, pin):
        pin = str(pin)
        # shortcut: unknown but well-formed pincodes pass with no city; a real pincode API is the upgrade
        return self.cfg["pincodes"].get(pin) or (f"pincode {pin}" if re.fullmatch(r"[1-9]\d{5}", pin) else None)

    def eligibility(self, income, employment, verified):
        """MOCK RULES from fixtures/lenders.yaml, not Kissht policy."""
        out = []
        for l in self.cfg["lenders"]:
            why = ("income below the lender's minimum" if income < l["min_income"]
                   else "employment type not covered" if employment not in l["employment"]
                   else "needs verified income" if l["needs_verified"] and not verified else None)
            amount = l["max_amount"] if verified else min(l["max_amount"], self.cfg["offers"]["basic_cap"])
            out.append({"lender": l["name"], "matched": why is None, "reason": why, "amount": amount, "rate": l["rate"],
                        "tenure": self.cfg["offers"]["default_tenure"], "emi": emi(amount, l["rate"], self.cfg["offers"]["default_tenure"])})
        return out
