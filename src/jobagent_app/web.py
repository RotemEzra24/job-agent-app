"""Read public job pages and public company job boards. No login, no form filling, nothing is ever submitted.

Page text is untrusted data. LinkedIn, Indeed and Glassdoor do not allow automated reading, so they are skipped:
the user opens the ad and pastes its text in the app.
"""
from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import re
import socket
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urljoin, urlparse

import httpx

from jobagent_app import __version__, paths
from jobagent_app.store import url_key

AGENT = f"Mozilla/5.0 (compatible; JobAgentApp/{__version__}; personal job search)"
MIN_TEXT, MAX_TEXT, MAX_BYTES = 300, 15_000, 4_000_000
SKIP = ("linkedin.com", "indeed.com", "glassdoor.com", "facebook.com")
AD_WORDS = re.compile(r"requirement|responsibilit|qualificat|experience|you will|what you|skills|salary|full.time|"
                      r"דרישות|ניסיון|תיאור|משרה|תפקיד|יתרון", re.I)
BLOCKED = re.compile(r"just a moment|enable javascript|verify you are human|access denied|checkpoint", re.I)
CLOSED = re.compile(r"no longer (accepting|available|open)|position (has been )?(filled|closed)|job (is )?closed|"
                    r"המשרה (אינה|לא) (פעילה|זמינה|רלוונטית)|המשרה אוישה|המשרה נסגרה", re.I)
BLOCK_TAGS = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol", "section"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK_TAGS:
            self.out.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in BLOCK_TAGS:
            self.out.append("\n")

    def handle_data(self, data):
        self.out.append(data)


def to_text(s) -> str:
    s = str(s or "")
    if "&lt;" in s:
        s = html.unescape(s)
    if "<" not in s:
        return html.unescape(s).strip()
    p = _Text()
    p.feed(s)
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in "".join(p.out).splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# ------------------------------------------------------------------------------------------ safe GET
def public_host(url: str, resolve=socket.getaddrinfo) -> bool:
    """http(s) on a public address only: a link in an ad must never reach this computer or the home network."""
    try:
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            return False
        ips = {r[4][0] for r in resolve(u.hostname, u.port or 443)}
        return bool(ips) and all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in ips)
    except (OSError, ValueError):
        return False


def skipped(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in SKIP)


class Blocked(Exception):
    """The page cannot be read automatically. The message says why."""


def get(url: str, client: httpx.Client | None = None, is_public=public_host, limit: int = MAX_BYTES) -> tuple[str, str]:
    """(final url, body). Every redirect is checked too."""
    own = client is None
    client = client or httpx.Client(timeout=20, headers={"User-Agent": AGENT})
    try:
        for _ in range(6):
            if skipped(url):
                raise Blocked("this site does not allow automated reading, ask the user to paste the ad")
            if not is_public(url):
                raise Blocked("not a public web address")
            with client.stream("GET", url, follow_redirects=False) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                if r.status_code in (404, 410):
                    raise Blocked(f"the page does not exist (HTTP {r.status_code}), the job is probably closed")
                if r.status_code != 200:
                    raise Blocked(f"HTTP {r.status_code}")
                data = b""
                for chunk in r.iter_bytes():
                    data += chunk
                    if len(data) > limit:
                        break
                return url, data.decode(r.encoding or "utf-8", "replace")
        raise Blocked("too many redirects")
    except (httpx.HTTPError, httpx.InvalidURL, LookupError) as e:
        raise Blocked(f"network error: {type(e).__name__}") from e
    finally:
        if own:
            client.close()


def get_json(url: str):
    try:
        return json.loads(get(url, limit=40_000_000)[1])      # a big company's full board
    except json.JSONDecodeError as e:
        raise Blocked("no job list at that address") from e


# ------------------------------------------------------------------------------------------ one ad
def _postings(node):
    if isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            yield node
        for v in node.values():
            yield from _postings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _postings(v)


def _place(p: dict) -> str:
    locs = p.get("jobLocation") or []
    out = []
    for x in locs if isinstance(locs, list) else [locs]:
        a = x.get("address") if isinstance(x, dict) else None
        if isinstance(a, dict):
            c = a.get("addressCountry")
            out.append(", ".join(str(v) for v in (a.get("addressLocality"), c.get("name") if isinstance(c, dict) else c) if v))
    return "; ".join(o for o in out if o)


