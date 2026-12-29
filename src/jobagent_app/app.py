"""The desktop app: a local page in its own window. It shows what Claude found and takes the user's decisions.

It has no AI inside and sends nothing anywhere. The server listens on 127.0.0.1 only and accepts requests only from its
own page. Claude works in the same folder through jobtool.
"""
from __future__ import annotations

import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import urlopen

from jobagent_app import __version__, paths, profile
from jobagent_app.store import Store, now

log = logging.getLogger("jobagent")
HOST, PORTS = "127.0.0.1", range(47615, 47625)
PAGE = Path(__file__).with_name("page.html")
MAX_BODY = 12_000_000
IDLE_SECONDS = 300                       # browser fallback only: quit when no page has asked for anything
BEST_COUNT, BEST_MIN = 10, 50
FOLLOW_UP = (7, 21)                      # days after applying when a polite reminder makes sense


def days_since(iso: str | None) -> int | None:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return None
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return max(0, (datetime.now(timezone.utc) - d).days)


def rank(j: dict) -> int | None:
    """Order for "send first": the score, minus a little for old ads. None = does not belong there."""
    if j["status"] != "open" or j["closed"] or j["score"] is None or j["verdict"] in ("gap", ""):
        return None
    age = days_since(j["posted"]) or 0
    r = j["score"] - min(max(0, age - 7) // 2, 20)
    return r if r >= BEST_MIN and age <= 60 else None


class App:
    def __init__(self):
        paths.ensure()
        self.store = Store()
        self.last_seen = time.monotonic()

    def state(self) -> dict:
        jobs, queue = self.store.all(), self.store.queue()
        asked: dict[str, list[str]] = {}
        for q in queue:
            asked.setdefault(q["job_id"], []).append(q["task"])
        best = sorted((j for j in jobs if rank(j) is not None), key=rank, reverse=True)[:BEST_COUNT]
        order = {j["id"]: i for i, j in enumerate(best, 1)}
        rows = []
        for j in jobs:
            applied = days_since(j["applied_at"])
            has_cv = bool(j["cv_path"]) and Path(j["cv_path"]).exists()
            rows.append({**{k: j[k] for k in ("id", "company", "title", "location", "url", "posted", "score", "verdict", "summary",
                                              "reasons", "gaps", "status", "outcome", "notes", "closed", "cv_warnings")},
                         "found_days": days_since(j["found"]), "has_ad": len(j["ad"]) >= 200, "has_cv": has_cv,
                         "best": order.get(j["id"]), "asked": asked.get(j["id"], []), "applied_days": applied,
                         "follow_up": j["status"] == "applied" and not j["outcome"] and applied is not None
                         and FOLLOW_UP[0] <= applied <= FOLLOW_UP[1]})
        p, cv = profile.load(), paths.current_cv()
        last = paths.work() / "last_search.txt"
        general = next(iter((paths.cvs() / "General").glob("*.pdf")), None)
        return {"version": __version__, "folder": str(paths.home()), "cv": cv.name if cv else "", "profile": p, "jobs": rows,
                "queue": len(queue), "general": bool(general),
                "search_days": days_since(last.read_text(encoding="utf-8")) if last.exists() else None}

    # ---- actions: each returns the message shown to the user
    def act(self, name: str, b: dict) -> str:
        fn = getattr(self, "do_" + name, None) if re.fullmatch(r"[a-z_]+", name) else None
        if fn is None:
            raise ValueError("פעולה לא מוכרת")
        return fn(b)

    def do_ask(self, b) -> str:
        j = self.store.get(b["id"])
        if len(j["ad"]) < 200:
            raise ValueError("NEED_AD")
        self.store.ask(j["id"], b["task"])
        return "נוסף לרשימה של Claude"

    def do_unask(self, b) -> str:
        for t in ("cv", "check"):
            self.store.done(b["id"], t)
        return "הבקשה בוטלה"

    def do_ad(self, b) -> str:
        text = str(b.get("ad", "")).strip()
        if len(text) < 200:
            raise ValueError("הטקסט קצר מדי. העתיקו את כל המודעה, כולל הדרישות")
        self.store.update(b["id"], ad=text[:15000])
        self.store.ask(b["id"], "check")
        return "המודעה נשמרה, ו-Claude יבדוק את ההתאמה"

    def do_add(self, b) -> str:
        jid, new = self.store.add({k: b.get(k, "") for k in ("company", "title", "location", "url")})
        if ad := str(b.get("ad", "")).strip():
            self.do_ad({"id": jid, "ad": ad})
        return "המשרה נוספה" if new else "המשרה כבר נמצאת ברשימה"

    def do_applied(self, b) -> str:
        self.store.update(b["id"], status="applied", applied_at=now())
        self.do_unask(b)
        return "סומן שהגשתם. בהצלחה!"

    def do_reopen(self, b) -> str:
        self.store.update(b["id"], status="open", applied_at=None, outcome="")
        return "המשרה חזרה לרשימה"

    def do_hide(self, b) -> str:
        self.store.update(b["id"], status="hidden")
        self.do_unask(b)
        return "המשרה הוסתרה"

    def do_outcome(self, b) -> str:
        self.store.update(b["id"], outcome=b.get("outcome", ""))
        return "נשמר"

    def do_notes(self, b) -> str:
        self.store.update(b["id"], notes=str(b.get("notes", ""))[:4000])
        return "ההערה נשמרה"

    def _profile(self) -> dict:
        p = profile.load()
        if p is None:
            raise ValueError("עדיין אין פרופיל")
        return p

    def do_fact(self, b) -> str:
        """Confirm, correct or remove one fact."""
        p = self._profile()
        f = next((x for x in p["facts"] if x["id"] == b["fact"]), None)
        if f is None:
            raise ValueError("הפרט לא נמצא")
        if b.get("remove"):
            p["facts"].remove(f)
        else:
            f["text"], f["status"] = str(b.get("text", f["text"])).strip(), "ok"
        profile.save(p)
        return "נשמר"

    def do_prefs(self, b) -> str:
        p = self._profile()
        lst = lambda k: [x.strip() for x in str(b.get(k, "")).replace("\n", ",").split(",") if x.strip()]  # noqa: E731
        years = str(b.get("max_years", "")).strip()
        if years and not years.isdigit():
            raise ValueError("שנות ניסיון: מספר בלבד")
        p["preferences"].update({k: lst(k) for k in ("roles", "locations", "companies", "exclude_companies", "exclude_words")},
                                max_years=int(years) if years else None, remote=b.get("remote", "ok"),
                                cv_language=b.get("cv_language", "en"), cv_pages=int(b.get("cv_pages", 1)),
                                notes=str(b.get("notes", ""))[:2000])
        p["never_claim"] = lst("never_claim")
        profile.save(p)
        return "ההעדפות נשמרו"

    def do_open(self, b) -> str:
        what = b.get("what")
        if what == "cv":
            target = Path(self.store.get(b["id"])["cv_path"])
        elif what == "cv_folder":
            target = Path(self.store.get(b["id"])["cv_path"]).parent
        elif what == "general":
            target = next(iter((paths.cvs() / "General").glob("*.pdf")), None)
        elif what == "folder":
            target = paths.home()
        else:
            raise ValueError("לא ידוע מה לפתוח")
        if not target or not str(target) or not target.exists() or paths.home().resolve() not in (target.resolve(), *target.resolve().parents):
            raise ValueError("הקובץ לא נמצא")
        open_path(target)
        return ""

    def do_link(self, b) -> str:
        url = str(b.get("url", ""))
        if urlparse(url).scheme not in ("http", "https"):
            raise ValueError("קישור לא תקין")
        webbrowser.open(url)
        return ""


def open_path(p: Path) -> None:
    if paths.WINDOWS:
        os.startfile(str(p))  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)])


