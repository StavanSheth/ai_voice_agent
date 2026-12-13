"""Backend server: FastAPI + WebSocket. The React app (frontend/) shows the screens and sends taps;
the voice loop runs here on the laptop (mic, STT, TTS) and pushes UI events to every connected browser.

  run -m kvoice.server            voice on (mic + speaker, headphones)
  run -m kvoice.server --no-voice text and taps only, no models loaded
  --scenario NAME                 any scenario from fixtures/scenarios.yaml
Then open http://localhost:8000 (built app) or http://localhost:5173 (Vite dev server)."""
import argparse
import asyncio
import json
import re
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from dotenv import load_dotenv

from kvoice.brain import Brain
from kvoice.core.config import ROOT, load
from kvoice.core.db import DB
from kvoice.journey import Journey
from kvoice.mocks import Mocks
from kvoice.voice import VoiceLoop

DIST = ROOT.parent / "frontend" / "dist"


class WsHub:
    """The voice loop's UI: forwards posts to all browsers. Keeps the current session's posts so a
    browser that connects late (or reloads) is brought up to date."""

    def __init__(self):
        self.clients, self.backlog, self.aloop = set(), [], None

    def post(self, kind, payload=None):
        msg = json.dumps({"kind": kind, "payload": payload}, default=str)
        if kind == "session":  # a new session starts a fresh backlog, keeping the latest mic status
            self.backlog = [m for m in self.backlog if '"kind": "status"' in m][-1:]
        self.backlog.append(msg)
        if self.aloop:
            asyncio.run_coroutine_threadsafe(self._send(msg), self.aloop)

    async def _send(self, msg):
        for ws in list(self.clients):
            try:
                await ws.send_text(msg)
            except Exception:
                self.clients.discard(ws)


def create_app(scenario=None, voice=False, no_llm=False):
    cfg = load(scenario)
    hub, db = WsHub(), DB()
    load_dotenv(ROOT.parent / ".env")
    brain = None if no_llm else Brain(cfg)
    print(f"Gemini: {'on, ' + cfg['gemini']['model'] if brain and brain.client else 'off (rules only)'}")
    journey = Journey(cfg, Mocks(cfg), brain)
    loop = VoiceLoop(cfg, journey, hub, db)
    if voice:
        from kvoice.audio import Mic, Player
        from kvoice.speech.stt import STT
        from kvoice.speech.tts import TTS
        print("Loading speech models (about 30 s)...")
        loop.stt, loop.tts = STT(cfg), TTS(cfg)
        static = []
        for k in cfg["copy"]:
            try:
                static.append(journey.line(k))
            except (KeyError, IndexError):
                pass  # needs runtime values; synthesised live
        loop.tts.warm(static)
        loop.mic, loop.player = Mic(cfg), Player(cfg["tts"]["rate"])

    app = FastAPI(title="Kissht voice agent demo")

    @app.on_event("startup")
    async def _start():
        hub.aloop = asyncio.get_running_loop()
        loop.start()

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        for msg in list(hub.backlog):
            await sock.send_text(msg)
        hub.clients.add(sock)
        try:
            while True:
                m = json.loads(await sock.receive_text())
                if m.get("type") == "tap":
                    loop.tap(str(m["target"]))
                elif m.get("type") == "text" and str(m.get("text", "")).strip():
                    loop.text(str(m["text"])[:500])
                elif m.get("type") == "input" and re.fullmatch(r"[a-z_0-9]{2,30}", str(m.get("field", ""))):
                    loop.input(m["field"], str(m.get("value", ""))[:200])
                elif m.get("type") in ("stop", "resume"):
                    loop.set_muted(m["type"] == "stop")
                elif m.get("type") == "new_session":
                    loop.new_session()
        except WebSocketDisconnect:
            hub.clients.discard(sock)

    @app.get("/api/health")
    def health():
        return {"ok": True, "db": bool(db.conn), "voice": voice, "scenario": cfg["scenario"], "session": loop.sid}

    @app.get("/api/sessions")
    def sessions():
        return db.sessions()

    @app.get("/api/sessions/{sid}")
    def session(sid: str):
        return db.session(sid) or {}

    if DIST.exists():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="app")
    return app


def main():
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--no-llm", action="store_true", help="rules only, no Gemini calls")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    uvicorn.run(create_app(a.scenario, voice=not a.no_voice, no_llm=a.no_llm), host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
