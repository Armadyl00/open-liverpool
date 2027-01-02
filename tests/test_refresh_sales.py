"""A staged refresh recomputes all sale-derived fields without touching other datasets."""

import copy
import csv
import datetime
import hashlib
import json
from collections import Counter

import about
import build
import facts
import pytest
import refresh_sales
import sales_provenance


def csv_rows(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(refresh_sales.FIELDS)
        writer.writerows(rows)


def sale_receipt(raw, rows):
    sales = raw / "sales.csv"
    csv_rows(sales, rows)
    counts = Counter(r[-1] for r in rows)
    months = {c: dict(Counter(r[1][:7] for r in rows if r[-1] == c)) for c in counts}
    receipt = {
        "publication_date": "2026-12-30",
        "fetched": "2027-01-01",
        "annual": {
            "2026": {
                "url": refresh_sales.fetch.PRICES.format(2026),
                "etag": '"source"',
                "last_modified": "Wed, 30 Dec 2026 06:27:33 GMT",
                "bytes": 100_000,
                "national_rows": 2000,
                "sha256": "a" * 64,
                "rows_by_borough": dict(counts),
                "months_by_borough": months,
            }
        },
        "sales.csv": {
            "sha256": refresh_sales.digest(sales),
            "bytes": sales.stat().st_size,
            "rows": len(rows),
            "columns": list(refresh_sales.FIELDS),
        },
    }
    (raw / refresh_sales.SOURCE).write_text(json.dumps(receipt))
    return receipt


def test_verify_receipt_and_months(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh_sales.fetch, "PRICE_YEARS", [2026])
    monkeypatch.setattr(refresh_sales.updates, "missing_months", lambda *args: [])
    rows = [[100000, "2026-01-04", "L1 1AA", "F", "A", "N", "1", "1", "ROAD", c] for c in ("Liverpool", "Sefton")]
    receipt = sale_receipt(tmp_path, rows)
    assert refresh_sales.validate(tmp_path) == receipt
    receipt["annual"]["2026"]["months_by_borough"]["Liverpool"] = {"2026-02": 1}
    (tmp_path / refresh_sales.SOURCE).write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="CSV counts differ"):
        refresh_sales.validate(tmp_path)
    receipt = sale_receipt(tmp_path, rows)
    receipt["annual"].clear()
    (tmp_path / refresh_sales.SOURCE).write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="every official annual"):
        refresh_sales.validate(tmp_path)
    sale_receipt(tmp_path, rows)
    (tmp_path / "sales.csv").write_text("different bytes")
    with pytest.raises(ValueError, match="differs from its official source receipt"):
        refresh_sales.validate(tmp_path)
    sale_receipt(tmp_path, rows)
    monkeypatch.setattr(refresh_sales.updates, "missing_months", lambda *args: ["Missing borough-month"])
    with pytest.raises(ValueError, match="Missing borough-month"):
        refresh_sales.validate(tmp_path)


def test_sales_merge_forbids_unrelated_data_and_stale_type_history():
    old = {
        "city": dict.fromkeys(refresh_sales.CITY_FIELDS, 1) | {"bill": 3000, "twice": {}},
        "areas": [dict.fromkeys(refresh_sales.AREA_FIELDS, 1) | {"fuel": 10}],
        "wards": [dict.fromkeys(refresh_sales.WARD_FIELDS, 1) | {"residents": 1000, "twice": {}}],
        "years": [1],
        "rank": [33],
    }
    new = {
        "city": dict.fromkeys(refresh_sales.CITY_FIELDS, 2) | {"twice": {}},
        "areas": [dict.fromkeys(refresh_sales.AREA_FIELDS, 2)],
        "wards": [dict.fromkeys(refresh_sales.WARD_FIELDS, 2) | {"twice": {}}],
        "years": [2],
        "salesPublication": "2026-12-30",
    }
    result = refresh_sales.merge_facts(copy.deepcopy(old), new, type_history=False)
    assert result["city"]["bill"] == 3000 and result["areas"][0]["fuel"] == 10
    assert result["wards"][0]["residents"] == 1000 and result["rank"] == [33]
    assert result["years"] == [2] and result["salesPublication"] == "2026-12-30"
    with pytest.raises(ValueError, match="Unexpected city"):
        refresh_sales.merge_facts(copy.deepcopy(old), new | {"rank": [1]}, type_history=False)
    with pytest.raises(ValueError, match="Unexpected areas"):
        refresh_sales.merge_facts(copy.deepcopy(old), new | {"areas": [new["areas"][0] | {"fuel": 0}]}, type_history=False)
    with pytest.raises(ValueError, match="must be refreshed"):
        refresh_sales.merge_facts(copy.deepcopy(old) | {"yearTypes": {}}, new, type_history=False)


