"""The user's profile: facts taken from their own CV, and what they are looking for. The only source for CV text."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from jobagent_app import paths

KINDS = ("job", "education", "project", "skill", "military", "volunteer", "award", "certificate", "other")
EMPTY_PREFS = {"roles": [], "locations": [], "remote": "ok", "max_years": None, "companies": [], "exclude_companies": [],
               "exclude_words": [], "cv_language": "en", "cv_pages": 1, "notes": ""}


def path() -> Path:
    return paths.home() / "profile.json"


def load() -> dict | None:
    return json.loads(path().read_text(encoding="utf-8")) if path().exists() else None


def validate(p: dict) -> list[str]:
    errs = []
    if not str(p.get("name", "")).strip():
        errs.append("name is missing")
    if not isinstance(p.get("contact"), dict) or not p["contact"].get("email"):
        errs.append("contact.email is missing")
    seen = set()
    for i, f in enumerate(p.get("facts") or []):
        fid = f.get("id", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{1,40}", str(fid)):
            errs.append(f"fact {i}: id must be short latin letters, digits, '.', '_' or '-'")
        if fid in seen:
            errs.append(f"fact id used twice: {fid}")
        seen.add(fid)
        if f.get("kind") not in KINDS:
            errs.append(f"{fid}: kind must be one of {KINDS}")
        if not str(f.get("text", "")).strip():
            errs.append(f"{fid}: text is empty")
        if f.get("status", "ok") not in ("ok", "ask"):
            errs.append(f"{fid}: status must be ok or ask")
    if not seen:
        errs.append("no facts")
    pr = p.get("preferences") or {}
    if pr.get("remote", "ok") not in ("ok", "only", "no"):
        errs.append("preferences.remote must be ok, only or no")
    if pr.get("cv_language", "en") not in ("en", "he"):
        errs.append("preferences.cv_language must be en or he")
    if pr.get("cv_pages", 1) not in (1, 2):
        errs.append("preferences.cv_pages must be 1 or 2")
    return errs


def save(p: dict) -> dict:
    p = {**p, "preferences": {**EMPTY_PREFS, **(p.get("preferences") or {})}}
    p.setdefault("never_claim", [])
    p.setdefault("languages", [])
    if errs := validate(p):
        raise ValueError("; ".join(errs[:12]))
    tmp = path().with_suffix(".tmp")
    if path().exists():
        (paths.work() / "profile_backup.json").write_text(path().read_text(encoding="utf-8"), encoding="utf-8")
    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path())
    return p


def read_document(f: Path) -> str:
    """Plain text of a CV file. A scanned PDF has no text layer and gives an empty string."""
    ext = f.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(f))
        text = "\n\n".join((pg.extract_text() or "") for pg in r.pages)
        links = {a.get_object().get("/A", {}).get("/URI") for pg in r.pages for a in (pg.get("/Annots") or [])
                 if a.get_object().get("/A")}
        links = sorted(str(x) for x in links if x)
        return (text + ("\n\nLinks in the file:\n" + "\n".join(links) if links else "")).strip()
    if ext == ".docx":
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(f) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 20_000_000:
                raise ValueError("document too large")
            root = ET.fromstring(z.read(info))
        return "\n".join("".join(t.text or "" for t in p.iter(w + "t")) for p in root.iter(w + "p")).strip()
    raw = f.read_bytes()
    for enc in ("utf-8-sig", "cp1255"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace").strip()