def make_handler(app: App, port: int):
    ours = {f"{HOST}:{port}", f"localhost:{port}"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") not in ours:
                return self._send(403, {"error": "forbidden"})
            if self.path == "/ping":
                return self._send(200, {"app": "jobagent"})
            app.last_seen = time.monotonic()
            if self.path == "/":
                return self._send(200, PAGE.read_bytes(), "text/html")
            if self.path == "/api/state":
                try:
                    return self._send(200, app.state())
                except Exception as e:  # noqa: BLE001
                    log.exception("state failed")
                    return self._send(500, {"error": str(e)})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            # an Origin from another site, or none at all, is refused: only this page may change anything
            if self.headers.get("Host") not in ours or self.headers.get("Origin") not in {f"http://{h}" for h in ours}:
                return self._send(403, {"error": "forbidden"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    raise ValueError("הקובץ גדול מדי (עד 12MB)")
                raw = self.rfile.read(n)
                if self.path == "/api/upload":
                    f = paths.copy_cv(unquote(self.headers.get("X-Name", "")), raw)
                    return self._send(200, {"message": f"קורות החיים נשמרו ({f.suffix[1:].upper()})"})
                self._send(200, {"message": app.act(self.path.removeprefix("/api/"), json.loads(raw or b"{}"))})
            except (ValueError, KeyError) as e:
                self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                log.exception("request failed")
                self._send(500, {"error": f"{type(e).__name__}: {e}"})
    return H


def running() -> str | None:
    """Address of an app that is already open."""
    for port in PORTS:
        try:
            with socket.create_connection((HOST, port), timeout=0.2):
                pass
            with urlopen(f"http://{HOST}:{port}/ping", timeout=1) as r:
                if json.load(r).get("app") == "jobagent":
                    return f"http://{HOST}:{port}/"
        except (OSError, ValueError):
            continue
    return None


class Server(ThreadingHTTPServer):
    allow_reuse_address = not paths.WINDOWS    # on Windows it would let two programs share the port


def start(app: App) -> tuple[ThreadingHTTPServer, str]:
    for port in PORTS:
        try:
            srv = Server((HOST, port), make_handler(app, port))
        except OSError:
            continue
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, f"http://{HOST}:{port}/"
    raise OSError("no free port")


def has_webview() -> bool:
    """Windows shows the window with the Edge WebView2 runtime. Without it pywebview would use Internet Explorer."""
    if not paths.WINDOWS:
        return True
    import winreg
    key = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, base in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
                       (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(root, f"{base}\\{key}") as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def open_window(url: str) -> bool:
    """Blocks until the window is closed. False: could not open one, use the browser."""
    if not has_webview():
        return False
    try:
        import webview
        webview.create_window("Job Agent", url, width=1000, height=680, min_size=(800, 560),
                              maximized=True, text_select=True)          # fills any screen, a small laptop too
        webview.start(private_mode=False, storage_path=str(paths.work() / "window"))
        return True
    except Exception:  # noqa: BLE001
        log.exception("window failed")
        return False


def main() -> None:
    paths.ensure()
    logging.basicConfig(filename=str(paths.work() / "app.log"), level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    if url := running():
        if not open_window(url):
            webbrowser.open(url)
        return
    app = App()
    srv, url = start(app)
    log.info("started %s %s", __version__, url)
    if "--serve" in sys.argv:                    # tests: no window
        print(url, flush=True)
        threading.Event().wait()
    if not open_window(url):
        webbrowser.open(url)
        while time.monotonic() - app.last_seen < IDLE_SECONDS:
            time.sleep(5)
    srv.shutdown()


if __name__ == "__main__":
    main()