def extract(page: str) -> dict:
    """{text, title, company, location, posted, closed}. Empty text when the page does not read like an ad."""
    for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            data = json.loads(raw.strip(), strict=False)
        except ValueError:
            continue
        for p in _postings(data):
            text = "\n\n".join(t for t in (to_text(p.get(k)) for k in
                               ("description", "responsibilities", "qualifications", "skills")) if t)
            if len(text) >= MIN_TEXT:
                org = p.get("hiringOrganization")
                until = str(p.get("validThrough") or "")[:10]
                return {"text": text[:MAX_TEXT], "title": to_text(p.get("title")), "location": _place(p),
                        "company": to_text(org.get("name") if isinstance(org, dict) else org),
                        "posted": str(p.get("datePosted") or "")[:10],
                        "closed": bool(re.match(r"\d{4}-\d\d-\d\d$", until)
                                       and until < datetime.now(timezone.utc).date().isoformat())}
    empty = {"text": "", "title": "", "company": "", "location": "", "posted": "", "closed": False}
    if m := re.search(r"POSITION_DATA\s*=\s*(?=\{)", page):
        try:
            d, _ = json.JSONDecoder(strict=False).raw_decode(page[m.end():])
            det = (d.get("custom_fields") or {}).get("details") or []
            text = "\n\n".join(f"{x.get('name', '')}\n{to_text(x.get('value'))}" for x in det if x.get("value"))
            if len(text) >= MIN_TEXT:
                return {**empty, "text": text[:MAX_TEXT], "title": d.get("name") or "", "company": d.get("company_name") or ""}
        except (ValueError, AttributeError):
            pass
    body = re.sub(r"<(script|style|noscript|nav|header|footer|svg)\b.*?</\1>", " ", page, flags=re.S | re.I)
    if m := re.search(r"<main\b.*?</main>", body, re.S | re.I):
        body = m.group(0)
    text = to_text(body)
    t = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    if (len(text) < MIN_TEXT or text.count('"') > len(text) / 60 or BLOCKED.search(text[:600])
            or len({w.lower() for w in AD_WORDS.findall(text)}) < 2):
        return empty
    return {**empty, "text": text[:MAX_TEXT], "title": " ".join(to_text(t.group(1)).split()) if t else "", "closed": bool(CLOSED.search(text))}


def _ad_file(url: str):
    return paths.work() / "ads" / (hashlib.sha256(url_key(url).encode()).hexdigest()[:16] + ".json")


def save_ad(url: str, ad: dict) -> None:
    _ad_file(url).parent.mkdir(parents=True, exist_ok=True)
    _ad_file(url).write_text(json.dumps(ad, ensure_ascii=False), encoding="utf-8")


def saved_ad(url: str) -> dict | None:
    f = _ad_file(url)
    return json.loads(f.read_text(encoding="utf-8")) if url and f.exists() else None


def read_ad(url: str) -> dict:
    ad = saved_ad(url)
    if ad is None:
        ad = extract(get(url)[1])
        if not ad["text"]:
            raise Blocked("no ad text on the page (it may load with JavaScript). Try WebFetch, or another page with the same job")
        save_ad(url, ad)
    return ad


# ------------------------------------------------------------------------------------------ company boards
def _job(title, location, url, posted, text) -> dict:
    return {"title": str(title or "").strip(), "location": str(location or "").strip(), "url": url,
            "posted": str(posted or "")[:10], "text": to_text(text)[:MAX_TEXT]}


def _greenhouse(tok):
    for p in get_json(f"https://boards-api.greenhouse.io/v1/boards/{quote(tok)}/jobs?content=true").get("jobs", []):
        yield _job(p["title"], (p.get("location") or {}).get("name"), p["absolute_url"],
                   p.get("first_published") or p.get("updated_at"), p.get("content"))


def _lever(slug, eu=False):
    for p in get_json(f"https://api.{'eu.' if eu else ''}lever.co/v0/postings/{quote(slug)}?mode=json"):
        c = p.get("categories") or {}
        text = "\n\n".join([p.get("descriptionPlain") or ""] + [f"{x.get('text', '')}\n{to_text(x.get('content'))}"
                                                                for x in p.get("lists") or []] + [p.get("additionalPlain") or ""])
        at = datetime.fromtimestamp(p["createdAt"] / 1000, timezone.utc).date().isoformat() if p.get("createdAt") else ""
        yield _job(p["text"], "; ".join(c.get("allLocations") or [c.get("location") or ""]), p["hostedUrl"], at, text)


