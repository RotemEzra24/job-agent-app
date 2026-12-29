import copy
import io
import json
import os
import subprocess
import zipfile

import pytest
from conftest import CV, PROFILE
from pypdf import PdfReader

from jobagent_app import cvbuild, paths, profile, tool, web
from jobagent_app.store import Store, url_key


def cv(**kw):
    return {**copy.deepcopy(CV), **kw}


# ---- CV checks
def test_good_cv_passes(saved):
    assert cvbuild.check(CV, saved)[0] == []


@pytest.mark.parametrize("text,facts,msg", [
    ("Led 5 rebrands", ["acme.rebrand"], "number not in the cited facts (5)"),
    ("Something", [], "no facts cited"),
    ("Something", ["nope"], "unknown fact"),
    ("Trained 2 junior designers", ["acme.team"], "not confirmed"),
    ("Edited in Photoshop", ["acme.rebrand"], "never to claim"),
])
def test_bad_lines_are_refused(saved, text, facts, msg):
    c = cv()
    c["sections"][0]["items"][0]["bullets"] = [{"text": text, "facts": facts}]
    assert any(msg in e for e in cvbuild.check(c, saved)[0])


def test_pdf_has_special_characters_and_real_text(saved):
    f, _ = cvbuild.build(cv(), saved, 'Acme / "Best": <Designer>?')
    text = PdfReader(str(f)).pages[0].extract_text()
    assert "C# #1 *bold* $x$ @ref" in text and "dana@example.com" in text
    assert not set('<>:"/\\|?*') & set(f.parent.name)
    assert (paths.work() / "preview.png").read_bytes()[:4] == b"\x89PNG"


def test_hebrew_cv(saved):
    c = cv(language="he", headline="מעצבת גרפית", languages=["עברית", "אנגלית"])
    c["sections"][0]["title"] = "ניסיון"
    f, _ = cvbuild.build(c, saved, "חברה בע״מ - מעצבת")
    assert len(PdfReader(str(f)).pages) == 1


def test_too_long_is_refused(saved):
    c = cv()
    c["sections"][0]["items"][0]["bullets"] *= 90
    with pytest.raises(ValueError, match="pages, the limit is 1"):
        cvbuild.build(c, saved, "x")


# ---- profile and documents
def test_profile_validation(home):
    bad = copy.deepcopy(PROFILE)
    bad["facts"].append(dict(bad["facts"][0]))
    with pytest.raises(ValueError, match="used twice"):
        profile.save(bad)


def test_docx_and_upload(home):
    b = io.BytesIO()
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", f"<w:document {ns}><w:body><w:p><w:r><w:t>שלום</w:t></w:r></w:p></w:body></w:document>")
    f = paths.copy_cv("קורות חיים.docx", b.getvalue())
    assert profile.read_document(f) == "שלום"
    paths.copy_cv("new.txt", "טקסט".encode("cp1255"))
    assert profile.read_document(paths.current_cv()) == "טקסט" and len(list((paths.my_cv() / "old").iterdir())) == 1
    with pytest.raises(ValueError):
        paths.copy_cv("evil.exe", b"x")


# ---- jobs
def test_same_job_is_saved_once_and_choices_survive(home):
    s = Store()
    a, new = s.add({"company": "Acme", "title": "Designer", "location": "Haifa", "url": "https://www.x.com/j/1?utm_source=a"})
    assert new
    s.update(a, status="hidden", notes="mine")
    b, new2 = s.add({"company": "Acme", "title": "Designer", "location": "Haifa", "url": "https://x.com/j/1/", "score": 80, "verdict": "good"})
    assert (b, new2) == (a, False)
    j = s.get(a)
    assert (j["status"], j["notes"], j["score"]) == ("hidden", "mine", 80)
    assert url_key("https://x.com/a?id=2&utm_medium=z") == "x.com/a?id=2"
    with pytest.raises(ValueError):
        s.add({"company": "A", "title": "B", "url": "javascript:alert(1)"})


