from conftest import play
from kvoice.core.config import load
from kvoice.core.pii import is_sensitive, mask
from kvoice.nlu import classify
from kvoice.speech.digits import parse_amount, to_digits

CFG = load("happy")
TO_CONSENT = ["__start__", "yes", "tap:submit", "{otp}", "yes", "yes", "tap:apply_now", "tap:read_accept",
              "tap:allow_sms", "tap:allow_location", "tap:allow_phone",
              "salaried", "analyst", "50000", "bank transfer", "2", "medical", "yes"]


def test_digits():
    assert to_digits("double five one oh") == "5510"
    assert to_digits("1 2 3 4") == "1234"
    assert to_digits("nine eight seven six") == "9876"


def test_amounts():
    assert parse_amount("1.5 lakh") == 150000
    assert parse_amount("2,00,000") == 200000
    assert parse_amount("60k") == 60000


def test_pii():
    assert is_sensitive("my aadhaar is 1234 5678 9012")
    assert is_sensitive("pan is XYZAB9999Q", allowed=("ABCPS1234D",))
    assert not is_sensitive("9876543210", allowed=("9876543210",))
    assert "[masked]" in mask("account 123456789012")


def test_router_priority():
    assert classify("", CFG)[0] == "silence"
    assert classify("repeat that", CFG)[0] == "repeat"
    assert classify("what is CKYC?", CFG)[0] == "faq"
    assert classify("just accept it", CFG)[0] == "spoken_consent"
    assert classify("will I get approved?", CFG)[0] == "off_topic"
    assert classify("haan theek hai", CFG)[0] == "answer"  # Hinglish yes is understood
    assert classify("हाँ", CFG)[0] == "other_language"
    assert classify("salaried", CFG)[0] == "answer"


def test_interruptions_keep_screen_and_reask():
    j, out = play("happy", TO_CONSENT)
    assert out["screen"] == "consent"
    for t in ["what is CKYC?", "just accept it", "show me the offers", "will I get approved?", "repeat", "my aadhaar is 1234 5678 9012"]:
        out = j.turn(t)
        assert out["screen"] == "consent" and out["reply"][-1] == out["pending"], t


def test_back_and_restart():
    j, out = play("happy", TO_CONSENT)
    assert j.turn("go back")["screen"] == "income"
    assert j.turn("start over")["screen"] == "mobile"


def test_otp_correction_on_readback():
    j, out = play("happy", ["__start__", "yes", "tap:submit"])
    code = j.state()["otp"]["code"]
    j.turn("0 0 0 0" if code != "0000" else "1 1 1 1")
    assert j.turn("no, I said " + " ".join(code))["step"] == "otp_confirm"
    assert j.turn("yes")["screen"] == "personal"


def test_spoken_yes_is_not_consent():
    j, out = play("happy", TO_CONSENT)
    assert j.turn("yes")["screen"] == "consent"


def test_voice_loop_routes_taps_and_text_without_audio():
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    from kvoice.voice import VoiceLoop

    class FakeUI:
        def __init__(self):
            self.posts = []

        def post(self, kind, payload=None):
            self.posts.append((kind, payload))

    ui = FakeUI()
    loop = VoiceLoop(CFG, Journey(CFG, Mocks(CFG)), ui)
    loop.handle("__start__")
    loop.handle("yes")
    out = loop.handle("tap:submit")
    assert out["screen"] == "otp"
    assert any(k == "events" and any(e["type"] == "popup" for e in p) for k, p in ui.posts)
    assert ui.posts[-1][0] == "agent"
    assert classify("__unclear__", CFG)[0] == "unclear"

    class FakePlayer:
        playing, plays, stops = False, 0, 0
        def play(self, chunks): self.plays += 1
        def stop(self): self.stops += 1
    loop.player = FakePlayer()
    loop.set_muted(True)
    assert ui.posts[-1] == ("status", "stopped") and loop.player.stops == 1
    loop.handle("tap:resend")
    assert loop.player.plays == 0  # stopped agent stays silent, the turn still runs
    loop.set_muted(False)
    loop.handle("tap:resend")
    assert loop.player.plays == 1


def test_server_websocket_drives_journey_and_saves_to_db():
    from fastapi.testclient import TestClient
    from kvoice.server import create_app
    with TestClient(create_app("happy", no_llm=True)) as c:
        with c.websocket_connect("/ws") as ws:
            seen = []
            while not any(m["kind"] == "agent" for m in seen):
                seen.append(ws.receive_json())
            sid = next(m["payload"] for m in seen if m["kind"] == "session")
            ws.send_json({"type": "text", "text": "yes"})
            ws.send_json({"type": "tap", "target": "submit"})
            while True:
                m = ws.receive_json()
                if m["kind"] == "events" and any(e.get("screen") == "otp" for e in m["payload"]):
                    break
        h = c.get("/api/health").json()
        assert h["session"] == sid
        if h["db"]:
            s = c.get(f"/api/sessions/{sid}").json()
            assert s["screen"] == "otp" and len(s["turns"]) >= 3


