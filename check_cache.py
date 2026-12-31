"""Reuse complete, successful local pytest runs across checkouts."""

import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET
from contextlib import closing
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory


def fingerprint(options):
    listed = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    files = {Path(os.fsdecode(path)) for path in listed.split(b"\0") if path}
    files.update(p for p in Path("raw").rglob("*") if p.is_file())
    files.add(Path("dist/Open-Liverpool.html"))
    environment = {
        key: value
        for key, value in os.environ.items()
        if key.startswith(("BROWSER", "PLAYWRIGHT_", "PYTEST_", "PYTHON", "LC_", "LD_"))
        or key in {"CI", "DISPLAY", "HOME", "LANG", "SITE_URL", "TZ", "XDG_CACHE_HOME"}
    }
    environment["PATH"] = [str(Path(path).resolve()) for path in os.get_exec_path()]
    settings = (
        options,
        sys.version,
        str(Path(sys.prefix).resolve()),
        tuple(os.uname()),
        sorted((dist.name, dist.version) for dist in distributions()),
        environment,
    )
    digest = hashlib.sha256(json.dumps(settings, sort_keys=True).encode())
    browser_store = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if browser_store == "0":
        import playwright

        browser_root = Path(playwright.__file__).parent / "driver/package/.local-browsers"
    else:
        browser_root = Path(browser_store or Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ms-playwright")
    binaries = {path for path in browser_root.glob("*/*/*") if path.is_file() and path.stat().st_mode & stat.S_IXUSR}
    if environment.get("BROWSER_PATH"):
        binaries.add(Path(environment["BROWSER_PATH"]))
    for path in sorted(binaries):
        info = path.stat()
        digest.update(os.fsencode(path.resolve()) + b"\0")
        digest.update(f"{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}\0".encode())
    for path in sorted(files):
        digest.update(os.fsencode(path) + b"\0")
        if path.is_file():
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
        else:
            digest.update(b"missing")
        digest.update(b"\0")
    return digest.hexdigest()


def database():
    cache_dir = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-liverpool"
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(cache_dir / "checks.sqlite3", timeout=2)
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS passed (fingerprint TEXT PRIMARY KEY, tests TEXT, recorded INTEGER)")
    return db


def pytest_run(*options):
    command = [sys.executable, "-m", "pytest", "-q", "-rs", "--tb=short", *options]
    try:
        key = fingerprint(options)
        with closing(database()) as db, db:
            if os.environ.get("CHECK_FRESH") == "1":
                db.execute("DELETE FROM passed WHERE fingerprint = ?", (key,))
            cached = db.execute(
                "SELECT tests FROM passed WHERE fingerprint = ? AND recorded > unixepoch() - 1209600",
                (key,),
            ).fetchone()
    except (OSError, sqlite3.Error):
        subprocess.run(command, check=True)
        return
    if cached:
        print(f"Reused {len(json.loads(cached[0]))} passing tests for unchanged inputs.", flush=True)
        return
    with TemporaryDirectory() as tmp:
        report = Path(tmp) / "results.xml"
        subprocess.run([*command, "-o", "junit_family=xunit2", "--junitxml", str(report)], check=True)
        try:
            cases = ET.parse(report).findall(".//testcase")
            clean = cases and not any(case.find("skipped") is not None for case in cases)
            if not clean or fingerprint(options) != key:
                return
            tests = [(case.get("classname"), case.get("name")) for case in cases]
            with closing(database()) as db, db:
                db.execute("INSERT OR REPLACE INTO passed VALUES (?, ?, unixepoch())", (key, json.dumps(tests)))
                db.execute("DELETE FROM passed WHERE recorded <= unixepoch() - 1209600")
        except (OSError, ET.ParseError, sqlite3.Error):
            pass
