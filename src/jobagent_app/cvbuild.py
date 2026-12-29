"""Turn the CV Claude drafted into a PDF, after checking it against the profile. Nothing that fails is saved."""
from __future__ import annotations

import io
import json
import re
import shutil
import tempfile
from pathlib import Path

from jobagent_app import paths

SIZES = ("10", "9.7", "9.4", "9.1")            # a small overflow is solved by a slightly smaller font, never below 9.1
NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _nums(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(s or "")}


def _lines(cv: dict):
    """(where, text, facts) for every claim in the CV."""
    yield "headline", cv.get("headline", ""), cv.get("headline_facts") or []
    for x in cv.get("profile") or []:
        yield "profile", x.get("text", ""), x.get("facts") or []
    for g in cv.get("skills") or []:
        for x in g.get("items") or []:
            yield f"skill in {g.get('group', '')}", x.get("text", ""), x.get("facts") or []
    for s in cv.get("sections") or []:
        for it in s.get("items") or []:
            head = " ".join(str(it.get(k) or "") for k in ("heading", "sub", "dates"))
            yield "heading", head, it.get("facts") or []
            for x in it.get("bullets") or []:
                yield "bullet", x.get("text", ""), x.get("facts") or []


def check(cv: dict, profile: dict) -> tuple[list[str], list[str]]:
    """(errors, warnings). Errors block the PDF."""
    facts = {f["id"]: f for f in profile["facts"]}
    errs, warns = [], []
    if cv.get("language") not in ("en", "he"):
        errs.append("language must be en or he")
    if not (cv.get("headline") or "").strip():
        errs.append("headline is missing")
    if not cv.get("sections"):
        errs.append("no sections")
    for where, text, ids in _lines(cv):
        short = text[:70]
        if not text.strip():
            errs.append(f"empty text in {where}")
            continue
        if not ids:
            errs.append(f"no facts cited ({where}): {short}")
            continue
        if missing := [i for i in ids if i not in facts]:
            errs.append(f"unknown fact {', '.join(missing)}: {short}")
            continue
        if ask := [i for i in ids if facts[i].get("status") == "ask"]:
            errs.append(f"the user has not confirmed {', '.join(ask)}: {short}")
        source = " ".join(f"{facts[i].get('group', '')} {facts[i]['text']}" for i in ids)
        if extra := _nums(text) - _nums(source):
            errs.append(f"number not in the cited facts ({', '.join(sorted(extra))}): {short}")
        for t in profile.get("never_claim") or []:
            if t and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text, 0 if t.isupper() else re.I):
                errs.append(f"the user asked never to claim '{t}': {short}")
        if where.startswith("skill") and text.lower() not in source.lower():
            warns.append(f"skill is worded differently from the fact, check it is the same thing: {short}")
        if where == "bullet" and len(text) > 230:
            warns.append(f"long bullet ({len(text)} characters): {short}")
    known = {str(x).lower() for x in profile.get("languages") or []}
    if cv.get("language") == "en":
        for lang in cv.get("languages") or []:
            if known and str(lang).lower() not in known:
                warns.append(f"language is worded differently from the profile: {lang}")
    if cv.get("languages") and not known:
        errs.append("the profile has no languages, so the CV cannot list any")
    return errs, warns


def _contact(profile: dict) -> list[dict]:
    c, out = profile["contact"], []
    if c.get("city"):
        out.append({"label": c["city"], "url": "", "ltr": not re.search(r"[֐-׿]", c["city"])})
    if c.get("phone"):
        out.append({"label": c["phone"], "url": "", "ltr": True})
    out.append({"label": c["email"], "url": "mailto:" + c["email"], "ltr": True})
    for x in c.get("links") or []:
        if re.match(r"https?://", x.get("url", "")):
            out.append({"label": x.get("label") or x["url"], "url": x["url"], "ltr": True})
    return out


def _flat(cv: dict, profile: dict) -> dict:
    """What the template prints. Name and contact always come from the profile."""
    return {"language": cv["language"], "name": profile["name"], "headline": cv["headline"], "contact": _contact(profile),
            "profile": [x["text"] for x in cv.get("profile") or []],
            "skills": [{"group": g.get("group", ""), "items": [x["text"] for x in g.get("items") or []]}
                       for g in cv.get("skills") or []],
            "sections": [{"title": s.get("title", ""), "items": [
                {"heading": i.get("heading") or "", "sub": i.get("sub") or "", "dates": i.get("dates") or "",
                 "bullets": [b["text"] for b in i.get("bullets") or []]} for i in s.get("items") or []]}
                for s in cv["sections"]],
            "languages": [str(x) for x in cv.get("languages") or []]}


def render(cv: dict, profile: dict) -> tuple[bytes, bytes, int]:
    """(pdf, png of the first page, pages)."""
    import typst
    from pypdf import PdfReader
    limit = profile.get("preferences", {}).get("cv_pages", 1)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        shutil.copy(paths.HERE / "cv.typ", d / "cv.typ")
        (d / "cv.json").write_text(json.dumps(_flat(cv, profile), ensure_ascii=False), encoding="utf-8")
        for size in SIZES:
            args = dict(root=str(d), sys_inputs={"size": size})
            pdf = typst.compile(str(d / "cv.typ"), **args)
            pages = len(PdfReader(io.BytesIO(pdf)).pages)
            if pages <= limit:
                break
        png = typst.compile(str(d / "cv.typ"), format="png", ppi=110.0, **args)
    return pdf, (png[0] if isinstance(png, list) else png), pages


def _safe(name: str) -> str:
    """A folder name that Windows accepts too."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    return re.sub(r"\s+", " ", s).strip(" .")[:70].strip(" .") or "CV"


def build(cv: dict, profile: dict, label: str) -> tuple[Path, list[str]]:
    errs, warns = check(cv, profile)
    if errs:
        raise ValueError("CV not saved, fix these and run again:\n- " + "\n- ".join(errs))
    pdf, png, pages = render(cv, profile)
    limit = profile.get("preferences", {}).get("cv_pages", 1)
    if pages > limit:
        raise ValueError(f"CV not saved: {pages} pages, the limit is {limit}. Remove the least relevant bullets.")
    d = paths.cvs() / _safe(label)
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{_safe(profile['name']).replace(' ', '_')}_CV.pdf"
    try:
        out.write_bytes(pdf)
    except PermissionError as e:
        raise ValueError(f"cannot replace {out.name}, it is open in another program. Close it and run again.") from e
    (paths.work() / "preview.png").write_bytes(png)
    return out, warns
