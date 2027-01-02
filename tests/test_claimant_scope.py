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
    expect(link.locator("span")).to_have_text("Benefit claimants")
    expect(link.locator("b")).to_have_text(f"{city['claims']:.1f}%")
    expect(link).not_to_contain_text("per 100 residents aged 16–64")
    link.click()
    expect(page.locator(".headline")).to_contain_text(f"{city['claims']:.1f}% benefit claimants")
    expect(page.locator("main")).to_contain_text(f"{city['claimants']:,} people were claiming")
    expect(page.locator(".trend .reading:not([hidden])")).to_contain_text(f"{city['claimants']:,} claimants")
    expect(page.locator(".trend")).to_contain_text("From May 2024")
    expect(page.locator(".trend")).to_contain_text("provisional")
    page.locator(".trend summary").click()
    expect(page.locator(".trend thead")).to_contain_text("Benefit claimants (%)")
    expect(page.locator(".trend thead")).to_contain_text("Claimants")
    for index, (year, rate, count) in enumerate(city["claimYears"]):
        row = page.locator(".trend tbody tr").filter(has=page.get_by_role("rowheader", name=str(year), exact=True))
        expect(row).to_contain_text(f"{rate:.1f}%")
        expect(row).to_contain_text(f"{count:,}")
        page.locator(".trend select").select_option(index=index)
        expect(page.locator(".trend .reading:not([hidden])")).to_contain_text(f"{count:,} claimants")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("() => [show('claims', 0), show('claims', 0.01), show('claims', null)]") == [
        "0.0%",
        "Under 0.1%",
        "Not available",
    ]

    ward = data(prefix + "core")["wards"][0]["c"]
    ward_facts = data(prefix + "facts")["wards"][0]
    page = visit(f"#/{prefix}ward/{ward}?show=claims", width=width)
    expect(page.locator(".sentence")).to_contain_text(f"{ward_facts['claimants']:,} people were claiming")
    expect(page.locator(".sentence")).to_contain_text(f"{ward_facts['claims']:.1f}% ·")
    expect(page.locator(".sentence")).to_contain_text(f"{city['claims']:.1f}%")
    expect(page.locator(".sentence")).to_contain_text("Not the unemployment rate")
    expect(page.locator(".sentence")).not_to_contain_text("The count covers all claimant ages")
    expect(page.locator(".sentence").get_by_role("link", name="Sources and definitions")).to_have_attribute(
        "href", f"#/{prefix}sources"
    )
    expect(page.get_by_role("columnheader", name="Benefit claimants (%)")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix", CLAIMANT_NOV26)
def test_claimant_export_and_sources(visit, prefix):  # noqa: F811
    page = visit(f"#/{prefix}sources", width=375)
    page.get_by_text("Unemployment benefits", exact=True).first.click()
    expect(page.locator("main")).to_contain_text("including claimants aged 65 or over")
    expect(page.locator("main")).to_contain_text("this is not the percentage of that age group who claim")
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
    expect(page.locator('tr[data-key="claims"]')).to_contain_text("Benefit claimants")
    expect(page.locator('tr[data-key="claims"]')).not_to_contain_text("per 100 residents aged 16–64")
    expect(page.locator('tr[data-key="claims"]')).to_contain_text("ward")
    expect(page.locator(".detail h2").first).to_contain_text("people claiming")
    expect(page.get_by_role("columnheader", name="Benefit claimants (%)")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix", CLAIMANT_NOV26)
def test_claimant_history_csv_actual_borough_counts_and_missingness(visit, prefix):  # noqa: F811
    page = visit(f"#/{prefix}sources", width=375)
    name = "Sefton" if prefix else "Liverpool"
    suffix = "-sefton" if prefix else ""
    button = page.get_by_role("button", name=f"Download {name} Claimant Count history (CSV)")
    expected = data(prefix + "facts")["city"]["claimYears"]
    month, latest = for_site()["claims"].split()

    def download_history():
        with page.expect_download() as got:
            button.click()
        assert got.value.suggested_filename == f"open-liverpool{suffix}-claimant-history.csv"
        payload = got.value.path().read_bytes()
        assert payload.count(b"\r\n") == payload.count(b"\n")
        return list(csv.DictReader(payload.decode("utf-8").splitlines()))

    rows = download_history()
    assert len(rows) == len(expected)
    assert list(rows[0]) == [
        "borough",
        "reference_period",
        "claimant_count_all_ages",
        "claimants_per_100_residents_aged_16_64",
        "period_status",
        "source",
        "licence",
    ]
    for row, (year, rate, count) in zip(rows, expected, strict=True):
        assert row["borough"] == name
        assert row["reference_period"] == f"{month} {year}"
        assert float(row["claimants_per_100_residents_aged_16_64"]) == rate
        assert int(row["claimant_count_all_ages"]) == count
        assert row["period_status"] == ("Provisional" if str(year) == latest else "")
        assert "Office for National Statistics" in row["source"] and "NM_162_1" in row["source"]
        assert row["licence"] == "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"

    # The older two-field record may have a real rate but no actual count. A reported zero is distinct.
    page.evaluate("""() => {
        facts.city.claimYears[0] = facts.city.claimYears[0].slice(0, 2);
        facts.city.claimYears[1][2] = 0;
    }""")
    older = download_history()
    assert older[0]["claimant_count_all_ages"] == ""
    assert float(older[0]["claimants_per_100_residents_aged_16_64"]) == expected[0][1]
    assert older[1]["claimant_count_all_ages"] == "0"
    assert older[2:] == rows[2:]
