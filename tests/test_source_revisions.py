"""Version checks must not certify legacy receipts, refresh a cache or move the reporting window."""

import csv
import hashlib
import io
import json
import sys
import zipfile
from contextlib import contextmanager
from types import SimpleNamespace

import fetch
import pytest
import source_revisions


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "PRICE_YEARS", [2013, 2026])
    monkeypatch.setattr(fetch, "SOURCES", {})
    monkeypatch.setattr(fetch, "PARTS", {"sales.csv": (fetch.sales, fetch.PRICES)})
    monkeypatch.setattr(sys, "argv", ["fetch.py"])
    return tmp_path


def sales_row(year, council):
    return (
        f'"id-{year}-{council}","120000","{year}-08-01 00:00","L4 1AA","T","N","F",'
        f'"1","","TEST ROAD","","LIVERPOOL","{council}","MERSEYSIDE","A","A"'
    )


def annual_reply(year, tag='"old"'):
    return SimpleNamespace(
        status_code=200,
        headers={"ETag": tag, "Last-Modified": "Wed, 30 Dec 2026 06:27:37 GMT"},
        iter_lines=lambda **kwargs: [sales_row(year, "LIVERPOOL"), sales_row(year, "SEFTON"), sales_row(year, "WIRRAL")],
    )


def load_receipts(raw):
    return json.loads((raw / "manifest.json").read_text())


@pytest.fixture
def fetched_sales(raw, monkeypatch):
    @contextmanager
    def get(url, **kwargs):
        assert kwargs["headers"] == {"Accept-Encoding": "identity"}
        yield annual_reply(int(url.split("-")[-1].split(".")[0]))

    monkeypatch.setattr(fetch, "get", get)
    fetch.main()
    return raw


