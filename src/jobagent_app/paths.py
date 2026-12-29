"""Where things live. The program is installed once; everything personal stays in one folder in the user's home."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from jobagent_app import __version__

HERE = Path(__file__).resolve().parent
WINDOWS = sys.platform == "win32"
TOOL = "./jobtool.cmd" if WINDOWS else "./jobtool"


def home() -> Path:
    """The agent folder: opened in Claude, read by the app."""
    return Path(os.environ.get("JOBAGENT_HOME") or Path.home() / "JobAgent")


def work() -> Path:
    return home() / "work"


def cvs() -> Path:
    return home() / "CVs"


def my_cv() -> Path:
    return home() / "my_cv"


def _launcher() -> str:
    """The script Claude runs. It always works on the folder it sits in, whatever the computer's settings are."""
    frozen = getattr(sys, "frozen", False)
    exe = str(Path(sys.executable).with_name("jobtool" + (".exe" if WINDOWS else ""))) if frozen else sys.executable
    args = "" if frozen else " -m jobagent_app.tool"
    if not WINDOWS:
        return f'#!/bin/sh\nJOBAGENT_HOME="$(cd "$(dirname "$0")" && pwd)" exec "{exe}"{args} "$@"\n'
    local = os.environ.get("LOCALAPPDATA", "")
    if local and exe.lower().startswith(local.lower()):      # ASCII only: a Hebrew user name would break a .cmd file
        exe = "%LOCALAPPDATA%" + exe[len(local):]
    return f'@echo off\r\nsetlocal\r\nset "JOBAGENT_HOME=%~dp0."\r\n"{exe}"{args} %*\r\n'


def ensure() -> Path:
    """Create the agent folder, and refresh the files that belong to the program. Personal files are never touched."""
    h = home()
    for d in (h, work(), work() / "ads", cvs(), my_cv(), h / ".claude" / "skills"):
        d.mkdir(parents=True, exist_ok=True)
    src = HERE / "workspace"
    fill = lambda p: p.read_text(encoding="utf-8").replace("{{TOOL}}", TOOL)  # noqa: E731
    (h / "CLAUDE.md").write_text(fill(src / "CLAUDE.md"), encoding="utf-8")
    for f in (src / "skills").glob("*.md"):
        d = h / ".claude" / "skills" / f.stem
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(fill(f), encoding="utf-8")
    t = TOOL[2:]
    allow = [f"Bash(./{t} *)", f"PowerShell(./{t} *)", f"PowerShell(.\\{t} *)", "WebSearch", "WebFetch",
             "Edit(/work/**)"]
    (h / ".claude" / "settings.json").write_text(json.dumps(
        {"model": "opus", "effortLevel": "high", "permissions": {"allow": allow}}, indent=2), encoding="utf-8")
    launcher = h / t
    launcher.write_bytes(_launcher().encode("ascii" if WINDOWS else "utf-8"))
    if not WINDOWS:
        launcher.chmod(0o755)
    (work() / "version.txt").write_text(__version__, encoding="utf-8")
    return h


def copy_cv(name: str, data: bytes) -> Path:
    """Keep one source CV. An older one is moved aside, not deleted."""
    ext = Path(name).suffix.lower()
    if ext not in (".pdf", ".docx", ".txt"):
        raise ValueError("אפשר להעלות PDF, DOCX או TXT")
    d = my_cv()
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("cv.*"):
        (d / "old").mkdir(exist_ok=True)
        n = len(list((d / "old").iterdir())) + 1
        shutil.move(str(old), str(d / "old" / f"{n}{old.suffix}"))
    out = d / f"cv{ext}"
    out.write_bytes(data)
    return out


def current_cv() -> Path | None:
    return next((p for p in sorted(my_cv().glob("cv.*"))), None)
