-- Kissht voice agent demo database. Dummy data only; transcripts are PII-masked; no audio is stored.
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,                 -- also the LangGraph thread id
    scenario    TEXT NOT NULL,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at    TIMESTAMPTZ,
    outcome     TEXT,                             -- complete, handoff, permission_denied, stopped
    screen      TEXT,                             -- last screen reached
    application JSONB NOT NULL DEFAULT '{}'       -- personal, income, bank, offers, selection (dummy values)
);

CREATE TABLE IF NOT EXISTS turns (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    ts          TIMESTAMPTZ NOT NULL DEFAULT now(),
    source      TEXT NOT NULL,                    -- voice, text or tap
    user_text   TEXT,                             -- masked
    screen      TEXT,
    step        TEXT,
    reply       TEXT,                             -- masked
    retries     INT,
    latency_ms  INT
);
CREATE INDEX IF NOT EXISTS turns_session_idx ON turns(session_id, ts);

-- Audit trail: every consent and permission the user tapped (never the agent).
CREATE TABLE IF NOT EXISTS consent_events (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    ts          TIMESTAMPTZ NOT NULL DEFAULT now(),
    screen      TEXT NOT NULL,
    target      TEXT NOT NULL                     -- e.g. consent_1, allow_sms, deny_location, authorise, approve
);
