"""The journey: one LangGraph node per screen. A router node runs first on every turn and handles
off-script speech (questions, back, control words...); only expected answers and taps reach the screen node.

Turn in: text, or "tap:<target>" for a user tap. Out: state with reply lines and UI events."""
import copy
import re
import time
from datetime import date, datetime
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from kvoice.core.pii import mask
from kvoice.mocks import PAN_FORMAT
from kvoice.nlu import classify, is_no, is_yes, match_option
from kvoice.speech.digits import parse_amount, parse_tenure, spoken_inr, to_digits

SCREENS = ["splash", "mobile", "otp", "personal", "home", "permissions", "hold", "income", "consent",
           "pan", "address", "verify_income", "aa", "eligibility", "offers"]
AUTO = {"splash", "hold", "eligibility"}  # auto-advance, never a back target
PERMS = ("sms", "location", "phone")
FIELDS = {"first_name": "first name", "last_name": "last name", "father_name": "father's name",
          "email": "email", "dob": "date of birth"}
ADDRESS = ("flat", "line1", "line2", "landmark", "pincode", "residing_since")
LABEL = {**FIELDS, "mobile": "mobile number", "pan": "PAN", "flat": "flat and building", "line1": "address line 1",
         "line2": "address line 2", "landmark": "landmark", "pincode": "pincode", "residing_since": "residing since"}
MOBILE = re.compile(r"[6-9]\d{9}")
FIELD_WORDS = {"first name": "first_name", "last name": "last_name", "surname": "last_name", "father's name": "father_name",
               "fathers name": "father_name", "father name": "father_name", "email": "email", "email id": "email",
               "date of birth": "dob", "dob": "dob", "birthday": "dob", "mobile number": "mobile", "mobile": "mobile",
               "phone number": "mobile", "number": "mobile", "pincode": "pincode", "pin code": "pincode",
               "landmark": "landmark", "flat": "flat", "building": "flat", "address line 1": "line1", "street": "line1",
               "address line 2": "line2", "city": "line2"}
_FW = "|".join(sorted(map(re.escape, FIELD_WORDS), key=len, reverse=True))
CHANGE_TO = re.compile(rf"\b(?:change|update|correct|edit)\s+(?:my\s+|the\s+)?({_FW})\b(?:\s+(?:to|is|as|=)\s+(.+))?", re.I)
MY_X_IS = re.compile(rf"\bmy\s+({_FW})\s+is\s+(.+)", re.I)
WAKE = re.compile(r"^\W*(ok(ay)?\s+)?(start|start talking|start the agent|start agent|resume|shuru karo)\W*$", re.I)
LEAD = re.compile(rf"^(?:(?:my|the|it'?s|it is|this is|its)\s+)*(?:{_FW}|name)?\s*(?:is|=|:)?\s*", re.I)
CHANGE = {"first name": "first_name", "name": "first_name", "last name": "last_name", "father's name": "father_name",
          "fathers name": "father_name", "father name": "father_name", "email": "email",
          "date of birth": "dob", "dob": "dob", "birthday": "dob"}


class State(TypedDict, total=False):
    input: str
    screen: str
    step: Any
    data: dict
    retries: int
    history: list
    pending: str
    otp: dict
    reply: list
    events: list
    ended: bool
    outcome: str
    handled: bool
    fields: dict
    ack: str
    hushed: bool


def parse_date(v):
    v = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", v.strip(), flags=re.I)
    for f in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%d/%m/%Y", "%B %d %Y"):
        try:
            return datetime.strptime(v.strip().replace(",", ""), f).date()
        except ValueError:
            pass
    return None


