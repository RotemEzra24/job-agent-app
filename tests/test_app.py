import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from jobagent_app import app as appmod
from jobagent_app.store import Store


@pytest.fixture
def srv(saved, monkeypatch):
    monkeypatch.setattr(appmod, "PORTS", range(48615, 48625))     # an open app must not get in the way
    a = appmod.App()
    s, url = appmod.start(a)
    yield url
    s.shutdown()
    s.server_close()


def post(url, path, body, origin=True, host=None):
    h = {"Origin": url.rstrip("/")} if origin is True else {"Origin": origin} if origin else {}
    if host:
        h["Host"] = host
    return json.load(urlopen(Request(url + "api/" + path, json.dumps(body).encode(), h)))


def state(url):
    return json.load(urlopen(url + "api/state"))


def test_only_our_page_may_change_things(srv):
    for kw in ({"origin": "https://evil.example"}, {"origin": None}, {"host": "evil.example"}):
        with pytest.raises(HTTPError) as e:
            post(srv, "prefs", {}, **kw)
        assert e.value.code == 403


def test_user_flow(srv):
    post(srv, "add", {"company": "Acme", "title": "Designer", "location": "Haifa", "url": "https://x.com/1"})
    j = state(srv)["jobs"][0]
    with pytest.raises(HTTPError) as e:                       # no ad text: the page asks for it
        post(srv, "ask", {"id": j["id"], "task": "cv"})
    assert json.load(e.value)["error"] == "NEED_AD"
    post(srv, "ad", {"id": j["id"], "ad": "דרישות " * 60})
    assert state(srv)["queue"] == 1
    Store().update(j["id"], score=80, verdict="good")
    assert state(srv)["jobs"][0]["best"] == 1
    post(srv, "applied", {"id": j["id"]})
    s = state(srv)
    assert s["jobs"][0]["status"] == "applied" and s["queue"] == 0 and s["jobs"][0]["best"] is None


def test_facts_and_preferences(srv):
    post(srv, "fact", {"fact": "acme.team", "text": "Trained 3 juniors"})
    post(srv, "prefs", {"roles": "A, B", "locations": "חיפה", "max_years": "3", "never_claim": "X", "cv_language": "he", "cv_pages": "1"})
    p = state(srv)["profile"]
    f = next(x for x in p["facts"] if x["id"] == "acme.team")
    assert (f["text"], f["status"]) == ("Trained 3 juniors", "ok")
    assert p["preferences"]["roles"] == ["A", "B"] and p["preferences"]["max_years"] == 3


def test_bad_actions(srv):
    for path, body in (("__init__", {}), ("link", {"url": "file:///etc/passwd"}), ("open", {"what": "cv", "id": "J0"})):
        with pytest.raises(HTTPError) as e:
            post(srv, path, body)
        assert e.value.code in (400, 404)


def test_second_start_finds_the_first(srv):
    assert appmod.running() == srv
