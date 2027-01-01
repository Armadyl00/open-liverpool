"""Claimant Count numerator, denominator, historical counts and export compatibility."""

import csv
import json

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_data import data
from test_site import server, visit  # noqa: F401

# Separate from site data: direct official Nomis NM_162_1 query of 2026-11.
CLAIMANT_NOV26 = {"": (18480, 5.4), "sefton/": (6560, 3.9)}


@pytest.mark.parametrize("prefix", CLAIMANT_NOV26)
@pytest.mark.parametrize("width", [375, 1280])
def test_claimant_scope_and_trend(visit, prefix, width):  # noqa: F811
    city = data(prefix + "facts")["city"]
    if for_site()["claims"] == "November 2026":
        assert (city["claimants"], city["claims"], city["claimsEngland"]) == (*CLAIMANT_NOV26[prefix], 4.0)
    page = visit(f"#/{prefix}", width=width)
    link = page.locator(".index a[href$='?show=claims']")
    expect(link).to_contain_text("per 100 aged 16–64")
    link.click()
    expect(page.locator("main")).to_contain_text(f"{city['claims']:.1f} claimants per 100 residents aged 16–64")
    expect(page.locator("main")).to_contain_text(f"{city['claimants']:,} people were claiming")
    expect(page.locator(".trend .reading:not([hidden])")).to_contain_text(f"{city['claimants']:,} claimants")
    expect(page.locator(".trend")).to_contain_text("From May 2024")
    expect(page.locator(".trend")).to_contain_text("provisional")
    page.locator(".trend summary").click()
    expect(page.locator(".trend thead")).to_contain_text("Claimant Count rate (%)")
    expect(page.locator(".trend thead")).to_contain_text("Claimants")
    for index, (year, rate, count) in enumerate(city["claimYears"]):
        row = page.locator(".trend tbody tr").filter(has=page.get_by_role("rowheader", name=str(year), exact=True))
        expect(row).to_contain_text(f"{rate:.1f}%")
        expect(row).to_contain_text(f"{count:,}")
        page.locator(".trend select").select_option(index=index)
        expect(page.locator(".trend .reading:not([hidden])")).to_contain_text(f"{count:,} claimants")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    ward = data(prefix + "core")["wards"][0]["c"]
    ward_facts = data(prefix + "facts")["wards"][0]
    page = visit(f"#/{prefix}ward/{ward}?show=claims", width=width)
    expect(page.locator(".sentence")).to_contain_text(f"{ward_facts['claimants']:,} people were claiming")
    expect(page.locator(".sentence")).to_contain_text(f"{ward_facts['claims']:.1f} claimants per 100 residents aged 16–64")
    expect(page.get_by_role("columnheader", name="Claimant Count rate (% of 16–64 population)")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix", CLAIMANT_NOV26)
def test_claimant_export_and_sources(visit, prefix):  # noqa: F811
    page = visit(f"#/{prefix}sources", width=375)
    page.get_by_text("Unemployment benefits", exact=True).first.click()
    expect(page.locator("main")).to_contain_text("including claimants aged 65 or over")
    expect(page.locator("main")).to_contain_text("From May 2024")
    with page.expect_download() as got:
        page.get_by_role("button", name="Download the CSV data dictionary (JSON)").click()
    metadata = json.loads(got.value.path().read_text())
    columns = {c["name"]: c for f in metadata["files"] for c in f["columns"]}
    count_col = f"unemployment_claimants_{for_site()['claimsColumns']}"
    rate_col = f"unemployment_claimants_pct_of_16_64_{for_site()['claimsColumns']}"
    assert "all claimant ages" in columns[count_col]["definition"]
    assert "all claimant ages" in columns[rate_col]["definition"]
    assert columns[rate_col]["unit"] == "percent"
    assert "May 2024" in columns[rate_col]["coverage"]
    with page.expect_download() as got:
        page.locator(".csv-wards").click()
    rows = {r["ward_code"]: r for r in csv.DictReader(got.value.path().read_text().splitlines())}
    for ward, facts in zip(data(prefix + "core")["wards"], data(prefix + "facts")["wards"], strict=True):
        row = rows[ward["c"]]
        assert int(row[count_col]) == facts["claimants"]
        assert float(row[rate_col]) == facts["claims"]


@pytest.mark.parametrize("prefix", CLAIMANT_NOV26)
def test_claimant_old_snapshot_and_area_scope(visit, prefix):  # noqa: F811
    page = visit(f"#/{prefix}?show=claims", width=375)
    # An older/incomplete history may carry a rate but not a count. Never show a fabricated zero.
    page.evaluate(
        """() => {
          facts.city.claimYears[0] = facts.city.claimYears[0].slice(0, 2);
          document.querySelector(".trend").outerHTML = CHARTS.claims();
          bindTrends(document.querySelector("main"));
        }"""
    )
    page.locator(".trend summary").click()
    expect(page.locator(".trend tbody tr").last).to_contain_text("Not available")
    page.locator(".trend select").select_option(index=0)
    expect(page.locator(".trend .reading:not([hidden])")).not_to_contain_text("claimants")

    area = data(prefix + "core")["areas"][0]["c"]
    page = visit(f"#/{prefix}area/{area}?show=claims", width=375)
    expect(page.locator('tr[data-key="claims"]')).to_contain_text("% of 16–64 population")
    expect(page.locator('tr[data-key="claims"]')).to_contain_text("ward")
    expect(page.locator(".detail h2").first).to_contain_text("people claiming")
    expect(page.get_by_role("columnheader", name="Claimant Count rate (% of 16–64 population)")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
