#!/usr/bin/env python3
"""Make sure dash-server's Python can import `anthropic`, and repair it if not.

The Ask-the-data panel runs inside dash-server, with dash-server's interpreter.
That environment is rebuilt from scratch by a starter-kit reinstall or update,
which silently drops `anthropic`; dash-server's dependency cache still records it
as installed, so redeploying the same requirements.txt does not bring it back.
The symptom in the dashboard is:

    Model unavailable -- the anthropic package is not installed ...

Usage:
    python repair_ask_runtime.py            check, and repair if needed
    python repair_ask_runtime.py --check    check only; exit 1 if broken

Exit 0 = Ask can load its package. Exit 1 = it cannot (the fix is printed).
Exit 2 = dash-server's environment was not found (nothing to check).

Repairs only ADD a package: everything already installed is pinned, so nothing
dash-server runs on can be upgraded or downgraded by this script.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SPEC = "anthropic>=0.40"


def server_python() -> Path | None:
    """dash-server's interpreter: $DASH_SERVER_PYTHON, else the kit's venv."""
    override = os.environ.get("DASH_SERVER_PYTHON")
    if override:
        return Path(override) if Path(override).exists() else None
    home = Path(os.environ.get("EXAKIT_HOME")
                or Path.home() / ".exasol-starter-kit")
    venv = home / "dash-server-venv"
    for candidate in (venv / "bin" / "python", venv / "Scripts" / "python.exe"):
        if candidate.exists():
            return candidate
    return None


def _run(python: Path, *args: str, timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run([str(python), *args], capture_output=True, text=True,
                          timeout=timeout)


def _tail(proc: subprocess.CompletedProcess) -> str:
    lines = (proc.stderr or proc.stdout or "").strip().splitlines()
    return lines[-1] if lines else f"exit code {proc.returncode}"


def check(python: Path) -> tuple[bool, str]:
    """(importable, version-or-error)."""
    try:
        proc = _run(python, "-c", "import anthropic; print(anthropic.__version__)",
                    timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if proc.returncode == 0:
        return True, proc.stdout.strip()
    return False, _tail(proc)


def repair(python: Path) -> tuple[bool, str]:
    """Install SPEC into `python` without changing anything already there."""
    try:
        if _run(python, "-m", "pip", "--version", timeout=60).returncode != 0:
            proc = _run(python, "-m", "ensurepip", "--default-pip")
            if proc.returncode != 0:
                return False, f"pip is missing and ensurepip failed: {_tail(proc)}"
        listing = _run(python, "-c",
                       "from importlib import metadata as m\n"
                       "for d in m.distributions():\n"
                       "    n = d.metadata['Name']\n"
                       "    if n and n.lower() != 'anthropic': print(f'{n}=={d.version}')",
                       timeout=60)
        if listing.returncode != 0:
            return False, f"could not list installed packages: {_tail(listing)}"
        fd, constraints = tempfile.mkstemp(prefix="ask-constraints-", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(listing.stdout)
        try:
            proc = _run(python, "-m", "pip", "install", "--quiet",
                        "--disable-pip-version-check", "-c", constraints, SPEC)
        finally:
            os.remove(constraints)
        if proc.returncode != 0:
            return False, f"pip install failed: {_tail(proc)}"
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    return check(python)


def manual_fix(python: Path) -> str:
    return f'"{python}" -m pip install "{SPEC}"   then: exakit stop && exakit start'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true",
                        help="report only; do not install anything")
    args = parser.parse_args()

    python = server_python()
    if python is None:
        print("dash-server's Python environment not found "
              "(set DASH_SERVER_PYTHON, or install dash-server first)")
        return 2
    ok, detail = check(python)
    if ok:
        print(f"OK: anthropic {detail} importable by {python}")
        return 0
    print(f"BROKEN: {python} cannot import anthropic ({detail})")
    if args.check:
        print(f"fix: {sys.executable} {Path(__file__).resolve()}")
        return 1
    print(f"repairing: installing {SPEC} (pinned; nothing else changes) ...")
    ok, detail = repair(python)
    if ok:
        print(f"REPAIRED: anthropic {detail}. Dashboards built by this skill pick it "
              "up on the next question; older ones need: exakit stop && exakit start")
        return 0
    print(f"FAILED: {detail}\nfix by hand: {manual_fix(python)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
