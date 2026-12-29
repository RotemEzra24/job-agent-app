import json
import pytest
from jobagent_app import paths

PROFILE = {
    "name": "Dana Example", "headline": "Graphic Designer",
    "contact": {"email": "dana@example.com", "phone": "+972 50 000 0000", "city": "חיפה",
                "links": [{"label": "Portfolio", "url": "https://example.com/dana"}]},
    "languages": ["עברית (שפת אם)", "אנגלית (טובה)"],
    "facts": [
        {"id": "acme.rebrand", "kind": "job", "group": "Acme, Graphic Designer, Haifa, 2021-2024",
         "text": "Led the rebrand of 3 product lines, 1,200 files", "status": "ok"},
        {"id": "acme.team", "kind": "job", "group": "Acme, Graphic Designer, Haifa, 2021-2024",
         "text": "Trained 2 junior designers", "status": "ask"},
        {"id": "skill.csharp", "kind": "skill", "group": "Tools", "text": "C# #1 *bold* $x$ @ref"}],
    "never_claim": ["Photoshop"], "preferences": {"roles": ["Designer"], "cv_language": "en"}}

CV = {"language": "en", "headline": "Graphic Designer", "headline_facts": ["acme.rebrand"],
      "profile": [{"text": "Designer with packaging work.", "facts": ["acme.rebrand"]}],
      "skills": [{"group": "Tools", "items": [{"text": "C# #1 *bold* $x$ @ref", "facts": ["skill.csharp"]}]}],
      "sections": [{"title": "Experience", "items": [{"heading": "Acme", "sub": "Haifa", "dates": "2021 - 2024",
        "facts": ["acme.rebrand"], "bullets": [{"text": "Led the rebrand of 3 product lines, 1,200 files", "facts": ["acme.rebrand"]}]}]}],
      "languages": ["Hebrew"]}


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "תיקייה עם רווח"           # a user name in Hebrew, with a space
    monkeypatch.setenv("JOBAGENT_HOME", str(h))
    paths.ensure()
    return h


@pytest.fixture
def saved(home):
    from jobagent_app import profile
    return profile.save(json.loads(json.dumps(PROFILE)))
