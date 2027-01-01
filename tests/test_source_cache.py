import hashlib
import io
import json
import sys
import zipfile
from types import SimpleNamespace

import fetch
import pytest


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "PARTS", {})
    monkeypatch.setattr(fetch, "SOURCES", {"fuel.xlsx": ("https://example.org/fuel.xlsx", {})})
    monkeypatch.setattr(sys, "argv", ["fetch.py"])
    return tmp_path


def respond(monkeypatch, body):
    reply = SimpleNamespace(status_code=200, content=body, raise_for_status=lambda: None)
    monkeypatch.setattr(fetch.requests, "get", lambda *args, **kwargs: reply)


@pytest.mark.parametrize("body", [b"<html>mirror error</html>", b"PK truncated", b""])
def test_bad_workbook_never_enters_cache(cache, monkeypatch, body):
    respond(monkeypatch, body)
    with pytest.raises(ValueError, match="fuel.xlsx"):
        fetch.main()
    assert not (cache / "fuel.xlsx").exists()
    assert not (cache / "manifest.json").exists()


def test_reuse_and_detect_damage(cache, monkeypatch):
    path = cache / "fuel.xlsx"
    path.write_bytes(b"verified")
    entry = {
        "fetched": "2026-01-01",
        "validated": True,
        "url": "https://example.org/fuel.xlsx",
        "bytes": 8,
        "sha256": hashlib.sha256(b"verified").hexdigest(),
    }
    manifest = cache / "manifest.json"
    manifest.write_text(json.dumps({path.name: entry}))
    monkeypatch.setattr(fetch.requests, "get", lambda *a, **kw: pytest.fail("unexpected network access"))
    fetch.main()
    assert json.loads(manifest.read_text())[path.name] == entry
    path.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="fuel.xlsx"):
        fetch.main()
    assert json.loads(manifest.read_text())[path.name] == entry


def test_untracked_cache_has_no_retrieval_date(cache):
    (cache / "fuel.xlsx").write_bytes(b"unknown")
    with pytest.raises(ValueError, match="manifest"):
        fetch.main()
    assert not (cache / "manifest.json").exists()


def test_http_error_cannot_replace_previous_download(cache, monkeypatch):
    path = cache / "fuel.xlsx"
    path.write_bytes(b"last verified copy")
    respond(monkeypatch, b"<html>try later</html>")
    with pytest.raises(ValueError, match="fuel.xlsx"):
        fetch.download(path, "https://example.org/fuel.xlsx", {})
    assert path.read_bytes() == b"last verified copy"


def test_legacy_hash_does_not_certify_html(cache):
    path = cache / "fuel.xlsx"
    path.write_bytes(b"<html>service unavailable</html>")
    manifest = cache / "manifest.json"
    manifest.write_text(json.dumps({path.name: {"fetched": "2026-01-01", **fetch.fingerprint(path)}}))
    with pytest.raises(ValueError, match="fuel.xlsx"):
        fetch.main()
    assert "validated" not in json.loads(manifest.read_text())[path.name]


def test_failed_later_download_keeps_first_receipt(cache, monkeypatch):
    monkeypatch.setattr(fetch, "SOURCES", {"gambling.csv": ("register", {}), "fuel.xlsx": ("fuel", {})})
    respond(monkeypatch, b"Premises Activity,Postcode\nBetting,L1\n")
    with pytest.raises(ValueError, match="fuel.xlsx"):
        fetch.main()
    entry = json.loads((cache / "manifest.json").read_text())["gambling.csv"]
    assert entry["sha256"] == hashlib.sha256((cache / "gambling.csv").read_bytes()).hexdigest()
    assert entry["validated"] and entry["fetched"]
    assert not (cache / "fuel.xlsx").exists()


def test_modified_derived_cache_fails_before_reuse(cache, monkeypatch):
    monkeypatch.setattr(fetch, "SOURCES", {})
    monkeypatch.setattr(fetch, "PARTS", {"sales.csv": (fetch.sales, "prices")})
    path = cache / "sales.csv"
    path.write_bytes(b"original")
    (cache / "manifest.json").write_text(json.dumps({path.name: {"fetched": "2026-01-01", **fetch.fingerprint(path)}}))
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="sales.csv"):
        fetch.main()


WARD_CENSUS = ("ts003", "ts007a", "ts021", "ts030", "ts037", "ts038", "ts039")


def census_archive(table, levels):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for level in levels:
            archive.writestr(f"census2021-{table}-{level}.csv", "geography code,Count\nE00000000,1\n")
    return out.getvalue()


@pytest.mark.parametrize("table", WARD_CENSUS)
@pytest.mark.parametrize("legacy", [False, True])
def test_ward_census_archive_rejects_missing_oa(cache, monkeypatch, table, legacy):
    path = cache / f"{table}.zip"
    manifest = cache / "manifest.json"
    monkeypatch.setattr(fetch, "SOURCES", {path.name: ("census", {})})
    body = census_archive(table, ("lsoa", "ltla"))
    if legacy:
        path.write_bytes(body)
        receipt = {"fetched": "2026-12-31", "validated": True, **fetch.fingerprint(path)}
        manifest.write_text(json.dumps({path.name: receipt}))
        monkeypatch.setattr(fetch.requests, "get", lambda *args, **kwargs: pytest.fail("unexpected network access"))
    else:
        respond(monkeypatch, body)
    with pytest.raises(ValueError, match=f"{table}.*oa.csv"):
        fetch.main()
    if legacy:
        assert json.loads(manifest.read_text())[path.name] == receipt
        assert path.read_bytes() == body
    else:
        assert not path.exists() and not manifest.exists()


@pytest.mark.parametrize("table,levels", [("ts003", ("oa", "lsoa", "ltla")), ("ts024", ("ltla",)), ("ts037asp", ("ltla",))])
def test_complete_census_archive_upgrades_legacy_receipt(cache, monkeypatch, table, levels):
    path = cache / f"{table}.zip"
    manifest = cache / "manifest.json"
    monkeypatch.setattr(fetch, "SOURCES", {path.name: ("census", {})})
    path.write_bytes(census_archive(table, levels))
    receipt = {"fetched": "2026-12-31", "validated": True, **fetch.fingerprint(path)}
    manifest.write_text(json.dumps({path.name: receipt}))
    monkeypatch.setattr(fetch.requests, "get", lambda *args, **kwargs: pytest.fail("unexpected network access"))
    fetch.main()
    assert json.loads(manifest.read_text())[path.name] == receipt | {"validated": 2}