def _ashby(name):
    for p in get_json(f"https://api.ashbyhq.com/posting-api/job-board/{quote(name)}").get("jobs", []):
        yield _job(p["title"], p.get("location"), p["jobUrl"], p.get("publishedAt"), p.get("descriptionPlain") or p.get("descriptionHtml"))


def _workable(acc):
    for p in get_json(f"https://apply.workable.com/api/v1/widget/accounts/{quote(acc)}?details=true").get("jobs", []):
        yield _job(p.get("title"), ", ".join(x for x in (p.get("city"), p.get("country")) if x),
                   p.get("url") or p.get("application_url"), p.get("published_on"), p.get("description"))


def _smart(co):
    for p in get_json(f"https://api.smartrecruiters.com/v1/companies/{quote(co)}/postings?limit=100").get("content", []):
        lo = p.get("location") or {}
        yield _job(p["name"], ", ".join(x for x in (lo.get("city"), (lo.get("country") or "").upper()) if x),
                   f"https://jobs.smartrecruiters.com/{quote(co)}/{p['id']}", p.get("releasedDate"), "")


def _comeet(uid, token):
    for p in get_json(f"https://www.comeet.co/careers-api/2.0/company/{uid}/positions?token={token}&details=true"):
        lo = p.get("location") or {}
        text = "\n\n".join(f"{d.get('name', '')}\n{to_text(d.get('value'))}" for d in p.get("details") or [])
        yield _job(p["name"], ", ".join(x for x in (lo.get("city") or lo.get("name"), lo.get("country")) if x),
                   p.get("url_active_page") or p.get("url_comeet_hosted_page"), p.get("time_updated"), text)


def detect(text: str):
    """The job board behind a link or a careers page, as a function that lists its jobs."""
    t = unquote(html.unescape(text)).replace("\\/", "/")
    name = r"([\w.-]+)"
    if m := re.search(rf"greenhouse\.io/(?:embed/job_board(?:/js)?\?for=|v1/boards/)?{name}", t):
        if m.group(1) not in ("embed", "v1"):
            return "greenhouse", lambda: _greenhouse(m.group(1))
    if m := re.search(rf"(?:jobs|api)\.(eu\.)?lever\.co/(?:v0/postings/)?{name}", t):
        return "lever", lambda: _lever(m.group(2), bool(m.group(1)))
    if m := re.search(r"(?:jobs\.ashbyhq\.com|posting-api/job-board)/([\w.% -]+?)(?=[/?\"'#<\s]|$)", t):
        return "ashby", lambda: _ashby(m.group(1))
    if m := re.search(rf"apply\.workable\.com/(?!api/|assets/){name}", t):
        return "workable", lambda: _workable(m.group(1))
    if m := re.search(rf"(?:careers|jobs)\.smartrecruiters\.com/{name}", t):
        return "smartrecruiters", lambda: _smart(m.group(1))
    uid = re.search(r"comeet\.com?/(?:jobs/[\w.-]+/|careers-api/2\.0/company/)([0-9A-F]{1,3}\.[0-9A-F]{3})", t) \
        or re.search(r"[\"']?company[-_]uid[\"']?\s*[:=]\s*[\"']([0-9A-F]{1,3}\.[0-9A-F]{3})", t, re.I)
    tok = re.search(r"[\"']?token[\"']?\s*[:=]\s*[\"']?([0-9A-F]{16,60})\b", t)
    if uid and tok:
        return "comeet", lambda: _comeet(uid.group(1), tok.group(1))
    return None


def board(url: str) -> tuple[str, list[dict]]:
    """Every open job on a company's careers page, when it runs on a known public job board."""
    found = detect(url)
    if not found:
        found = detect(get(url)[1])
    if not found:
        raise Blocked("no known job board behind this page, read the page with WebFetch instead")
    jobs = [j for j in found[1]() if j["title"] and j["url"]]
    for j in jobs:
        if len(j["text"]) >= MIN_TEXT:
            save_ad(j["url"], {"text": j["text"], "title": j["title"], "company": "", "location": j["location"],
                               "posted": j["posted"], "closed": False})
    return found[0], jobs
