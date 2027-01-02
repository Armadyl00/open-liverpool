"""Independent archive revisions, reporting dates and failed refreshes."""

import datetime
import hashlib
import io
import json
import sys
import zipfile
from types import SimpleNamespace

import fetch
import pytest
import releases
import updates


def archive(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return data.getvalue()


@pytest.mark.parametrize("name", releases.TABLES)
def test_next_stock_release_requires_one_correct_table_and_period(name, monkeypatch):
    monkeypatch.setattr(releases, "STOCK", datetime.date(2027, 3, 31))
    table = releases.TABLES[name]
    files = {f"{table}_2026_03_31.csv": "old", "other_2027_03_31.csv": "wrong"}
    target = f"{table}_2027_03_31.csv"
    for folder in (None, "one/", "two/"):
        if folder:
            files[folder + target] = "new"
        with zipfile.ZipFile(io.BytesIO(archive(files))) as z:
            if folder == "one/":
                assert releases.member(z, name) == folder + target
            else:
                with pytest.raises(ValueError, match="Expected one"):
                    releases.member(z, name)


URLS = {name: fetch.SOURCES[name][0] for name in releases.TABLES} | {"patients": fetch.PATIENTS, "workforce": fetch.GPS}
CHECKS = {
    "bands.zip": "Council tax bands",
    "built.zip": "Housing age",
    "patients": "GP registered patients",
    "workforce": "GP workforce",
}


@pytest.mark.parametrize("changed", URLS)
@pytest.mark.parametrize("revision", ["url", "bytes"])
def test_only_corrected_archive_flagged(monkeypatch, changed, revision):
    original = archive({"data.csv": "original"})
    monkeypatch.setattr(releases, "SHA256", dict.fromkeys(URLS, hashlib.sha256(original).hexdigest()))
    monkeypatch.setattr(fetch.requests, "get", lambda *a, **k: SimpleNamespace(status_code=404, ok=False))

    def get(url):
        if url in URLS.values():
            revised = revision == "bytes" and url == URLS[changed]
            return SimpleNamespace(status_code=200, content=archive({"data.csv": "revision"}) if revised else original)
        return SimpleNamespace(text=" ".join(v for k, v in URLS.items() if revision != "url" or k != changed))

    monkeypatch.setattr(fetch, "get", get)
    for name, label in CHECKS.items():
        used, latest = updates.CHECKS[label]()
        assert (used != latest) == (name == changed)


@pytest.mark.parametrize("fault", [None, "patient date", "staff month", "coverage", "duplicate", "digest"])
def test_join_receipts_and_failed_refresh(tmp_path, monkeypatch, fault):
    day = "2026-11-01" if fault == "patient date" else "2026-12-01"
    month = "October" if fault == "staff month" else "November"
    row = f"A,{day},L1 1AA,100\n"
    patients = archive(
        {"gp-reg-pat-prac-all.csv": "CODE,EXTRACT_DATE,POSTCODE,NUMBER_OF_PATIENTS\n" + row * (2 if fault == "duplicate" else 1)}
    )
    header = "PRAC_CODE,PRAC_NAME,TOTAL_GP_EXTG_FTE,GP_SOURCE\n"
    staff = archive(
        {
            f"1 General Practice – {month} 2026 Practice Level - Detailed.csv": header
            + ("B" if fault == "coverage" else "A")
            + ",Example,2,Fully provided\n"
        }
    )
    data = {fetch.PATIENTS: patients, fetch.GPS: staff}
    monkeypatch.setattr(releases, "SHA256", {k: hashlib.sha256(data[URLS[k]]).hexdigest() for k in releases.NHS})
    if fault == "digest":
        data[fetch.GPS] += b"changed"
    monkeypatch.setattr(releases, "COVERAGE", (1, 1, 1))
    monkeypatch.setattr(fetch, "get", lambda url: SimpleNamespace(content=data[url]))
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "SOURCES", {})
    monkeypatch.setattr(fetch, "PARTS", {"gps.csv": (fetch.gps, fetch.GPS)})
    monkeypatch.setattr(sys, "argv", ["fetch.py"])
    path = tmp_path / "gps.csv"
    if fault:
        path.write_bytes(b"previous")
        with pytest.raises(ValueError):
            fetch.gps(path)
        assert path.read_bytes() == b"previous"
        return
    fetch.main()
    assert "A,Example,L1 1AA,100,2,Fully provided" in path.read_text()
    log = json.loads((tmp_path / "manifest.json").read_text())
    fetch.verify_cache(path, log)
    assert log[path.name]["matched"] == 1
    for key, day in releases.NHS.items():
        entry = log[path.name]["inputs"][key]
        assert (entry["period"], entry["url"], entry["sha256"]) == (str(day), URLS[key], releases.SHA256[key])
    del log[path.name]["inputs"]["patients"]
    with pytest.raises(ValueError, match="patients"):
        fetch.verify_cache(path, log)


def test_release_dates_match_public_sources():
    page = updates.read("site/js/pages/sources.js")
    for day in releases.NHS.values():
        assert day.strftime("%-d %B %Y") in page
        assert day.strftime("%-d %B %Y") in updates.read("site/js/measures.js")
    assert f"council-tax-stock-of-properties-{releases.STOCK.year}" in page


@pytest.mark.parametrize("name", releases.TABLES)
def test_stale_stock_cannot_replace_cache(name, tmp_path, monkeypatch):
    path = tmp_path / name
    path.write_bytes(b"previous")
    data = archive({f"{releases.TABLES[name]}_2025_03_31.csv": "old"})
    monkeypatch.setattr(fetch, "get", lambda *a, **k: SimpleNamespace(content=data))
    with pytest.raises(ValueError, match="Expected one"):
        fetch.download(path, URLS[name], {})
    assert path.read_bytes() == b"previous"


def test_workforce_rolls_to_month_end_only_on_publication(monkeypatch):
    data = archive({"table.csv": "original"})
    monkeypatch.setitem(releases.SHA256, "workforce", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(fetch, "get", lambda url: SimpleNamespace(status_code=200, text=fetch.GPS, content=data))

    def next_page(url, **kwargs):
        assert url.endswith(("/31-december-2026", "/31-january-2027"))
        text = "GPWPracticeCSV.122026.zip" if "december" in url else "Announcement"
        return SimpleNamespace(status_code=200, text=text, raise_for_status=lambda: None)

    monkeypatch.setattr(fetch.requests, "get", next_page)
    assert updates.nhs("workforce") == ("2026-11-30", "2026-12-31")
