"""Verify exact File 7 source rows and area-only display of deprivation domains."""

import csv
import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]
ROOT = Path(__file__).resolve().parent.parent
RECEIPT = json.loads((ROOT / "tests/deprivation-domains-source-audit.json").read_text())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@pytest.mark.parametrize("prefix,borough", [("", "Liverpool"), ("sefton/", "Sefton")])
def test_domain_source_snapshot(prefix, borough):
    source = RECEIPT["source"]
    published = data(prefix + "deprivation-domains")
    assert (published["year"], published["corrected"], published["ranked"]) == (2025, source["edition"], source["national_areas"])
    assert published["source"] == source["url"] and published["sha256"] == source["sha256"]
    rows = published["areas"]
    areas, facts = data(prefix + "core")["areas"], data(prefix + "facts")
    assert set(rows) == {a["c"] for a in areas}
    assert len(rows) == len(areas) == RECEIPT["boroughs"][borough]["count"]
    assert digest(rows) == RECEIPT["boroughs"][borough]["rows_sha256"]
    for area, rank in zip(areas, facts["rank"], strict=True):
        row = rows[area["c"]]
        assert row["overall"] == [rank, area["v"][1]]
        assert [len(r) for r in row["domains"]] == [3, 3, 2, 2, 2, 2, 2]
        for domain in row["domains"]:
            assert 1 <= domain[0] <= 33755 and 1 <= domain[1] <= 10
            if len(domain) == 3:
                assert 0 <= domain[2] <= 1000


def test_independent_raw_file7_recount():
    path = Path(os.environ.get("IMD_FILE7", ROOT / "raw/imd-file7.csv"))
    if not path.exists():
        pytest.skip("Supply corrected official File 7 using IMD_FILE7")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RECEIPT["source"]["sha256"]
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    header, source = rows[0], rows[1:]
    assert len(source) == len({r[0] for r in source}) == 33755
    assert header[0] == "LSOA code (2021)"
    assert header[5].startswith("Index of Multiple Deprivation (IMD) Rank")
    assert header[8].startswith("Income Rank") and header[26].startswith("Living Environment Rank")
    for prefix, lad in (("", "E08000012"), ("sefton/", "E08000014")):
        actual = data(prefix + "deprivation-domains")["areas"]
        expected = {}
        for row in source:
            if row[2] != lad:
                continue
            domains = []
            for start in range(8, 27, 3):
                entry = [int(row[start]), int(row[start + 1])]
                if start in (8, 11):
                    entry.append(int(Decimal(row[start - 1]) * 1000))
                domains.append(entry)
            expected[row[0]] = {"overall": [int(row[5]), int(row[6])], "domains": domains}
        assert actual == expected


@pytest.mark.parametrize(
    "prefix,code,street,rank,income,employment,services",
    [
        ("", "E01006611", "Eton Street", 46, ("1,260", "1", "57.2%"), ("202", "1", "41.3%"), ("28,465", "9")),
        ("", "E01006536", "Caldwell Road", 6622, ("7,970", "3", "33.3%"), ("4,058", "2", "24.3%"), ("32,532", "10")),
        ("sefton/", "E01006920", "Sandbrook Road", 15326, ("15,060", "5", "20.8%"), ("11,121", "4", "15.2%"), ("29,089", "9")),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_domain_table(visit, prefix, code, street, rank, income, employment, services, width):
    page = visit(f"#/{prefix}area/{code}?show=decile", width=width)
    table = page.locator(".deprivation-domains .grid")
    expect(table.locator("tbody tr")).to_have_count(7)
    expect(page.locator(".detail")).to_contain_text(f"National rank {rank:,} of 33,755")
    for name, expected in [("Income", income), ("Employment", employment), ("Barriers to housing and services", services)]:
        row = table.get_by_role("row", name=name, exact=False)
        expect(row.locator("td")).to_have_text(list(expected[:2]))
        if len(expected) == 3:
            expect(row.locator("th")).to_contain_text(expected[2])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.locator(".deprivation-domains")).to_contain_text("same neighbourhood")


def test_domain_data_does_not_load_on_initial_home(visit):
    page = visit("#/")
    assert not page.evaluate("performance.getEntriesByType('resource').some(r => r.name.includes('deprivation-domains.js'))")


def test_missing_domain_asset_leaves_existing_rank(browser, server):
    context = browser.new_context()
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(error))
        page.route("**/deprivation-domains.js", lambda route: route.abort())
        page.goto(server + "#/area/E01006611?show=decile")
        expect(page.locator(".deprivation-domains")).to_contain_text("Domain rankings unavailable")
        expect(page.locator(".detail")).to_contain_text("National rank 46 of 33,755")
        assert not errors
    finally:
        context.close()


def test_domain_asset_edition_mismatch(visit):
    page = visit("#/")
    page.route(
        "**/deprivation-domains.js",
        lambda route: route.fulfill(
            content_type="application/javascript",
            body='OL.data("deprivation-domains",{"year":2025,"ranked":33755,"areas":{"E01006611":{"overall":[999,1],"domains":[]}}});',
        ),
    )
    page.evaluate("location.hash = '#/area/E01006611?show=decile'")
    expect(page.locator(".deprivation-domains")).to_contain_text("Domain rankings unavailable")
    expect(page.locator(".detail")).to_contain_text("National rank 46 of 33,755")


@pytest.mark.parametrize("base", ["disk", "single file"], indirect=True)
def test_domain_table_offline(visit, base):
    page = visit("#/sefton/area/E01006920?show=decile", base=base, width=390)
    expect(page.locator(".deprivation-domains .grid tbody tr")).to_have_count(7)
    expect(page.locator(".deprivation-domains")).to_contain_text("20.8%")