class FakeBrain:
    """Stands in for Gemini: returns canned outputs keyed by what the user said."""
    def __init__(self, table):
        self.table, self.seen = table, []

    def understand(self, text, ctx, secrets=None):
        from kvoice.brain import payload
        self.seen.append((text, payload(text, ctx, secrets)))  # [1] is exactly what Gemini would receive
        return self.table.get(text)


def test_gemini_fills_several_income_fields_and_answers_questions():
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    brain = FakeBrain({
        "main analyst hoon, salaried, pachas hazaar milta hai": {"intent": "answer", "answer": "Salaried",
            "fields": {"employment": "Salaried", "profession": "Analyst", "monthly_income": 50000}, "say": "Got it, thanks!"},
        "what is a good credit score?": {"intent": "question", "reply": "Above 750 is usually seen as good.", "fields": {}},
        "who won the cricket match": {"intent": "off_topic", "fields": {}},
        "bla bla tv noise": {"intent": "unclear", "fields": {}},
        "accept it for me": {"intent": "spoken_consent", "fields": {}, "say": "I can't tick that for you, so please tap it. How is your salary paid?"},
    })
    j = Journey(CFG, Mocks(CFG), brain)
    for raw in TO_CONSENT[:11]:
        code = (j.state().get("otp") or {}).get("code", "")
        out = j.turn(raw.replace("{otp}", " ".join(code)))
    assert out["screen"] == "income" and out["step"] == 0
    otp_texts = [t for t, _ in brain.seen if any(ch.isdigit() for ch in t)]
    assert not otp_texts, "OTP digits must never reach Gemini"
    out = j.turn("main analyst hoon, salaried, pachas hazaar milta hai")
    assert out["data"]["income"] == {"employment": "Salaried", "profession": "Analyst", "monthly_income": 50000}
    assert out["step"] == 3 and {"type": "fill", "field": "monthly_income", "value": 50000} in out["events"]
    assert out["reply"][0] == "Got it, thanks!" and len(out["reply"]) == 2  # dynamic ack, then the next question
    out = j.turn("what is a good credit score?")
    assert out["reply"][0].startswith("Above 750") and out["step"] == 3
    out = j.turn("who won the cricket match")
    assert "only help with loans" in out["reply"][0]
    out = j.turn("bla bla tv noise")
    assert out["retries"] == 0 and out["step"] == 3  # noise never counts toward a handoff
    out = j.turn("accept it for me")
    assert out["reply"] == ["I can't tick that for you, so please tap it. How is your salary paid?"]
    out = j.turn("not in table, falls back to rules")  # brain returns None -> rules
    assert out["screen"] == "income"


def test_personal_yes_with_echoed_fields_moves_on():
    """Live bug: Gemini echoed the read-out details as fields, so every 'yes' re-asked the same question."""
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    p = CFG["persona"]
    brain = FakeBrain({"yes correct move forward": {"intent": "answer", "answer": "yes", "say": "Great!",
                       "fields": {"first_name": p["first_name"], "email": p["email"]}}})
    j = Journey(CFG, Mocks(CFG), brain)
    for raw in TO_CONSENT[:5]:
        code = (j.state().get("otp") or {}).get("code", "")
        out = j.turn(raw.replace("{otp}", " ".join(code)))
    assert out["screen"] == "personal"
    assert j.turn("yes correct move forward")["screen"] == "home"


def test_otp_filler_does_not_use_a_try():
    """Live bug: 'Thanks.' after the read-back counted as a wrong answer."""
    j, out = play("happy", ["__start__", "yes", "tap:submit", "{otp}"])
    assert out["step"] == "otp_confirm"
    out = j.turn("Thanks.")
    assert out["retries"] == 0 and out["step"] == "otp_confirm"
    assert j.turn("yes")["screen"] == "personal"


def _to(j, steps):
    out = None
    for raw in steps:
        code = (j.state().get("otp") or {}).get("code", "")
        out = j.turn(raw.replace("{otp}", " ".join(code)))
    return out


def test_mobile_change_by_voice_and_typing():
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    j = Journey(CFG, Mocks(CFG))
    _to(j, ["__start__"])
    out = j.turn("no that's wrong, my number is 98123 45678")  # spoken, one turn
    assert {"type": "fill", "field": "mobile", "value": "9812345678"} in out["events"]
    assert "5678" in " ".join(out["reply"]) and out["step"] is None
    out = j.turn("set:mobile=7012345678")  # typed in the field
    assert out["data"]["mobile"] == "7012345678"
    assert j.turn("tap:submit")["screen"] == "otp"
    out = j.turn("set:mobile=12345")  # invalid typed value is refused, old one kept
    assert out["data"]["mobile"] == "7012345678" and "doesn't look right" in " ".join(out["reply"])