def test_existing_published_geography_and_family_are_preserved(tmp_path, monkeypatch):
    core, old, street = (facts.built(name) for name in ("core", "facts", "onstreet"))
    city = facts.City(sales_only=True)
    pc, (i, w) = next(iter(city.postcodes.items()))
    street_name = next(name for name, areas in city.streets if i in areas)
    city.directory = facts.built("food")
    assert facts.food_street_counts(city) == [row[2] for row in street]
    raw, output = tmp_path / "raw", tmp_path / "snapshot"
    raw.mkdir()
    output.mkdir()
    monkeypatch.setattr(build, "RAW", raw)
    monkeypatch.setattr(facts, "RAW", raw)
    rows = [
        [100000, "2006-03-01", pc, "T", "A", "N", "1", "", street_name, "Liverpool"],
        [150000, "2015-04-01", pc, "T", "A", "N", "1", "", street_name, "Liverpool"],
        [200000, "2024-05-01", pc, "T", "A", "N", "1", "", street_name, "Liverpool"],
        [300000, "2025-04-01", pc, "D", "A", "Y", "2", "", street_name, "Liverpool"],
        [10000, "2025-04-01", pc, "T", "B", "N", "3", "", street_name, "Liverpool"],
    ]
    csv_rows(raw / "sales.csv", rows)
    if 4 in refresh_sales.repeat_lengths(old):
        cpi_cache(raw)
    refresh_sales.borough(raw, output, type_history=True, publication="2026-12-30")

    def unpack(name):
        txt = (output / (name + ".js")).read_text()
        return json.loads(txt[txt.index(",") + 1 : txt.rindex(")")])

    core_after, facts_after, street_after, generated, shared = (unpack(name) for name in refresh_sales.OUTPUTS)
    assert shared["publication"] == "2026-12-30" and shared["schemaVersion"] == 1
    expected = [
        [a["c"] for a in core_after["areas"]],
        facts.built("search")["streets"],
        [[r[0], r[1], *r[3:]] for r in street_after],
    ]
    assert (
        shared["baselineSha256"]
        == hashlib.sha256(json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    )
    assert core_after["citySold"][:2] == [250000, 2]
    assert core_after["areas"][i]["sold"][:2] == [250000, 2]
    assert core_after["wards"][w]["sold"][:2] == [250000, 2]
    assert facts_after["city"]["newBuild"] == [1, 2]
    assert facts_after["areas"][i]["yearTypes"]["T"][2024 - 2013] == [200000, 1]
    assert facts_after["city"]["tax"] == 100 * old["city"]["bill"] / 250000
    assert [row[2] for row in street_after] == [row[2] for row in street]
    assert generated == about.generate(core_after, facts_after)
    for level in ("areas", "wards"):
        for before, after in zip(core[level], core_after[level], strict=True):
            assert {k: v for k, v in before.items() if k != "sold"} == {k: v for k, v in after.items() if k != "sold"}
        allowed = (refresh_sales.AREA_FIELDS | {"yearTypes"}) if level == "areas" else refresh_sales.WARD_FIELDS
        for before, after in zip(old[level], facts_after[level], strict=True):
            assert {k: v for k, v in before.items() if k not in allowed} == {k: v for k, v in after.items() if k not in allowed}
    assert {k: v for k, v in old["city"].items() if k not in refresh_sales.CITY_FIELDS} == {
        k: v for k, v in facts_after["city"].items() if k not in refresh_sales.CITY_FIELDS
    }
    assert facts.built("core") == core and facts.built("facts") == old and facts.built("onstreet") == street


def test_staging_second_borough_failure_leaves_no_output(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    for name in refresh_sales.INPUTS:
        (raw / name).write_text("fixture")
    monkeypatch.setattr(refresh_sales, "validate", lambda _: {})
    cpi_cache(raw)
    calls = []

    def step(*args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("second borough fails")

    monkeypatch.setattr(refresh_sales.subprocess, "run", step)
    output = tmp_path / "output"
    with pytest.raises(RuntimeError, match="second borough"):
        refresh_sales.stage_sales(raw, output, type_history=True)
    assert len(calls) == 2 and not output.exists()


def test_partial_existing_shared_street_baseline_is_rejected(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    for name in refresh_sales.INPUTS:
        (raw / name).write_text("fixture")
    cpi_cache(raw)
    monkeypatch.setattr(refresh_sales, "SHARED_FILES", ("streetshared.js", "missing-shared.js"))
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="Incomplete two-borough shared street baseline"):
        refresh_sales.stage_sales(raw, output, type_history=True)
    assert not output.exists()


def test_full_rebuild_retains_only_proven_publication(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh_sales.fetch, "PRICE_YEARS", [2026])
    rows = [[100000, "2026-01-04", "L1 1AA", "F", "A", "N", "1", "1", "ROAD", c] for c in ("Liverpool", "Sefton")]
    receipt = sale_receipt(tmp_path, rows)
    monkeypatch.setattr(refresh_sales.updates, "missing_months", lambda *args: [])
    assert "fetched" not in receipt["sales.csv"]
    assert refresh_sales.validate(tmp_path) == receipt
    assert sales_provenance.publication(tmp_path) == "2026-12-30"
    # A redundant nested date cannot substitute for the required top-level receipt date.
    receipt["sales.csv"]["fetched"] = receipt.pop("fetched")
    (tmp_path / refresh_sales.SOURCE).write_text(json.dumps(receipt))
    assert sales_provenance.publication(tmp_path) is None
    (tmp_path / refresh_sales.SOURCE).unlink()
    assert sales_provenance.publication(tmp_path) is None
    manifest = {"sales.csv": receipt["sales.csv"] | {"annual_sources": receipt["annual"]}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert sales_provenance.publication(tmp_path) == "2026-12-30"
    # The cache manifest has the inverse schema: per-file retrieval date only.
    fetched = manifest["sales.csv"].pop("fetched")
    manifest["fetched"] = fetched
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert sales_provenance.publication(tmp_path) is None
    manifest["sales.csv"]["fetched"] = fetched
    manifest["sales.csv"]["annual_sources"]["2026"]["etag"] = "invalid"
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert sales_provenance.publication(tmp_path) is None
    receipt = sale_receipt(tmp_path, rows)
    receipt["publication_date"] = "2026-11-30"
    (tmp_path / refresh_sales.SOURCE).write_text(json.dumps(receipt))
    assert sales_provenance.publication(tmp_path) is None


def test_existing_transaction_month_real_prices_cannot_be_downgraded():
    old = {
        "city": dict.fromkeys(refresh_sales.CITY_FIELDS, 1) | {"twice": {"decade": {"all": [50, 2, 0, 12]}}},
        "areas": [dict.fromkeys(refresh_sales.AREA_FIELDS, 1)],
        "wards": [dict.fromkeys(refresh_sales.WARD_FIELDS, 1) | {"twice": {"decade": {"all": [50, 2, 0, 12]}}}],
        "years": [1],
    }
    new = copy.deepcopy(old) | {"salesPublication": "2026-12-30"}
    new["city"]["twice"]["decade"]["all"].pop()
    with pytest.raises(ValueError, match="real repeat-sale"):
        refresh_sales.merge_facts(copy.deepcopy(old), new, type_history=False)


def cpi_cache(raw):
    path = raw / "cpi.json"
    payload = {
        "description": {"cdid": "D7BT", "releaseDate": "2026-12-16T00:00:00.000Z"},
        "months": [
            {"date": datetime.date.fromisoformat(month + "-01").strftime("%Y %b"), "value": "100"}
            for month in refresh_sales.periods.repeat_cpi_months(refresh_sales.periods.NOW["sales"])
        ],
    }
    path.write_text(json.dumps(payload))
    receipt = {"url": refresh_sales.fetch.CPI, "fetched": "2027-01-01", **refresh_sales.fetch.fingerprint(path)}
    (raw / "manifest.json").write_text(json.dumps({"cpi.json": receipt}))
    return payload


def test_sale_refresh_requires_exact_cpi_cache_when_real_figures_already_exist(tmp_path):
    assert refresh_sales.validate_cpi(tmp_path, required=False) is None
    with pytest.raises(ValueError, match="real repeat-sale"):
        refresh_sales.validate_cpi(tmp_path, required=True)
    payload = cpi_cache(tmp_path)
    assert refresh_sales.validate_cpi(tmp_path, required=True)["publication_date"] == "2026-12-16"
    assert sales_provenance.cpi_publication(tmp_path) == "2026-12-16"
    # Changed raw bytes must not pass a stale receipt.
    path = tmp_path / "cpi.json"
    payload["months"].pop()
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="checksum"):
        refresh_sales.validate_cpi(tmp_path, required=True)
    assert sales_provenance.cpi_publication(tmp_path) is None
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    manifest[path.name].update(refresh_sales.fetch.fingerprint(path))
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Missing CPI"):
        refresh_sales.validate_cpi(tmp_path, required=True)