class Journey:
    def __init__(self, cfg, mocks, brain=None):
        """brain: kvoice.brain.Brain (Gemini). Without it, or when it returns None, the rules decide."""
        self.cfg, self.m, self.brain, self.agent = cfg, mocks, brain, None
        p, a = cfg["persona"], cfg["persona"]["address"]
        self.fmt = {"name": p["first_name"], "last4": p["mobile"][-4:], "n": cfg["otp"]["length"],
                    "pan_spelled": " ".join(p["pan"]),
                    "address_spoken": f"{a['flat']}, {a['line1']}, {a['line2']}, near {a['landmark']}, pincode {' '.join(a['pincode'])}"}
        g = StateGraph(State)
        g.add_node("router", self.route)
        for name in SCREENS:
            g.add_node(name, self._node(name))
            g.add_edge(name, END)
        g.add_edge(START, "router")
        g.add_conditional_edges("router", lambda s: END if s["handled"] else s["screen"], [END, *SCREENS])
        self.graph = g.compile(checkpointer=MemorySaver())
        self.talk, self._thread = {}, "demo"  # last few (user, agent) lines per session, for Gemini's context

    # ---- public interface ----
    def turn(self, text, thread="demo"):
        self._thread = thread
        out = self.graph.invoke({"input": text}, {"configurable": {"thread_id": thread}})
        if out.get("hushed"):  # taps still move the form on, but the agent stays silent until "start"
            out["reply"] = []
        if not text.startswith(("tap:", "set:", "__")):
            self.talk.setdefault(thread, []).append({"user": mask(text), "agent": " ".join(out["reply"])[:300]})
            self.talk[thread] = self.talk[thread][-6:]
        return out

    def who(self, s):
        """The applicant's current mobile, PAN and address: the persona, as edited by the user."""
        p, d = self.cfg["persona"], s["data"]
        return d.get("mobile", p["mobile"]), d.get("pan", p["pan"]), d.get("address", p["address"])

    def name(self, s):
        return s["data"].get("personal", {}).get("first_name") or self.cfg["persona"]["first_name"]

    def secrets(self, s):
        """The applicant's identity values, swapped for placeholders before anything goes to Gemini."""
        d, (m, pan, a) = s["data"], self.who(s)
        vals = {**{k: v for k, v in d.get("personal", {}).items()}, "mobile": m, "pan": pan,
                **{k: v for k, v in a.items() if k != "residing_since"}}
        vals.update({k: str(self.cfg["persona"][k]) for k in FIELDS})
        return {str(v): f"[{k.upper()}]" for k, v in vals.items() if v and len(str(v)) >= 3}

    @staticmethod
    def clean(t):
        """'My first name is Stavan.' -> 'Stavan'"""
        return LEAD.sub("", t.strip()).strip(" .,!?") or t.strip(" .,!?")

    def addr_spoken(self, a):
        return f"{a['flat']}, {a['line1']}, {a['line2']}, near {a['landmark']}, pincode {' '.join(str(a['pincode']))}"

    def state(self, thread="demo"):
        return self.graph.get_state({"configurable": {"thread_id": thread}}).values

    # ---- helpers ----
    def line(self, key, **kw):
        return self.cfg["copy"][key].format(**{**self.fmt, **kw}).strip()

    def say(self, s, key, **kw):
        s["reply"].append(self.line(key, **kw))

    def ask(self, s, key, **kw):
        s["pending"] = self.line(key, **kw)
        s["reply"].append(s["pending"])

    def again(self, s):
        s["reply"].append(s["pending"])

    def ev(self, s, kind, **kw):
        s["events"].append({"type": kind, **kw})

    def end(self, s, outcome):
        s.update(ended=True, outcome=outcome)
        self.ev(s, "end", outcome=outcome)

    def handoff(self, s):
        self.say(s, "handoff")
        self.end(s, "handoff")

    def fail(self, s, key="not_understood", **kw):
        s["retries"] += 1
        if s["retries"] >= self.cfg["max_retries"]:
            return self.handoff(s)
        self.say(s, key, **kw)
        self.again(s)

    def other(self, s, t):
        """Fallback for input the screen didn't expect."""
        if t.startswith("tap:"):
            self.say(s, "not_now_tap")
            self.again(s)
        elif s["screen"] in ("home", "permissions", "consent") or s["step"] in ("submit", "authorise", "consent"):
            self.say(s, "tap_yourself")  # a spoken yes is never consent
            self.again(s)
        else:
            self.fail(s)

    def go(self, s, screen):
        if s.get("screen") and s["screen"] not in AUTO:
            s["history"].append(s["screen"])
        self.enter(s, screen)

    def enter(self, s, screen):
        s.update(screen=screen, step=None, retries=0)
        self.ev(s, "show_screen", screen=screen)
        getattr(self, "enter_" + screen)(s)

    def reset(self, s):
        s.update(screen=None, step=None, data={}, retries=0, history=[], pending="", otp={}, ended=False, outcome="",
                 hushed=False)
        self.enter(s, "splash")

    # ---- editing any field, by voice (Gemini "edit") or by typing in the form ("set:field=value") ----
    def edit(self, s, fields):
        d, p, done, bad = s["data"], self.cfg["persona"], [], []
        inc_fields = {f["id"]: f for f in self.cfg["income_fields"]}
        for k, v in fields.items():
            v = str(v).strip()
            if not v or "[" in v:  # empty, or a placeholder echoed back by Gemini
                continue
            if k == "mobile":
                v = re.sub(r"\D", "", v) or to_digits(v)
                v = v[-10:] if len(v) == 12 and v.startswith("91") else v
                if not MOBILE.fullmatch(v):
                    bad.append(LABEL[k])
                elif s["screen"] not in ("mobile", "otp"):
                    self.say(s, "mobile_locked")
                else:
                    d["mobile"] = v
                    done.append(LABEL[k])
                    if s["screen"] == "otp":  # new number: confirm it again, then a new code
                        self.say_edits(s, done, bad, reask=False)
                        return self.enter(s, "mobile")
                    s["step"] = None
                    self.ev(s, "fill", field="mobile", value=v)
            elif k in FIELDS:
                if k == "email":
                    v = re.sub(r"\s+dot\s+", ".", re.sub(r"\s+at\s+", "@", v, flags=re.I), flags=re.I).replace(" ", "").lower()
                    ok = re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", v)
                elif k == "dob":
                    dt = parse_date(v)
                    ok, v = dt and dt < date.today(), dt.isoformat() if dt else v
                else:
                    ok = re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,40}", v)
                if not ok:
                    bad.append(LABEL[k])
                    continue
                d.setdefault("personal", {x: str(p[x]) for x in FIELDS})[k] = v
                self.ev(s, "fill", field=k, value=v)
                done.append(LABEL[k])
            elif k in inc_fields:
                f = inc_fields[k]
                x = match_option(v, f["options"]) if f.get("options") else (parse_amount(v) or (int(to_digits(v)) if to_digits(v) else None))
                if x is None or (f.get("number") and x < f.get("min", 0)):
                    bad.append(f["label"].lower())
                    continue
                d.setdefault("income", {})[k] = x
                self.ev(s, "fill", field=k, value=x)
                done.append(f["label"].lower())
            elif k == "pan":
                v = v.upper().replace(" ", "")
                if not PAN_FORMAT.fullmatch(v):
                    bad.append("PAN")
                    continue
                d["pan"] = v
                self.ev(s, "fill", field="pan", value=v)
                done.append("PAN")
            elif k in ADDRESS:
                if k == "pincode" and not self.m.pincode(v):
                    bad.append("pincode")
                    continue
                d["address"] = {**self.who(s)[2], k: v}
                self.ev(s, "fill", field="address", value=d["address"])
                done.append(LABEL[k])
        self.say_edits(s, done, bad)

    def say_edits(self, s, done, bad, reask=True):
        if done:
            self.say(s, "updated", what=" and ".join(done))
        if bad:
            self.say(s, "edit_bad", what=" and ".join(bad))
        if not reask:
            return
        sc, st = s["screen"], s["step"]
        if done and sc == "mobile":
            self.enter_mobile(s)
        elif done and sc == "personal":
            self.ask_personal(s)
        elif done and sc == "pan" and st in (None, "authorise"):
            s["step"] = None
            self.enter_pan(s)
        elif done and sc == "address":
            self.enter_address(s)
        elif done and sc == "income":
            fields = self.cfg["income_fields"]
            inc = s["data"].get("income", {})
            nxt = next((i for i, f in enumerate(fields) if f["id"] not in inc), None)
            if nxt is None:
                s["step"] = "confirm"
                self.ask(s, "income_readback", summary="; ".join(f"{x['label']} {inc[x['id']]}" for x in fields))
            else:
                s["step"] = nxt
                self.ask_income(s)
        else:
            self.again(s)

    # ---- graph nodes ----
    def route(self, st):
        s = copy.deepcopy(st)
        s.update(reply=[], events=[], handled=True, ack="", fields={})  # Gemini output lives for one turn only
        t = (s.get("input") or "").strip()
        if not s.get("screen") or t == "__start__":
            self.reset(s)
            return s
        if s.get("hushed") and not t.startswith(("tap:", "set:")):  # after "stop", only "start" wakes the agent
            if WAKE.match(t):
                s["hushed"] = False
                self.again(s)
            return s
        if t.startswith("tap:"):
            s["handled"] = s.get("ended", False)
            if s["handled"]:
                self.say(s, "session_ended")
            return s
        if t.startswith("set:"):  # a field typed in the form
            f, _, v = t[4:].partition("=")
            self.edit(s, {f.strip(): v})
            return s
        if s["screen"] == "mobile" and not s.get("ended"):  # a spoken number never goes to Gemini
            norm = lambda n: n[2:] if len(n) == 12 and n.startswith("91") else n[1:] if len(n) == 11 and n.startswith("0") else n
            cands = [norm(re.sub(r"\D", "", t)), norm(to_digits(t))]
            num = next((n for n in cands if MOBILE.fullmatch(n)), None)
            if num and num != self.who(s)[0]:
                self.edit(s, {"mobile": num})
                return s
            if num:
                t = s["input"] = "yes"
            elif 6 <= max(map(len, cands)) <= 13:
                self.say(s, "mobile_count", n=max(map(len, cands)))
                return s
        asking = s["data"].pop("asking", None)
        m = CHANGE_TO.search(t) or MY_X_IS.search(t)
        if asking and not m and classify(t, self.cfg)[0] == "answer":  # the value for "change my X"
            self.edit(s, {asking: self.clean(t)})
            return s
        if m and not s.get("ended"):  # identity edits are handled here, never by Gemini
            f = FIELD_WORDS[m.group(1).lower()]
            if m.group(2):
                self.edit(s, {f: self.clean(m.group(2))})
            else:
                s["data"]["asking"] = f
                self.ask(s, "ask_field", label=LABEL[f])
            return s
        intent, arg = classify(t, self.cfg)
        otp_step = s.get("step") in ("otp", "otp_confirm")
        if otp_step and intent == "other_language":  # "chaar saat ek do" is an OTP answer
            intent = "answer"
        s["fields"], s["ack"] = {}, ""
        if intent == "hush":  # "stop" / "ruko": the voice already stopped; stay quiet until the user says "start"
            s["hushed"] = True
            return s
        if self.brain and not otp_step and not s.get("ended") and \
                intent not in ("silence", "unclear", "sensitive", "stop", "repeat", "slower", "wait", "human"):
            g = self.brain.understand(t, self.context(s), self.secrets(s))
            if g:
                intent, arg = g["intent"], (g.get("reply") or "").strip()
                if intent == "stop":  # only the explicit rule phrases end a session; an echoed "Bye." must not
                    intent = "unclear"
                said = (g.get("say") or "").strip()
                if said and intent in ("unclear", "off_topic", "frustration", "spoken_consent", "skip_ahead"):
                    s["reply"].append(said)  # Gemini's own words: acknowledges and re-asks
                    return s
                if intent == "edit":
                    if g["fields"]:
                        self.edit(s, g["fields"])
                        return s
                    intent = "answer"
                s["ack"] = said if intent == "answer" else ""
                if intent == "answer":
                    s["input"], s["fields"] = (g.get("answer") or t).strip(), g["fields"]
                elif intent == "question":
                    intent = "faq" if arg else "question"
        if s.get("ended"):
            self.reset(s) if intent == "restart" else self.say(s, "session_ended")
        elif intent == "answer":
            s["handled"] = False
        elif intent == "restart":
            self.reset(s)
        elif intent == "human":
            self.handoff(s)
        elif intent == "back":
            if s["history"]:
                self.say(s, "going_back")
                self.enter(s, s["history"].pop())
            else:
                self.say(s, "cant_go_back")
                self.again(s)
        elif intent == "stop":
            self.say(s, "goodbye")
            self.end(s, "stopped")
        elif intent == "wait":
            self.say(s, "wait")
        elif intent in ("silence", "frustration", "unclear"):
            self.say(s, intent)  # noise or silence never counts toward a handoff; only wrong answers do
            self.again(s)
        elif intent == "slower":
            self.ev(s, "tts_rate", rate="slower")
            self.again(s)
        elif intent == "repeat":
            self.again(s)
        elif intent == "faq":
            s["reply"] += [arg, s["pending"]]
        elif intent == "question":
            s["reply"] += [self.agent(t, s) if self.agent else self.line("question_fallback"), s["pending"]]
        else:  # sensitive, other_language, skip_ahead, spoken_consent, off_topic
            self.say(s, intent)
            self.again(s)
        return s

    def context(self, s):
        """What Gemini needs to read this turn: the screen, the question and what counts as an answer."""
        sc, st = s["screen"], s["step"]
        c = {"screen": sc, "assistant_asked": s.get("pending", ""), "recent": self.talk.get(self._thread, [])[-4:],
             "editable_fields": {**LABEL, **{f["id"]: f["label"] for f in self.cfg["income_fields"]}}}
        if sc == "income" and isinstance(st, int):
            c["expected"] = self.cfg["income_fields"][st]["label"]
            c["fields"] = {f["id"]: f.get("options", "number") for f in self.cfg["income_fields"][st:]}
        elif sc == "personal":
            c["fields"] = {k: v for k, v in FIELDS.items()}
            c["expected"] = "yes if the details are right, or the detail to change"
        elif sc == "aa" and st == "bank":
            c["options"] = self.cfg["banks"]
        elif sc == "offers":
            c["options"] = [x["lender"] for x in s["data"].get("offers", []) if x["matched"]] + ["select all lenders", "done"]
            c["expected"] = "lenders to select, and optionally an amount (60000-200000) and tenure (6, 12 or 18 months)"
        elif sc == "verify_income":
            c["options"] = ["verify income", "skip verification"]
        if sc in ("home", "permissions", "consent") or st in ("submit", "authorise", "consent", "dialogs"):
            c["note"] = "this step waits for the user's own tap on the screen"
        return c

    def _node(self, name):
        fn = getattr(self, "on_" + name, lambda s, t: self.again(s))

        def node(st):
            s = copy.deepcopy(st)
            before = (s["screen"], s.get("retries", 0))
            fn(s, s["input"].strip())
            moved_on = s["screen"] != before[0] or s.get("retries", 0) <= before[1]
            if s.get("ack") and moved_on and s["reply"] and not s.get("ended"):
                s["reply"].insert(0, s["ack"])  # Gemini's natural acknowledgement before the next scripted step
            return s
        return node

    # ---- OTP, shared by login and bank link ----
    def issue(self, s, kind, resends=0):
        s["otp"] = {"code": self.m.otp_issue(), "t": time.time(), "attempts": 0, "resends": resends, "heard": ""}
        self.ev(s, "popup", popup=f"otp_{kind}", code=s["otp"]["code"], length=len(s["otp"]["code"]))

    def otp_turn(self, s, t, kind, ok, give_up):
        o, c = s["otp"], self.cfg["otp"]
        if t == "tap:resend" or re.search(r"\b(resend|send (it )?again|new code)\b", t.lower()):
            if o["resends"] >= c["max_resends"]:
                self.say(s, "no_more_resends")
                return give_up()
            self.issue(s, kind, o["resends"] + 1)
            s["step"] = "otp"
            return self.ask(s, "otp_resent")
        if time.time() - o["t"] > c["expiry_s"]:
            if o["resends"] >= c["max_resends"]:
                self.say(s, "otp_expired_final")
                return give_up()
            return self.ask(s, "otp_expired")
        digits = to_digits(t)
        if len(digits) == c["length"]:  # also covers "no, I said 1 2 3 4"
            o["heard"], s["step"] = digits, "otp_confirm"
            self.ev(s, "fill", field="otp_heard", value=digits)
            return self.ask(s, "otp_readback", digits=" ".join(digits))
        if s["step"] == "otp_confirm" and is_no(t):
            s["step"] = "otp"
            return self.ask(s, "otp_again")
        if s["step"] == "otp_confirm" and is_yes(t):
            if o["heard"] == o["code"]:
                return ok()
            o["attempts"] += 1
            if o["attempts"] >= c["max_attempts"]:
                self.say(s, "otp_too_many")
                return give_up()
            s["step"] = "otp"
            return self.ask(s, "otp_wrong", left=c["max_attempts"] - o["attempts"])
        if s["step"] == "otp_confirm" or not digits:  # "thanks", filler or noise: ask again, no try used up
            return self.again(s)
        self.fail(s, "otp_bad_length")

    # ---- screens, in board order ----
    def enter_splash(self, s):
        self.say(s, "welcome")
        self.go(s, "mobile")

    def enter_mobile(self, s):
        m = self.who(s)[0]
        self.ev(s, "fill", field="mobile", value=m)
        self.ask(s, "mobile_confirm", last4=m[-4:])

    def on_mobile(self, s, t):
        if t == "tap:submit":  # manual mode: the user may tap Submit without talking first
            if self.m.mobile_ok(self.who(s)[0]):
                return self.go(s, "otp")
            s["data"]["mobile_fails"] = s["data"].get("mobile_fails", 0) + 1
            if s["data"]["mobile_fails"] >= 2:
                return self.handoff(s)
            self.say(s, "mobile_not_allowed")
            return self.again(s)
        if s["step"] is None and is_no(t):
            return self.ask(s, "mobile_ask")
        if s["step"] is None and is_yes(t):
            s["step"] = "submit"
            self.ev(s, "enable", target="submit")
            return self.ask(s, "tap_submit")
        self.other(s, t)

    def enter_otp(self, s):
        s["step"] = "otp"
        self.issue(s, "login")
        self.ask(s, "otp_prompt")

    def on_otp(self, s, t):
        self.otp_turn(s, t, "login", lambda: self.go(s, "personal"), lambda: self.handoff(s))

    def enter_personal(self, s):
        p = self.cfg["persona"]
        s["data"].setdefault("personal", {k: str(p[k]) for k in FIELDS})
        for k, v in s["data"]["personal"].items():
            self.ev(s, "fill", field=k, value=v)
        self.ask_personal(s)

    def ask_personal(self, s):
        d = s["data"]["personal"]
        dob = parse_date(d["dob"])
        self.ask(s, "personal_confirm", **d, dob_spoken=dob.strftime("%d %B %Y") if dob else d["dob"])

    def bad_field(self, d):
        for k in FIELDS:
            if not d[k].strip():
                return k
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", d["email"], re.I):
            return "email"
        dob = parse_date(d["dob"])
        return "dob" if not dob or dob >= date.today() else None

    def on_personal(self, s, t):
        d, step = s["data"]["personal"], s["step"] or ""
        # only real changes: Gemini may echo the values it saw in the question, which must not loop the confirm
        got = {k: str(v).strip() for k, v in s.get("fields", {}).items()
               if k in FIELDS and str(v).strip() and str(v).strip().lower() != str(d[k]).strip().lower()}
        if got:
            for k, v in got.items():
                d[k] = v
                self.ev(s, "fill", field=k, value=v)
            s["step"] = None
            return self.ask_personal(s)
        if step.startswith("fix:"):
            f, v = step[4:], t.strip().rstrip(".")
            if f == "email":  # "varun at example dot com"
                v = re.sub(r"\s+dot\s+", ".", re.sub(r"\s+at\s+", "@", v, flags=re.I), flags=re.I).replace(" ", "").lower()
            d[f], s["step"] = v, None
            self.ev(s, "fill", field=f, value=v)
            return self.ask_personal(s)
        m = re.search(r"\bchange (my )?(" + "|".join(CHANGE) + r")\b", t.lower())
        if m:
            f = CHANGE[m.group(2)]
            s["step"] = "fix:" + f
            return self.ask(s, "ask_field", label=FIELDS[f])
        if is_no(t):
            return self.ask(s, "what_to_change")
        if is_yes(t):
            bad = self.bad_field(d)
            if not bad:
                return self.go(s, "home")
            s["step"] = "fix:" + bad
            self.say(s, "field_invalid", label=FIELDS[bad])
            return self.ask(s, "ask_field", label=FIELDS[bad])
        self.other(s, t)

    def enter_home(self, s):
        self.ask(s, "home_apply", name=self.name(s))

    def on_home(self, s, t):
        self.go(s, "permissions") if t == "tap:apply_now" else self.other(s, t)

    def enter_permissions(self, s):
        s["data"].update(perms=[], denials=0)
        self.ev(s, "enable", target="read_accept")
        self.say(s, "perm_explain")
        self.ask(s, "perm_accept")

    def on_permissions(self, s, t):
        d = s["data"]
        if t == "tap:read_accept":
            s["step"] = "dialogs"
            self.ev(s, "popup", popup="os_permissions")
            return self.ask(s, "perm_allow")
        m = re.fullmatch(r"tap:(allow|deny)_(sms|location|phone)", t)
        if not (m and s["step"] == "dialogs"):
            return self.other(s, t)
        act, p = m.groups()
        if act == "allow":
            if p not in d["perms"]:
                d["perms"].append(p)
            left = [x for x in PERMS if x not in d["perms"]]
            return self.ask(s, "perm_next", left=" and ".join(left)) if left else self.go(s, "hold")
        d["denials"] += 1
        if d["denials"] >= 2:  # assumption: the board labels all three as required
            self.say(s, "perm_end", name=self.name(s))
            return self.end(s, "permission_denied")
        self.say(s, "perm_why_" + p)
        self.ask(s, "perm_allow")

    def enter_hold(self, s):
        self.say(s, "hold")
        self.go(s, "income")

    def enter_income(self, s):
        s["data"]["income"], s["step"] = {}, 0
        self.ask_income(s)

    def ask_income(self, s):
        f = self.cfg["income_fields"][s["step"]]
        if f.get("options"):
            self.ask(s, "income_q_opts", question=f["question"], options=", ".join(f["options"]))
        else:
            self.ask(s, "income_q", question=f["question"])

    def on_income(self, s, t):
        fields, inc = self.cfg["income_fields"], s["data"]["income"]
        if s["step"] == "confirm":
            if is_yes(t):
                return self.go(s, "consent")
            if is_no(t) and self.brain:  # Gemini can change just the one detail
                return self.ask(s, "income_which")
            if is_no(t):
                s["step"] = 0
                self.say(s, "income_redo")
                return self.ask_income(s)
            return self.other(s, t)
        got, start = s.get("fields", {}), s["step"]
        for f in fields[start:] if got else []:
            v = got.get(f["id"])
            v = (match_option(str(v), f["options"]) if f.get("options") else
                 v if isinstance(v, int) else parse_amount(str(v))) if v is not None else None
            if v is None or (f.get("number") and v < f.get("min", 0)):
                break
            inc[f["id"]] = v
            self.ev(s, "fill", field=f["id"], value=v)
            s["step"] += 1
        if s["step"] != start:
            s["retries"] = 0
            if s["step"] < len(fields):
                return self.ask_income(s)
            s["step"] = "confirm"
            return self.ask(s, "income_readback", summary="; ".join(f"{x['label']} {inc[x['id']]}" for x in fields))
        f = fields[s["step"]]
        if f.get("number"):
            v = parse_amount(t)
            if v is None and to_digits(t):
                v = int(to_digits(t))
            ok = v is not None and v >= f.get("min", 0)
        else:
            v = match_option(t, f["options"])
            ok = v is not None
        if not ok:
            return self.fail(s, "income_retry")
        inc[f["id"]] = v
        self.ev(s, "fill", field=f["id"], value=v)
        s["step"] += 1
        s["retries"] = 0
        if s["step"] < len(fields):
            return self.ask_income(s)
        s["step"] = "confirm"
        self.ask(s, "income_readback", summary="; ".join(f"{x['label']} {inc[x['id']]}" for x in fields))

    def enter_consent(self, s):
        s["data"]["consents"] = []
        self.say(s, "consent_explain")
        self.ask(s, "consent_tap")

    def on_consent(self, s, t):
        c = s["data"]["consents"]
        m = re.fullmatch(r"tap:consent_([1-4])", t)
        if m:
            k = int(m.group(1))
            c.remove(k) if k in c else c.append(k)
            return self.ev(s, "fill", field=f"consent_{k}", value=k in c)
        if t == "tap:continue":
            missing = [str(i) for i in range(1, 5) if i not in c]
            if not missing:
                return self.go(s, "pan")
            self.say(s, "consent_missing", items=", ".join(missing))
            return self.again(s)
        self.other(s, t)

    def enter_pan(self, s):
        pan = self.who(s)[1]
        self.ev(s, "fill", field="pan", value=pan)
        self.ask(s, "pan_confirm", pan_spelled=" ".join(pan))

    def on_pan(self, s, t):
        if t == "tap:authorise":  # manual mode: tapping is the confirmation
            r = self.m.pan_check(self.who(s)[1])
            if r == "valid":
                return self.go(s, "address")
            s["data"]["pan_fails"] = s["data"].get("pan_fails", 0) + 1
            if s["data"]["pan_fails"] >= 2:  # one retry, then handoff
                return self.handoff(s)
            self.say(s, "pan_" + r)
            return self.again(s)
        if s["step"] is None and is_no(t):
            return self.ask(s, "pan_ask")
        if s["step"] is None and is_yes(t):
            s["step"] = "authorise"
            self.ev(s, "enable", target="authorise")
            return self.ask(s, "pan_tap")
        self.other(s, t)

    def enter_address(self, s):
        a = self.who(s)[2]
        self.ev(s, "fill", field="address", value=a)
        self.ask(s, "address_confirm", address_spoken=self.addr_spoken(a))

    def on_address(self, s, t):
        if is_yes(t):
            city = self.m.pincode(self.who(s)[2]["pincode"])
            if not city:
                return self.fail(s, "pincode_bad")
            self.say(s, "address_ok", city=city)
            return self.go(s, "verify_income")
        if is_no(t):
            return self.ask(s, "address_which")
        self.other(s, t)

    def enter_verify_income(self, s):
        self.ask(s, "verify_choice")

    def on_verify_income(self, s, t):
        tl = t.lower()
        if re.search(r"\b(skip|later|without)\b", tl):
            s["data"]["verified"] = False
            return self.go(s, "eligibility")
        if re.search(r"\b(verify|verification|salary|bank|link)\b", tl):
            return self.go(s, "aa")
        self.fail(s, "verify_retry")

    def enter_aa(self, s):
        s["step"] = "bank"
        self.ask(s, "aa_bank", banks=", ".join(self.cfg["banks"]))

    def on_aa(self, s, t):
        if s["step"] == "bank":
            b = match_option(t, self.cfg["banks"])
            if not b:
                return self.fail(s, "bank_unknown")
            s["data"]["bank"], s["step"] = b, "otp"
            self.ev(s, "fill", field="bank", value=b)
            self.issue(s, "aa")
            return self.ask(s, "aa_otp_prompt", bank=b)
        if s["step"] in ("otp", "otp_confirm"):
            def give_up():
                self.say(s, "aa_otp_failed")
                self.go(s, "verify_income")
            return self.otp_turn(s, t, "aa", lambda: self.aa_consent(s), give_up)
        if t == "tap:approve":
            s["data"]["verified"] = True
            return self.go(s, "eligibility")
        if t == "tap:decline":
            self.say(s, "aa_declined")
            return self.go(s, "verify_income")
        self.other(s, t)

    def aa_consent(self, s):
        s["step"] = "consent"
        self.ev(s, "popup", popup="aa_consent")
        self.ask(s, "aa_consent", bank=s["data"]["bank"])

    def enter_eligibility(self, s):
        d = s["data"]
        self.say(s, "eligibility_wait")
        d["offers"] = self.m.eligibility(d["income"]["monthly_income"], d["income"]["employment"], d.get("verified", False))
        if not any(o["matched"] for o in d["offers"]):
            self.say(s, "no_offers")
            return self.handoff(s)
        self.go(s, "offers")

    def enter_offers(self, s):
        d, o = s["data"], self.cfg["offers"]
        d["sel"] = {"lenders": [], "amount": o["default_amount"], "tenure": o["default_tenure"]}
        matched = [x for x in d["offers"] if x["matched"]]
        self.ev(s, "fill", field="offers", value=d["offers"])
        self.say(s, "offers_intro", count=len(matched), amount=spoken_inr(o["default_amount"]), tenure=o["default_tenure"],
                 list="; ".join(f"{x['lender']}, up to {spoken_inr(x['amount'])} at {x['rate']} percent" for x in matched))
        if len(matched) < len(d["offers"]):
            self.say(s, "offers_unmatched", count=len(d["offers"]) - len(matched))
        self.ask(s, "offers_pick")

    def on_offers(self, s, t):
        d, o, tl = s["data"], self.cfg["offers"], t.lower()
        sel = d["sel"]
        aliases = {l["name"]: l.get("aliases", [l["name"].split()[0].lower()]) for l in self.cfg["lenders"]}
        words = " " + " ".join(re.findall(r"[a-z]+", tl)) + " "
        picked = [x["lender"] for x in d["offers"] if x["matched"] and any(f" {a} " in words for a in aliases[x["lender"]])]
        if re.search(r"\ball\b", tl):  # "select all lenders"
            picked = [x["lender"] for x in d["offers"] if x["matched"]]
        tenure = parse_tenure(tl)
        amount = parse_amount(re.sub(r"\d+\s*months?", "", tl))
        changed = bool(picked) or tenure is not None or amount is not None
        sel["lenders"] = sorted(set(sel["lenders"]) | set(picked))
        sel["tenure"] = tenure or sel["tenure"]
        sel["amount"] = amount or sel["amount"]
        summary = f"{', '.join(sel['lenders']) or 'no lenders'}, {spoken_inr(sel['amount'])} for {sel['tenure']} months"
        if changed:
            self.ev(s, "fill", field="selection", value=dict(sel))
        done = t == "tap:select_lenders" or re.search(r"\b(done|that's all|that is all|select lenders|proceed|finish)\b", tl) \
            or (not changed and is_yes(t))
        if not done:
            return self.ask(s, "offers_more", summary=summary) if changed else self.other(s, t)
        err = ("pick_lender" if not sel["lenders"] else
               "amount_range" if not o["min_amount"] <= sel["amount"] <= o["max_amount"] else
               "tenure_range" if sel["tenure"] not in o["tenures"] else None)
        if err:
            self.say(s, err)
            return self.again(s)
        self.say(s, "complete", summary=summary)
        self.end(s, "complete")

    # splash, hold and eligibility auto-advance, so they have no on_ handler
