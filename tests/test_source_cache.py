import csv
import hashlib
import io
import json
import sys
import zipfile
from types import SimpleNamespace

import build
import census_detail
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
        "validated": 2,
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


# Independent synthetic source fixtures with genuine NOMIS category labels.
HISTORY_CARS = {
    "All categories: Car or van availability": 20,
    "No cars or vans in household": 5,
    "1 car or van in household": 6,
    "2 cars or vans in household": 4,
    "3 cars or vans in household": 3,
    "4 or more cars or vans in household": 2,
    "sum of all cars or vans in the area": 32,
}
HISTORY_TENURE_2001 = {
    "All categories: Tenure": 20,
    "Owned outright": 4,
    "Owned with a mortgage or loan": 5,
    "Shared ownership": 1,
    "Rented from council(local authority)": 3,
    "Rented from a housing association/registered social landlord": 2,
    "Rented from a private landlord or letting agency": 4,
    "Other": 1,
}
HISTORY_TENURE_2011 = {
    "All households": 20,
    "Owned": 9,
    "Owned: Owned outright": 4,
    "Owned: Owned with a mortgage or loan": 5,
    "Shared ownership (part owned and part rented)": 1,
    "Social rented": 5,
    "Social rented: Rented from council (Local Authority)": 3,
    "Social rented: Other": 2,
    "Private rented": 4,
    "Private rented: Private landlord or letting agency": 3,
    "Private rented: Other": 1,
    "Living rent free": 1,
}
HISTORY_SOURCES = (
    ("census2001_cars.csv", "CELL_NAME", HISTORY_CARS),
    ("census2001_tenure.csv", "C_TENHUK11_NAME", HISTORY_TENURE_2001),
    ("census2011_cars.csv", "CELL_NAME", HISTORY_CARS),
    ("census2011_tenure.csv", "CELL_NAME", HISTORY_TENURE_2011),
)
HISTORY_LSOA = "E01000001"


def historical_rows(name, field, counts):
    codes = [*fetch.CODES, HISTORY_LSOA] if name.startswith("census2011_") else fetch.CODES
    return [{"GEOGRAPHY_CODE": code, field: label, "OBS_VALUE": str(value)} for code in codes for label, value in counts.items()]


def history_csv(rows, field):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=("GEOGRAPHY_CODE", field, "OBS_VALUE"))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def prepare_historical_cache(cache, monkeypatch, name):
    monkeypatch.setattr(fetch, "SOURCES", {name: ("historical Census", {})})
    (cache / "lsoa_changes.json").write_text(
        json.dumps({"features": [{"attributes": {"LSOA11CD": HISTORY_LSOA, "LSOA21CD": "E01000002"}}]})
    )


@pytest.mark.parametrize("name,field,counts", HISTORY_SOURCES)
@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("defect", ["duplicate", "missing_category", "missing_geography", "zero_base", "negative", "subtotal"])
def test_historical_census_rejects_invalid_source(cache, monkeypatch, name, field, counts, legacy, defect):
    prepare_historical_cache(cache, monkeypatch, name)
    rows = historical_rows(name, field, counts)
    if defect == "duplicate":
        rows.append(rows[1] | {"OBS_VALUE": "0"})
    elif defect == "missing_category":
        del rows[1]
    elif defect == "missing_geography":
        rows = [row for row in rows if row["GEOGRAPHY_CODE"] != rows[-1]["GEOGRAPHY_CODE"]]
    elif defect == "zero_base":
        for row in rows[: len(counts)]:
            row["OBS_VALUE"] = "0"
    elif defect == "negative":
        rows[1]["OBS_VALUE"] = "-1"
    else:
        rows[1]["OBS_VALUE"] = "99"
    body = history_csv(rows, field)
    path, manifest = cache / name, cache / "manifest.json"
    if legacy:
        path.write_bytes(body)
        receipt = {"fetched": "2026-12-31", "validated": 1, **fetch.fingerprint(path)}
        manifest.write_text(json.dumps({name: receipt}))
        monkeypatch.setattr(fetch.requests, "get", lambda *a, **kw: pytest.fail("unexpected network access"))
    else:
        respond(monkeypatch, body)
    with pytest.raises(ValueError, match=name):
        fetch.main()
    if legacy:
        assert path.read_bytes() == body
        assert json.loads(manifest.read_text())[name] == receipt
    else:
        assert not path.exists() and not manifest.exists()


@pytest.mark.parametrize("name,field,counts", HISTORY_SOURCES)
@pytest.mark.parametrize("legacy", [False, True])
def test_complete_historical_census_certifies_source(cache, monkeypatch, name, field, counts, legacy):
    prepare_historical_cache(cache, monkeypatch, name)
    body = history_csv(historical_rows(name, field, counts), field)
    path, manifest = cache / name, cache / "manifest.json"
    if legacy:
        path.write_bytes(body)
        receipt = {"fetched": "2026-12-31", "validated": 1, **fetch.fingerprint(path)}
        manifest.write_text(json.dumps({name: receipt}))
        monkeypatch.setattr(fetch.requests, "get", lambda *a, **kw: pytest.fail("unexpected network access"))
    else:
        respond(monkeypatch, body)
    fetch.main()
    entry = json.loads(manifest.read_text())[name]
    assert path.read_bytes() == body
    assert entry["validated"] == 2
    assert entry["sha256"] == hashlib.sha256(body).hexdigest()
    if legacy:
        assert entry == receipt | {"validated": 2}


@pytest.mark.parametrize("year", [2001, 2011])
@pytest.mark.parametrize("topic", ["cars", "tenure"])
def test_historical_consumer_rejects_duplicate_even_without_fetch(monkeypatch, year, topic):
    table = {name: (field, counts) for name, field, counts in HISTORY_SOURCES}
    city = fetch.CODES[0]
    monkeypatch.setattr(build, "CITY", city)

    def rows(name):
        field, counts = table[name]
        source = historical_rows(name, field, counts)
        if name == f"census{year}_{topic}.csv":
            source.append(source[1] | {"OBS_VALUE": "0"})
        return source

    monkeypatch.setattr(build, "rows", rows)
    with pytest.raises(ValueError, match=f"Duplicate {year} Census cell"):
        census_detail.historical(year)
