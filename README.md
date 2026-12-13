# Kissht voice agent (MVP demo)

A voice guide through the 15 RING onboarding screens, on dummy data. The mock app copies the
*Conversion Flows Board*. Plan: `../Kissht voice agent MVP plan.pdf`.

```
kissht-voice-agent/
  backend/    Python: journey (LangGraph), rule router, mocks, speech (Whisper, Kokoro), FastAPI server, tests
  frontend/   React + Vite: the RING mock app (15 screens) + transcript panel, talks to the backend over a WebSocket
  database/   PostgreSQL 16 (local, port 5433): schema.sql, db.bat
  run.bat     runs backend commands with the project env (conda isn't on PATH)
  start.bat   one command: database + backend + opens the app
  .env        GEMINI_API_KEY (git-ignored)
```

## Run
```
start               full voice demo (headphones): opens http://localhost:8000
start --no-voice    type and tap only, no speech models loaded
```
Frontend development with hot reload: run `start --no-voice`, then in `frontend/` run `npm run dev` and open http://localhost:5173.

## How it fits together
- The **backend** owns every decision: the journey, gates, retries, OTP checks and mocks. The **frontend** only draws
  UI events (`show_screen`, `fill`, `popup`, `enable`, `end`) and sends back taps or typed text.
- The voice loop runs on the laptop: mic, then VAD, then Whisper, then journey, then UI events and Kokoro speech. Interrupting the agent stops playback.
- Every turn, the dummy application and every consent or permission tap are saved in PostgreSQL. Transcripts are masked and no audio is kept.
- Consent, permission and legal controls are always tapped by the user. A spoken "yes" is never consent.

## Test
```
run -m pytest        (from anywhere; uses backend/)
```
Every scenario in `backend/fixtures/scenarios.yaml` runs end to end, plus a WebSocket and database test.

## Where things live
- Spoken lines: `backend/config/copy/scripts.yaml`. FAQ: `backend/config/faq.yaml`. Limits, OTP, models: `backend/config/app.yaml`.
- Mock rules (not Kissht policy): `backend/fixtures/lenders.yaml`. Dummy customer: `backend/fixtures/persona.yaml`.
- Speech checks: `run scripts\check_env.py --roundtrip`, `run scripts\bench_tts.py`, `run scripts\bench_stt.py --mic 50`.