# ---- web
def test_private_addresses_are_refused():
    fake = lambda ip: (lambda *a: [(0, 0, 0, "", (ip, 443))])  # noqa: E731
    assert not web.public_host("http://router/", fake("192.168.1.1"))
    assert not web.public_host("http://localhost/", fake("127.0.0.1"))
    assert not web.public_host("file:///etc/passwd")
    assert web.public_host("https://example.com", fake("93.184.216.34"))
    with pytest.raises(web.Blocked):
        web.get("https://www.linkedin.com/jobs/view/1")


def test_extract_json_ld():
    d = {"@type": "JobPosting", "title": "Nurse", "description": "<p>" + "Requirements and experience. " * 20 + "</p>",
         "hiringOrganization": {"name": "Clinic"}, "datePosted": "2026-12-01T00:00", "validThrough": "2020-01-01",
         "jobLocation": {"address": {"addressLocality": "Haifa", "addressCountry": "IL"}}}
    r = web.extract(f'<script type="application/ld+json">{json.dumps(d)}</script>')
    assert (r["title"], r["company"], r["location"], r["posted"], r["closed"]) == ("Nurse", "Clinic", "Haifa, IL", "2026-12-01", True)
    assert web.extract("<html><body>Menu</body></html>")["text"] == ""


@pytest.mark.parametrize("url,kind", [
    ("https://boards.greenhouse.io/acme/jobs/1", "greenhouse"), ("https://job-boards.greenhouse.io/acme", "greenhouse"),
    ("https://jobs.lever.co/acme/1", "lever"), ("https://jobs.ashbyhq.com/acme", "ashby"),
    ("https://apply.workable.com/acme/j/1", "workable"), ("https://careers.smartrecruiters.com/Acme", "smartrecruiters")])
def test_detect_boards(url, kind):
    assert web.detect(url)[0] == kind


# ---- the tool, as Claude runs it
def test_tool_flow(saved, capsys, monkeypatch):
    monkeypatch.setattr(web, "read_ad", lambda u: (_ for _ in ()).throw(web.Blocked("x")))
    w = paths.work()
    web.save_ad("https://x.com/1", {"text": "דרישות " * 100, "title": "", "company": "", "location": "", "posted": "2026-12-20", "closed": False})
    (w / "j.json").write_text(json.dumps([
        {"company": "חברה", "title": "מעצבת", "location": "חיפה", "url": "https://x.com/1", "score": 81, "verdict": "good"},
        {"company": "B", "title": "C", "url": "https://x.com/2", "score": 99, "verdict": "good"}]), encoding="utf-8")
    assert tool.main(["add-jobs", "work/j.json"]) == 0
    out = capsys.readouterr().out
    assert "1 new, 0 already known, 1 skipped" in out and out.isascii()
    s = Store()
    jid = s.all()[0]["id"]
    s.ask(jid, "cv")
    (w / "cv.json").write_text(json.dumps(CV), encoding="utf-8")
    assert tool.main(["render", jid, "work/cv.json"]) == 0
    assert s.queue() == [] and s.get(jid)["cv_path"].endswith("Dana_Example_CV.pdf")
    (paths.home() / "secret.json").write_text("{}")
    assert tool.main(["check", "secret.json"]) == 1 and tool.main(["check", "work/../secret.json"]) == 1


def test_launcher_works_on_its_own_folder(saved, tmp_path):
    env = {**os.environ, "JOBAGENT_HOME": str(tmp_path / "other")}
    r = subprocess.run([str(paths.home() / paths.TOOL[2:]), "status"], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "3 facts, 1 waiting" in r.stdout, r.stderr


def test_workspace_files(home):
    s = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))
    assert s["model"] == "opus" and "{{" not in (home / "CLAUDE.md").read_text(encoding="utf-8")
    assert {p.parent.name for p in (home / ".claude/skills").glob("*/SKILL.md")} == {"job-start", "job-search", "job-go", "job-cv"}
