"""SQLite storage: finished results, reusable transcripts, unfinished work, known failures,
route health.

One file, no server to run. The queries are simple upserts, so moving to Postgres and Redis
for production (docs/ARCHITECTURE.md) replaces this module and nothing else.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from . import PIPELINE_VERSION
from .models import Result, Transcript, Video

#: Change this with the schema. An older file is rebuilt: everything in it can be recomputed.
SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS transcripts (
    video_id TEXT PRIMARY KEY, video TEXT, transcript TEXT, version INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS results (
    video_id TEXT, lang TEXT, simulated INTEGER, body TEXT, version INTEGER, created REAL,
    PRIMARY KEY (video_id, lang, simulated));
CREATE TABLE IF NOT EXISTS pieces (
    video_id TEXT, step TEXT, maker TEXT, piece TEXT, text TEXT, created REAL,
    PRIMARY KEY (video_id, step, maker, piece));
CREATE TABLE IF NOT EXISTS failures (
    video_id TEXT PRIMARY KEY, code TEXT, detail TEXT, until REAL);
CREATE TABLE IF NOT EXISTS breakers (
    domain TEXT PRIMARY KEY, failures INTEGER, open_until REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, video_id TEXT, lang TEXT, outcome TEXT, route TEXT,
    cached INTEGER, total_ms INTEGER, cost_usd REAL, created REAL);
"""


