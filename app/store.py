"""SQLite: the documents and an append-only history of who did what."""

import json
import sqlite3
import threading
from datetime import datetime, timezone

from .models import Finding, Invoice

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE, status TEXT NOT NULL,
  pages INTEGER DEFAULT 0, page_text TEXT DEFAULT '', has_ink INTEGER DEFAULT 0,
  reader TEXT DEFAULT '', seconds REAL DEFAULT 0, input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0,
  original TEXT, invoice TEXT, findings TEXT DEFAULT '[]',
  route TEXT DEFAULT '', accounting_id TEXT DEFAULT '', created TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL,
  action TEXT NOT NULL, detail TEXT DEFAULT '');
"""
# waiting -> queued -> reading -> read -> review | registered; review -> registered | rejected
# Added later, so a database from an earlier version gets them too.
# took: seconds from start to result. again: why a repeated run must not decide alone. rerun: what it found.
ADDED = {"started": "TEXT DEFAULT ''", "took": "REAL", "again": "TEXT DEFAULT ''", "rerun": "TEXT"}
RUNNING = "status IN ('queued','reading','read') AND NOT (sha256 LIKE '%#%' AND invoice IS NULL)"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        have = {row["name"] for row in self._db.execute("PRAGMA table_info(documents)")}
        for name, kind in ADDED.items():
            if name not in have:
                self._db.execute(f"ALTER TABLE documents ADD COLUMN {name} {kind}")
        # A document that was being read when the server stopped is read again. "#2" marks the second invoice in a
        # file; it has no file of its own and comes back when the first one is read
        self._db.execute("UPDATE documents SET status='queued' WHERE status='reading'"
            " AND (sha256 NOT LIKE '%#%' OR invoice IS NOT NULL)")
        self._db.commit()

    def _run(self, sql, args=()):
        with self._lock:
            cursor = self._db.execute(sql, args)
            self._db.commit()
            return cursor

    def add(self, filename, sha256, status="queued"):
        """New document id, or None when exactly this file was received before."""
        try:
            cursor = self._run(
                "INSERT INTO documents (filename, sha256, status, created, updated) VALUES (?,?,?,?,?)",
                (filename, sha256, status, now(), now()),
            )
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def update(self, doc_id, **values):
        for key in ("original", "invoice"):
            if isinstance(values.get(key), Invoice):
                values[key] = values[key].model_dump_json()
        if "findings" in values:
            values["findings"] = json.dumps([f.model_dump() for f in values["findings"]], ensure_ascii=False)
        if values.get("rerun") is not None:
            values["rerun"] = json.dumps(values["rerun"])
        values["updated"] = now()
        columns = ", ".join(f"{name}=?" for name in values)
        self._run(f"UPDATE documents SET {columns} WHERE id=?", (*values.values(), doc_id))

    def get(self, doc_id):
        with self._lock:
            row = self._db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        return _document(row) if row else None

    def by_hash(self, sha256):
        with self._lock:
            row = self._db.execute("SELECT * FROM documents WHERE sha256=?", (sha256,)).fetchone()
        return _document(row) if row else None

    def all(self):
        with self._lock:
            rows = self._db.execute("SELECT * FROM documents ORDER BY id").fetchall()
        return [_document(row) for row in rows]

    def request_run(self, doc_id, again, limit):
        """Queues a document unless `limit` are running. Counting and queuing are one step, so two people pressing
        Run at the same moment cannot get past the limit."""
        with self._lock:
            running = self._db.execute(f"SELECT COUNT(*) FROM documents WHERE {RUNNING}").fetchone()[0]
            if running >= limit:
                return False
            self.update(doc_id, status="queued", again=again, rerun=None, started="", took=None)
            return True

    def claim_next(self):
        """Hands a queued document to exactly one worker."""
        with self._lock:
            row = self._db.execute("SELECT * FROM documents WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
            if row is None:
                return None
            self._run("UPDATE documents SET status='reading', started=?, updated=? WHERE id=?", (now(), now(), row["id"]))
            return _document(row)

    def log(self, doc_id, actor, action, detail=""):
        """`detail` is plain text, or an (English, Japanese) pair."""
        if isinstance(detail, tuple):
            detail = json.dumps({"en": detail[0], "ja": detail[1]}, ensure_ascii=False)
        self._run(
            "INSERT INTO events (document_id, at, actor, action, detail) VALUES (?,?,?,?,?)",
            (doc_id, now(), actor, action, detail),
        )

    def events(self, doc_id):
        with self._lock:
            rows = self._db.execute("SELECT * FROM events WHERE document_id=? ORDER BY id", (doc_id,)).fetchall()
        return [dict(row) for row in rows]


def _document(row):
    doc = dict(row)
    for key in ("original", "invoice"):
        doc[key] = Invoice.model_validate_json(doc[key]) if doc[key] else None
    doc["rerun"] = json.loads(doc["rerun"]) if doc["rerun"] else None
    doc["findings"] = [Finding(**f) for f in json.loads(doc["findings"])]
    return doc
