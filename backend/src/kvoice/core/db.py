"""PostgreSQL persistence (schema: database/schema.sql). Everything written is masked dummy data.
If the database is down the demo keeps running and logs to logs/turns.jsonl instead."""
import json
import os

import psycopg

from kvoice.core.logging import log_turn
from kvoice.core.pii import mask, mask_data

DSN = os.environ.get("KVOICE_DB", "postgresql://kvoice@localhost:5433/kvoice")
CONSENT_TAPS = ("consent_", "allow_", "deny_", "read_accept", "authorise", "approve", "decline")


class DB:
    def __init__(self, dsn=DSN):
        try:
            self.conn = psycopg.connect(dsn, autocommit=True, connect_timeout=3)
        except psycopg.OperationalError as e:
            print(f"Database unavailable ({e.__class__.__name__}); logging to logs/turns.jsonl. Run database\\db start")
            self.conn = None

    def _x(self, sql, *args):
        if self.conn:
            return self.conn.execute(sql, args)

    def start_session(self, sid, scenario):
        self._x("INSERT INTO sessions (id, scenario) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING", sid, scenario)

    def turn(self, sid, source, user, state, ms):
        if not self.conn:
            return log_turn(user, state, ms)
        reply = mask(" ".join(state.get("reply", [])))
        self._x("""INSERT INTO turns (session_id, source, user_text, screen, step, reply, retries, latency_ms)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                sid, source, user.split("=")[0] + "=[typed]" if user.startswith("set:") else mask(user), state.get("screen"), str(state.get("step")), reply, state.get("retries"), round(ms))
        self._x("""UPDATE sessions SET screen = %s, outcome = NULLIF(%s, ''), application = %s,
                   ended_at = CASE WHEN %s THEN now() END WHERE id = %s""",
                state.get("screen"), state.get("outcome", ""), json.dumps(mask_data(state.get("data", {})), default=str),
                bool(state.get("ended")), sid)
        if source == "tap" and user[4:].startswith(CONSENT_TAPS):
            self._x("INSERT INTO consent_events (session_id, screen, target) VALUES (%s, %s, %s)", sid, state.get("screen"), user[4:])

    def sessions(self, limit=20):
        if not self.conn:
            return []
        cur = self.conn.execute("SELECT id, scenario, started_at, ended_at, outcome, screen FROM sessions ORDER BY started_at DESC LIMIT %s", (limit,))
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def session(self, sid):
        if not self.conn:
            return None
        q = lambda sql: [dict(zip([c.name for c in cur.description], r)) for cur in [self.conn.execute(sql, (sid,))] for r in cur.fetchall()]
        s = q("SELECT * FROM sessions WHERE id = %s")
        return s and {**s[0], "turns": q("SELECT * FROM turns WHERE session_id = %s ORDER BY id"),
                      "consents": q("SELECT * FROM consent_events WHERE session_id = %s ORDER BY id")}
