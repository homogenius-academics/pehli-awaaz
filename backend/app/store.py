"""Append-only, hash-chained evidence store (SQLite).

Nothing captured at the scene is ever edited in place. Confirmations and
corrections are new entries that point at the entry they correct, and each
entry's hash covers the previous entry's hash. Any later change to a stored
entry breaks the chain, which /verify reports.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    constable_name TEXT,
    constable_id TEXT,
    police_station TEXT,
    lat REAL,
    lon REAL,
    emergency TEXT DEFAULT '{}',
    irad TEXT DEFAULT '{}',
    edar TEXT DEFAULT '{}',
    handover TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(id),
    seq INTEGER NOT NULL,
    kind TEXT NOT NULL,
    created_at TEXT NOT NULL,
    lang TEXT,
    transcript TEXT,
    extracted TEXT DEFAULT '{}',
    meta TEXT DEFAULT '{}',
    media_file TEXT,
    media_type TEXT,
    media_sha256 TEXT,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    UNIQUE(case_id, seq)
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT,
    at TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT DEFAULT '{}'
);
"""

GENESIS = "0" * 64
JSON_COLS_CASE = ("emergency", "irad", "edar", "handover")
JSON_COLS_ENTRY = ("extracted", "meta")


def now_iso() -> str:
    return datetime.now(get_settings().tz).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_entry_hash(entry: dict[str, Any]) -> str:
    payload = {
        "case_id": entry["case_id"],
        "seq": entry["seq"],
        "kind": entry["kind"],
        "created_at": entry["created_at"],
        "lang": entry.get("lang"),
        "transcript": entry.get("transcript") or "",
        "extracted": entry.get("extracted") or {},
        "meta": entry.get("meta") or {},
        "media_sha256": entry.get("media_sha256"),
        "prev_hash": entry["prev_hash"],
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Store:
    def __init__(self, data_dir: str | None = None):
        self.data_dir = Path(data_dir or get_settings().data_dir)
        self.media_dir = self.data_dir / "media"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.data_dir / "pehli_awaaz.db", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _case_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for col in JSON_COLS_CASE:
            d[col] = json.loads(d.get(col) or "{}")
        return d

    @staticmethod
    def _entry_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for col in JSON_COLS_ENTRY:
            d[col] = json.loads(d.get(col) or "{}")
        return d

    def audit(self, case_id: str | None, action: str, detail: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit(case_id, at, action, detail) VALUES (?,?,?,?)",
                (case_id, now_iso(), action, json.dumps(detail or {}, ensure_ascii=False)),
            )
            self._conn.commit()

    # -- cases -----------------------------------------------------------
    def create_case(self, *, constable_name: str, constable_id: str, police_station: str,
                    lat: float | None, lon: float | None) -> dict[str, Any]:
        stamp = datetime.now(get_settings().tz).strftime("%Y%m%d-%H%M")
        case_id = f"PA-{stamp}-{uuid.uuid4().hex[:4].upper()}"
        with self._lock:
            self._conn.execute(
                "INSERT INTO cases(id, created_at, status, constable_name, constable_id, police_station, lat, lon)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (case_id, now_iso(), "open", constable_name, constable_id, police_station, lat, lon),
            )
            self._conn.commit()
        self.audit(case_id, "case_created", {"constable_id": constable_id})
        return self.get_case(case_id)

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        return self._case_row(row) if row else None

    def list_cases(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM cases ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._case_row(r) for r in rows]

    def update_case(self, case_id: str, **fields: Any) -> dict[str, Any]:
        if not fields:
            return self.get_case(case_id)
        cols, values = [], []
        for key, value in fields.items():
            cols.append(f"{key}=?")
            values.append(json.dumps(value, ensure_ascii=False) if key in JSON_COLS_CASE else value)
        with self._lock:
            self._conn.execute(f"UPDATE cases SET {', '.join(cols)} WHERE id=?", (*values, case_id))
            self._conn.commit()
        return self.get_case(case_id)

    # -- entries (append-only) --------------------------------------------
    def save_media(self, case_id: str, data: bytes, ext: str) -> tuple[str, str]:
        digest = sha256_bytes(data)
        folder = self.media_dir / case_id
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{digest[:16]}.{ext.lstrip('.') or 'bin'}"
        (folder / name).write_bytes(data)
        return name, digest

    def media_path(self, case_id: str, name: str) -> Path | None:
        path = (self.media_dir / case_id / name).resolve()
        if self.media_dir.resolve() not in path.parents or not path.exists():
            return None
        return path

    def add_entry(self, case_id: str, *, kind: str, transcript: str = "", lang: str | None = None,
                  extracted: dict[str, Any] | None = None, meta: dict[str, Any] | None = None,
                  media: bytes | None = None, media_type: str | None = None,
                  media_ext: str = "wav") -> dict[str, Any]:
        media_file = media_sha = None
        if media:
            media_file, media_sha = self.save_media(case_id, media, media_ext)
        with self._lock:
            last = self._conn.execute(
                "SELECT seq, entry_hash FROM entries WHERE case_id=? ORDER BY seq DESC LIMIT 1", (case_id,)
            ).fetchone()
            seq = (last["seq"] + 1) if last else 1
            entry = {
                "case_id": case_id, "seq": seq, "kind": kind, "created_at": now_iso(),
                "lang": lang, "transcript": transcript or "", "extracted": extracted or {},
                "meta": meta or {}, "media_file": media_file, "media_type": media_type,
                "media_sha256": media_sha, "prev_hash": last["entry_hash"] if last else GENESIS,
            }
            entry["entry_hash"] = compute_entry_hash(entry)
            self._conn.execute(
                "INSERT INTO entries(case_id, seq, kind, created_at, lang, transcript, extracted, meta,"
                " media_file, media_type, media_sha256, prev_hash, entry_hash)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (case_id, seq, kind, entry["created_at"], lang, entry["transcript"],
                 json.dumps(entry["extracted"], ensure_ascii=False), json.dumps(entry["meta"], ensure_ascii=False),
                 media_file, media_type, media_sha, entry["prev_hash"], entry["entry_hash"]),
            )
            self._conn.commit()
        return entry

    def entries(self, case_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM entries WHERE case_id=? ORDER BY seq", (case_id,)).fetchall()
        return [self._entry_row(r) for r in rows]

    def get_entry(self, case_id: str, seq: int) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM entries WHERE case_id=? AND seq=?", (case_id, seq)).fetchone()
        return self._entry_row(row) if row else None

    def verify_chain(self, case_id: str) -> dict[str, Any]:
        prev = GENESIS
        checked = 0
        for entry in self.entries(case_id):
            if entry["prev_hash"] != prev:
                return {"ok": False, "broken_at_seq": entry["seq"], "reason": "previous-hash link mismatch",
                        "checked": checked}
            if compute_entry_hash(entry) != entry["entry_hash"]:
                return {"ok": False, "broken_at_seq": entry["seq"], "reason": "entry content changed",
                        "checked": checked}
            if entry.get("media_file"):
                path = self.media_path(case_id, entry["media_file"])
                if path is None or sha256_bytes(path.read_bytes()) != entry["media_sha256"]:
                    return {"ok": False, "broken_at_seq": entry["seq"], "reason": "media file missing or changed",
                            "checked": checked}
            prev = entry["entry_hash"]
            checked += 1
        return {"ok": True, "checked": checked, "head_hash": prev}

    def audit_log(self, case_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM audit WHERE case_id=? ORDER BY id", (case_id,)).fetchall()
        return [{**dict(r), "detail": json.loads(r["detail"] or "{}")} for r in rows]
