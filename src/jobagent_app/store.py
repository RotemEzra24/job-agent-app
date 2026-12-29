"""Jobs in one SQLite file, shared by the app and by the command-line tool Claude uses."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse

from jobagent_app import paths

VERDICTS = ("good", "stretch", "gap", "")            # fits, partly fits, misses a must-have, not checked yet
OUTCOMES = ("", "phone", "interview", "offer", "rejected", "no_reply")
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, url_key TEXT UNIQUE, same_key TEXT, company TEXT, title TEXT, location TEXT, url TEXT,
  posted TEXT, found TEXT, score INTEGER, verdict TEXT DEFAULT '', summary TEXT DEFAULT '', reasons TEXT DEFAULT '[]',
  gaps TEXT DEFAULT '[]', ad TEXT DEFAULT '', status TEXT DEFAULT 'open', applied_at TEXT, outcome TEXT DEFAULT '',
  notes TEXT DEFAULT '', cv_path TEXT DEFAULT '', cv_warnings TEXT DEFAULT '[]', closed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS queue(job_id TEXT, task TEXT, at TEXT, PRIMARY KEY(job_id, task));
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def url_key(url: str) -> str:
    u = urlparse(url.strip())
    q = [(k, v) for k, v in parse_qsl(u.query) if not re.match(r"utm_|ref$|refid|trk|source$|src$|gclid|fbclid", k, re.I)]
    host = (u.hostname or "").removeprefix("www.")
    return f"{host}{u.path.rstrip('/')}" + (f"?{urlencode(sorted(q))}" if q else "")


def _norm(s: str) -> str:
    return " ".join(re.findall(r"\w+", (s or "").lower()))


def same_key(company: str, title: str, location: str) -> str:
    return "|".join(_norm(x) for x in (company, title, location))


class Store:
    def __init__(self, path=None):
        self.path = str(path or paths.home() / "jobs.db")
        with self._db() as c:
            c.executescript(SCHEMA)

    def _db(self) -> "_Conn":
        return _Conn(self.path)

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("reasons", "gaps", "cv_warnings"):
            d[k] = json.loads(d[k] or "[]")
        return d

    def all(self) -> list[dict]:
        with self._db() as c:
            return [self._row(r) for r in c.execute("SELECT * FROM jobs ORDER BY found DESC")]

    def get(self, job_id: str) -> dict:
        with self._db() as c:
            r = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if r is None:
            raise ValueError(f"unknown job {job_id}")
        return self._row(r)

    def find(self, url: str, company: str, title: str, location: str) -> str | None:
        with self._db() as c:
            r = c.execute("SELECT id FROM jobs WHERE url_key=? OR same_key=? LIMIT 1",
                          (url_key(url) if url else "-", same_key(company, title, location))).fetchone()
        return r["id"] if r else None

    def add(self, j: dict) -> tuple[str, bool]:
        """(id, is_new). A known job gets fresh check results; what the user did with it is never changed."""
        company, title = str(j.get("company", "")).strip(), str(j.get("title", "")).strip()
        url = str(j.get("url", "")).strip()
        if not company or not title:
            raise ValueError("company and title are required")
        if url and not re.match(r"https?://", url):
            raise ValueError(f"not a full link: {url[:80]}")
        loc = str(j.get("location", "")).strip()
        jid = self.find(url, company, title, loc)
        if jid:
            self.update(jid, **{k: j[k] for k in ("score", "verdict", "summary", "reasons", "gaps", "ad", "posted")
                                if j.get(k) not in (None, "", [])})
            return jid, False
        jid = "J" + hashlib.sha256((url_key(url) if url else same_key(company, title, loc)).encode()).hexdigest()[:6].upper()
        with self._db() as c:
            c.execute("INSERT INTO jobs(id,url_key,same_key,company,title,location,url,posted,found) VALUES(?,?,?,?,?,?,?,?,?)",
                      (jid, url_key(url) if url else jid, same_key(company, title, loc), company, title, loc, url,
                       str(j.get("posted") or "")[:10], now()))
        self.update(jid, **{k: j[k] for k in ("score", "verdict", "summary", "reasons", "gaps", "ad") if j.get(k) is not None})
        return jid, True

    def update(self, job_id: str, **kw) -> None:
        if not kw:
            return
        self.get(job_id)
        ok = {"score", "verdict", "summary", "reasons", "gaps", "ad", "posted", "status", "applied_at", "outcome", "notes",
              "cv_path", "cv_warnings", "closed"}
        if bad := set(kw) - ok:
            raise ValueError(f"unknown fields: {sorted(bad)}")
        if "verdict" in kw and kw["verdict"] not in VERDICTS:
            raise ValueError(f"verdict must be one of {VERDICTS}")
        if "outcome" in kw and kw["outcome"] not in OUTCOMES:
            raise ValueError(f"outcome must be one of {OUTCOMES}")
        if kw.get("score") is not None and "score" in kw:
            kw["score"] = max(0, min(100, int(kw["score"])))
        for k in ("reasons", "gaps", "cv_warnings"):
            if k in kw:
                kw[k] = json.dumps([str(x) for x in kw[k]], ensure_ascii=False)
        with self._db() as c:
            c.execute(f"UPDATE jobs SET {', '.join(f'{k}=?' for k in kw)} WHERE id=?", (*kw.values(), job_id))

    # ---- what the user asked for in the app, waiting for Claude
    def ask(self, job_id: str, task: str) -> None:
        if task not in ("cv", "check"):
            raise ValueError("unknown task")
        self.get(job_id)
        with self._db() as c:
            c.execute("INSERT OR IGNORE INTO queue VALUES(?,?,?)", (job_id, task, now()))

    def done(self, job_id: str, task: str) -> None:
        with self._db() as c:
            c.execute("DELETE FROM queue WHERE job_id=? AND task=?", (job_id, task))

    def queue(self) -> list[dict]:
        with self._db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM queue ORDER BY at")]


class _Conn:
    """A short-lived connection: commit on success, always closed (Windows cannot replace a file that is open)."""

    def __init__(self, path: str):
        self.path = path

    def __enter__(self) -> sqlite3.Connection:
        self.c = sqlite3.connect(self.path, timeout=15)
        self.c.row_factory = sqlite3.Row
        return self.c

    def __exit__(self, kind, *_):
        if kind is None:
            self.c.commit()
        self.c.close()