class Store:
    def __init__(self, path: Path | str, cache_days: int = 30):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._ttl = cache_days * 86400
        self._db.execute("PRAGMA journal_mode=WAL")
        if self._db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            for table in ("transcripts", "results", "pieces", "failures", "breakers", "runs"):
                self._db.execute(f"DROP TABLE IF EXISTS {table}")
            self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self._db.executescript(SCHEMA)
        self.purge()

    def _run(self, sql: str, *args) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def purge(self) -> None:
        """Drop anything past its lifetime. YouTube data may not be kept beyond 30 days."""
        oldest = time.time() - self._ttl
        for table in ("transcripts", "results"):
            self._run(
                f"DELETE FROM {table} WHERE created < ? OR version != ?", oldest, PIPELINE_VERSION
            )
        self._run("DELETE FROM pieces WHERE created < ?", oldest)
        self._run("DELETE FROM failures WHERE until < ?", time.time())

    # --- Results -------------------------------------------------------------------

    def result(self, video_id: str, lang: str, simulated: bool = False) -> Result | None:
        rows = self._run(
            "SELECT body FROM results"
            " WHERE video_id=? AND lang=? AND simulated=? AND version=? AND created>?",
            video_id,
            lang,
            int(simulated),
            PIPELINE_VERSION,
            time.time() - self._ttl,
        )
        return Result.model_validate_json(rows[0]["body"]) if rows else None

    def save_result(self, r: Result) -> None:
        self._run(
            "INSERT OR REPLACE INTO results VALUES (?,?,?,?,?,?)",
            r.video.id,
            r.lang,
            int(r.simulated),
            r.model_dump_json(),
            r.version,
            r.created_at,
        )

    def transcript(self, video_id: str) -> tuple[Video, Transcript] | None:
        """A transcript is language-independent, so a second output language reuses it."""
        rows = self._run(
            "SELECT video, transcript FROM transcripts"
            " WHERE video_id=? AND version=? AND created>?",
            video_id,
            PIPELINE_VERSION,
            time.time() - self._ttl,
        )
        if not rows:
            return None
        return (
            Video.model_validate_json(rows[0]["video"]),
            Transcript.model_validate_json(rows[0]["transcript"]),
        )

    def save_transcript(self, video: Video, transcript: Transcript) -> None:
        self._run(
            "INSERT OR REPLACE INTO transcripts VALUES (?,?,?,?,?)",
            video.id,
            video.model_dump_json(),
            transcript.model_dump_json(),
            PIPELINE_VERSION,
            time.time(),
        )

    def history(self, limit: int = 24) -> list[dict]:
        rows = self._run(
            "SELECT body FROM results WHERE version=? AND simulated=0"
            " ORDER BY created DESC LIMIT ?",
            PIPELINE_VERSION,
            limit,
        )
        out = []
        for row in rows:
            r = Result.model_validate_json(row["body"])
            out.append(
                {
                    "id": r.video.id,
                    "title": r.video.title,
                    "channel": r.video.channel,
                    "duration": r.video.duration,
                    "spoken": r.transcript.lang,
                    "lang": r.lang,
                    "route": r.transcript.route,
                    "origin": r.transcript.origin,
                    "created_at": r.created_at,
                }
            )
        return out

    def forget(self, video_id: str) -> None:
        for table in ("results", "transcripts", "pieces", "failures"):
            self._run(f"DELETE FROM {table} WHERE video_id=?", video_id)

    # --- Unfinished work (see Pieces) --------------------------------------------------

    def pieces(self, video_id: str, step: str, maker: str) -> dict[str, str]:
        rows = self._run(
            "SELECT piece, text FROM pieces WHERE video_id=? AND step=? AND maker=? AND created>?",
            video_id,
            step,
            maker,
            time.time() - self._ttl,
        )
        return {r["piece"]: r["text"] for r in rows}

    def save_piece(self, video_id: str, step: str, maker: str, piece: str, text: str) -> None:
        self._run(
            "INSERT OR REPLACE INTO pieces VALUES (?,?,?,?,?,?)",
            video_id,
            step,
            maker,
            piece,
            text,
            time.time(),
        )

    def drop_pieces(self, video_id: str, step: str) -> None:
        self._run("DELETE FROM pieces WHERE video_id=? AND step=?", video_id, step)

    # --- Known failures --------------------------------------------------------------

    def failure(self, video_id: str) -> tuple[str, str] | None:
        rows = self._run(
            "SELECT code, detail FROM failures WHERE video_id=? AND until>?", video_id, time.time()
        )
        return (rows[0]["code"], rows[0]["detail"]) if rows else None

    def save_failure(self, video_id: str, code: str, detail: str, seconds: int) -> None:
        self._run(
            "INSERT OR REPLACE INTO failures VALUES (?,?,?,?)",
            video_id,
            code,
            detail,
            time.time() + seconds,
        )

    # --- Route health ----------------------------------------------------------------

    def breaker(self, domain: str) -> tuple[int, float, str]:
        rows = self._run("SELECT * FROM breakers WHERE domain=?", domain)
        if not rows:
            return 0, 0.0, ""
        return rows[0]["failures"], rows[0]["open_until"], rows[0]["reason"]

    def save_breaker(self, domain: str, failures: int, open_until: float, reason: str) -> None:
        self._run(
            "INSERT OR REPLACE INTO breakers VALUES (?,?,?,?)", domain, failures, open_until, reason
        )

    # --- Run log ---------------------------------------------------------------------

    def log_run(
        self,
        video_id: str,
        lang: str,
        outcome: str,
        *,
        route: str = "",
        cached: bool = False,
        total_ms: int = 0,
        cost_usd: float = 0.0,
    ) -> None:
        self._run(
            "INSERT INTO runs (video_id, lang, outcome, route, cached, total_ms, cost_usd, created)"
            " VALUES (?,?,?,?,?,?,?,?)",
            video_id,
            lang,
            outcome,
            route,
            int(cached),
            total_ms,
            cost_usd,
            time.time(),
        )

    def stats(self) -> dict:
        rows = self._run(
            "SELECT outcome, route, cached, COUNT(*) n, AVG(total_ms) ms, SUM(cost_usd) usd"
            " FROM runs GROUP BY outcome, route, cached"
        )
        return {
            "runs": sum(r["n"] for r in rows),
            "from_cache": sum(r["n"] for r in rows if r["cached"]),
            "cost_usd": round(sum(r["usd"] or 0 for r in rows), 4),
            "by_outcome": [
                {
                    "outcome": r["outcome"],
                    "route": r["route"],
                    "cached": bool(r["cached"]),
                    "runs": r["n"],
                    "avg_ms": round(r["ms"] or 0),
                }
                for r in rows
            ],
        }


class Pieces:
    """The finished pieces of one long step, kept until the whole step is done. A run that is
    cut short, by closing the app for example, then goes on where it stopped.

    ``maker`` is the model at work: what one has done is not mixed into the work of another.
    Without a store, nothing is kept.
    """

    def __init__(self, store: Store | None = None, video_id: str = "", step: str = ""):
        self._store = store
        self._about = (video_id, step)

    def load(self, maker: str) -> dict[str, str]:
        return self._store.pieces(*self._about, maker) if self._store else {}

    def save(self, maker: str, piece: str, text: str) -> None:
        if self._store:
            self._store.save_piece(*self._about, maker, piece, text)

    def clear(self) -> None:
        if self._store:
            self._store.drop_pieces(*self._about)