def test_typed_edits_income_personal_pan_address():
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    j = Journey(CFG, Mocks(CFG), FakeBrain({}))
    out = _to(j, TO_CONSENT[:5])
    assert out["screen"] == "personal"
    out = j.turn("set:email=new.mail@test.com")
    assert out["data"]["personal"]["email"] == "new.mail@test.com" and "new.mail@test.com" in out["reply"][-1]
    out = _to(j, ["yes", "tap:apply_now", "tap:read_accept", "tap:allow_sms", "tap:allow_location", "tap:allow_phone"])
    assert out["screen"] == "income"
    out = j.turn("set:employment=Salaried")
    assert out["step"] == 1  # moves to the next missing field
    out = _to(j, ["analyst", "50000", "bank transfer", "2", "medical"])
    assert out["step"] == "confirm"
    out = j.turn("set:monthly_income=60000")  # change one value at the read-back
    assert out["data"]["income"]["monthly_income"] == 60000 and "60000" in out["reply"][-1]
    out = _to(j, ["yes", "tap:consent_1", "tap:consent_2", "tap:consent_3", "tap:consent_4", "tap:continue"])
    assert out["screen"] == "pan"
    assert "doesn't look right" in " ".join(j.turn("set:pan=ABC12")["reply"])
    out = j.turn("set:pan=QWERT1234Y")
    assert out["data"]["pan"] == "QWERT1234Y" and "Q W E R T" in out["reply"][-1]
    out = _to(j, ["tap:authorise"])
    assert out["screen"] == "address"
    out = j.turn("set:pincode=400702")
    assert out["data"]["address"]["pincode"] == "400702" and "4 0 0 7 0 2" in out["reply"][-1]


def test_gemini_edit_intent_from_a_later_screen():
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    brain = FakeBrain({"actually change my profession to teacher": {"intent": "edit", "fields": {"profession": "teacher"}}})
    j = Journey(CFG, Mocks(CFG), brain)
    out = _to(j, TO_CONSENT)
    assert out["screen"] == "consent"
    out = j.turn("actually change my profession to teacher")
    assert out["data"]["income"]["profession"] == "Teacher" and out["screen"] == "consent"
    assert out["reply"][0].startswith("Done, I've updated your profession")


def test_move_forward_counts_as_yes():
    assert classify("move forward", CFG)[0] == "answer"
    from kvoice.nlu import is_yes
    assert is_yes("ok move forward") and is_yes("aage chalo")


def test_asking_for_a_human_hands_off():
    j, out = play("happy", ["__start__"])
    out = j.turn("You're useless, connect me to a human")
    assert out["ended"] and out["outcome"] == "handoff"


def test_stop_only_hushes_and_end_session_ends():
    j, out = play("happy", ["__start__"])
    out = j.turn("stop")
    assert not out["ended"] and out["reply"] == []
    assert j.turn("")["reply"] == [] and j.turn("Stopping.")["reply"] == []  # stays quiet: no nagging
    assert j.turn("yes")["reply"] == [] and j.turn("tap:submit")["reply"] == []  # only "start" wakes it
    assert j.turn("start")["reply"]  # re-asks where it left off
    assert j.turn("end the session")["ended"]


def test_mobile_spoken_with_country_code_and_wrong_length():
    j, out = play("happy", ["__start__"])
    out = j.turn("my number is +91 98123 45678")
    assert out["data"]["mobile"] == "9812345678"
    out = j.turn("nine eight one two three four five")
    assert "I heard 7 digits" in out["reply"][0]


def test_change_command_handled_locally_on_any_screen():
    from kvoice.journey import Journey
    from kvoice.mocks import Mocks
    brain = FakeBrain({})
    j = Journey(CFG, Mocks(CFG), brain)
    out = _to(j, TO_CONSENT)
    n = len(brain.seen)
    out = j.turn("change my email to new at test dot com")
    assert out["data"]["personal"]["email"] == "new@test.com" and len(brain.seen) == n  # Gemini never saw it
    out = j.turn("update my landmark")
    assert "landmark" in out["reply"][-1]
    out = j.turn("Near the station")
    assert out["data"]["address"]["landmark"] == "Near the station"


def test_db_masks_identity():
    from kvoice.core.pii import mask_data
    m = mask_data({"pan": "ABCPS1234D", "mobile": "9876543210", "personal": {"first_name": "Varun", "email": "v@x.com",
                                                                            "dob": "1995-04-12"}})
    assert m == {"pan": "ABxxxxxx4D", "mobile": "98xxxxxx10",
                 "personal": {"first_name": "V***", "email": "v***@x.com", "dob": "1995-xx-xx"}}