def test_actual_annual_get_versions_are_bound_to_saved_filtered_cache(fetched_sales):
    receipt = load_receipts(fetched_sales)["sales.csv"]
    assert receipt["sha256"] == hashlib.sha256((fetched_sales / "sales.csv").read_bytes()).hexdigest()
    assert receipt["bytes"] == (fetched_sales / "sales.csv").stat().st_size
    assert set(receipt["annual_sources"]) == {"2013", "2026"}
    assert receipt["annual_sources"]["2026"] == {
        "url": fetch.PRICES.format(2026),
        "etag": '"old"',
        "last_modified": "Wed, 30 Dec 2026 06:27:37 GMT",
    }
    with (fetched_sales / "sales.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4
    assert {r["council"] for r in rows} == {"Liverpool", "Sefton"}


def unchanged_head(url, **kwargs):
    assert kwargs["headers"]["Accept-Encoding"] == "identity"
    return SimpleNamespace(status_code=200, headers={"ETag": '"old"'}, raise_for_status=lambda: None)


@pytest.mark.parametrize("changed", [False, True])
def test_same_window_annual_version_change_is_detected_without_rewriting(fetched_sales, monkeypatch, changed):
    def head(url, **kwargs):
        response = unchanged_head(url, **kwargs)
        if changed and url == fetch.PRICES.format(2013):
            response.headers["ETag"] = '"new"'
        return response

    monkeypatch.setattr(fetch.requests, "head", head)
    before = {p.name: p.read_bytes() for p in fetched_sales.iterdir()}
    period = fetch.periods.NOW["sales"]
    results = list(source_revisions.annual_sales(load_receipts(fetched_sales)))
    assert results[0][1] == ("review" if changed else "same version")
    assert results[1][1] == "same version"
    assert source_revisions.check() == int(changed)
    assert fetch.periods.NOW["sales"] == period
    assert {p.name: p.read_bytes() for p in fetched_sales.iterdir()} == before


@pytest.mark.parametrize("problem", ["legacy", "missing year", "damaged cache", "missing cache"])
def test_unknown_annual_source_is_never_backfilled_from_current_headers(fetched_sales, monkeypatch, problem):
    log = load_receipts(fetched_sales)
    if problem == "legacy":
        log["sales.csv"].pop("annual_sources")
    elif problem == "missing year":
        del log["sales.csv"]["annual_sources"]["2013"]
    elif problem == "damaged cache":
        (fetched_sales / "sales.csv").write_text("modified")
    else:
        (fetched_sales / "sales.csv").unlink()
    manifest = fetched_sales / "manifest.json"
    manifest.write_text(json.dumps(log))
    before = manifest.read_bytes()
    monkeypatch.setattr(fetch.requests, "head", lambda *a, **kw: pytest.fail("must not fetch new version for missing provenance"))
    assert source_revisions.check() == 1
    assert manifest.read_bytes() == before


@pytest.mark.parametrize("tag", [None, 'W/"weak"', "unquoted"])
def test_missing_or_weak_current_etag_is_unknown(fetched_sales, monkeypatch, tag):
    def head(url, **kwargs):
        response = unchanged_head(url, **kwargs)
        response.headers = {"ETag": tag} if tag is not None else {}
        return response

    monkeypatch.setattr(fetch.requests, "head", head)
    assert all(r[1] == "not checked" for r in source_revisions.annual_sales(load_receipts(fetched_sales)))


def test_http_error_is_not_same_or_revision(fetched_sales, monkeypatch):
    def head(url, **kwargs):
        raise OSError("network down")

    monkeypatch.setattr(fetch.requests, "head", head)
    assert all(r[1] == "not checked" for r in source_revisions.annual_sales(load_receipts(fetched_sales)))


def test_failed_annual_get_leaves_old_cache_and_receipt_untouched(fetched_sales, monkeypatch):
    @contextmanager
    def get(url, **kwargs):
        year = int(url.split("-")[-1].split(".")[0])
        if year == 2026:
            raise OSError("network down")
        yield annual_reply(year, '"new"')

    monkeypatch.setattr(fetch, "get", get)
    before = {p.name: p.read_bytes() for p in fetched_sales.iterdir()}
    with pytest.raises(OSError):
        fetch.sales(fetched_sales / "sales.csv")
    assert {p.name: p.read_bytes() for p in fetched_sales.iterdir()} == before


def fake_workbook(value):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", "<workbook/>")
        z.writestr("xl/worksheets/sheet1.xml", value)
    return buffer.getvalue()


@pytest.mark.parametrize("changed", [False, True])
def test_same_url_workbook_hash_comparison_is_read_only(raw, monkeypatch, changed):
    name = "electricity_bills.xlsx"
    url = "https://official.example/book.xlsx"
    monkeypatch.setattr(fetch, "SOURCES", {name: (url, {})})
    original = fake_workbook("100")
    path = raw / name
    path.write_bytes(original)
    log = {name: {"url": url, "fetched": "2026-12-01", **fetch.fingerprint(path)}}
    manifest = raw / "manifest.json"
    manifest.write_text(json.dumps(log))
    before = manifest.read_bytes()
    monkeypatch.setattr(
        fetch, "get", lambda *a, **kw: SimpleNamespace(status_code=200, content=fake_workbook("200") if changed else original)
    )
    assert source_revisions.energy_bytes(name, log)[1] == ("review" if changed else "same bytes")
    assert path.read_bytes() == original and manifest.read_bytes() == before


def test_invalid_workbook_response_does_not_count_as_changed_bytes(raw, monkeypatch):
    name = "gas_bills.xlsx"
    url = "https://official.example/gas.xlsx"
    monkeypatch.setattr(fetch, "SOURCES", {name: (url, {})})
    path = raw / name
    original = fake_workbook("100")
    path.write_bytes(original)
    log = {name: {"url": url, "fetched": "2026-12-01", **fetch.fingerprint(path)}}
    monkeypatch.setattr(fetch, "get", lambda *a, **kw: SimpleNamespace(status_code=200, content=b"<html>service error</html>"))
    assert list(source_revisions.checked(name, lambda: [source_revisions.energy_bytes(name, log)]))[0][1] == "not checked"
    assert path.read_bytes() == original


def test_no_raw_receipt_stops_without_network(raw, monkeypatch, capsys):
    monkeypatch.setattr(fetch.requests, "head", lambda *a, **kw: pytest.fail("unexpected network access"))
    monkeypatch.setattr(fetch, "get", lambda *a, **kw: pytest.fail("unexpected network access"))
    assert source_revisions.check(energy=True) == 1
    assert "original private cache/receipt required" in capsys.readouterr().out
    assert not list(raw.iterdir())


@pytest.mark.parametrize("tag", [None, 'W/"older"'])
def test_missing_original_validator_is_not_replaced_with_current_version(fetched_sales, monkeypatch, tag):
    log = load_receipts(fetched_sales)
    for receipt in log["sales.csv"]["annual_sources"].values():
        receipt["etag"] = tag
    manifest = fetched_sales / "manifest.json"
    manifest.write_text(json.dumps(log))
    before = manifest.read_bytes()
    monkeypatch.setattr(
        fetch.requests, "head", lambda *a, **kw: pytest.fail("do not stamp a source with missing original version")
    )
    assert source_revisions.check() == 1
    assert manifest.read_bytes() == before


def test_existing_sales_cache_is_not_refreshed_by_new_receipt_code(fetched_sales, monkeypatch):
    before = {p.name: p.read_bytes() for p in fetched_sales.iterdir()}
    monkeypatch.setattr(fetch, "get", lambda *a, **kw: pytest.fail("unexpected refetch"))
    monkeypatch.setattr(fetch.requests, "head", lambda *a, **kw: pytest.fail("unexpected source revision check"))
    fetch.main()
    assert {p.name: p.read_bytes() for p in fetched_sales.iterdir()} == before
