"""Counts and rates answer different questions; keep both visible."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize(
    "prefix,first,second,first_count,second_count,first_pop,second_pop,first_rate,second_rate",
    [
        ("", "E01034401", "E01006558", 415, 253, 4154, 1355, 100, 187),
        ("sefton/", "E01007009", "E01033797", 807, 563, 2170, 1181, 372, 477),
    ],
)
@pytest.mark.parametrize("width", [390, 1280])
def test_crime_count_and_rate_reverse(
    visit, prefix, first, second, first_count, second_count, first_pop, second_pop, first_rate, second_rate, width
):
    page = visit(f"#/{prefix}area/{first}?show=crimes", width=width)
    expect(page.locator(".figure b")).to_have_text(str(first_count))
    expect(page.locator(".charted")).to_contain_text(f"{first_rate} crimes per 1,000 residents")
    expect(page.locator(".charted")).to_contain_text(f"{first_pop:,} residents in mid-2025")
    page = visit(f"#/{prefix}compare/{first}/{second}?show=crimes", width=width)
    expect(page.locator(".charts > div").first).to_contain_text(str(first_count))
    expect(page.locator(".charts > div").last).to_contain_text(str(second_count))
    expect(page.locator(".charts > div").first).to_contain_text(f"{first_rate} crimes per 1,000 residents")
    expect(page.locator(".charts > div").last).to_contain_text(f"{second_rate} crimes per 1,000 residents")
    page.locator("#show").select_option("crimeRate")
    expect(page.locator(".charts > div").first).to_contain_text(f"{first_pop:,} residents")
    expect(page.locator(".charts > div").last).to_contain_text(f"{second_pop:,} residents")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    row = page.locator(".diff tr", has_text="Crimes per 1,000 residents")
    expect(row).to_contain_text(str(first_rate))
    expect(row).to_contain_text(str(second_rate))
    expect(row.locator("td").last).to_contain_text(f"{second_rate - first_rate} more per 1,000 residents")


@pytest.mark.parametrize(
    "prefix,code,count,pop,rate",
    [
        ("", "E05015279", 1573, 13653, 115),
        ("sefton/", "E05016344", 752, 14749, 51),
    ],
)
def test_ward_crime_rate_uses_same_basis(visit, prefix, code, count, pop, rate):
    page = visit(f"#/{prefix}ward/{code}?show=crimes")
    expect(page.locator(".sentence")).to_contain_text(f"{count:,} crimes mapped to this ward")
    expect(page.locator(".figures")).to_contain_text(f"{pop:,} residents")
    expect(page.locator(".like")).to_contain_text(f"{rate} per 1,000 residents in mid-2025")


def test_unavailable_or_zero_population_is_not_zero_crime_rate(visit):
    page = visit()
    assert page.evaluate("residentCrimeRate({crimes: 100, residents: 0})") is None
    assert page.evaluate("residentCrimeRate({crimes: 100})") is None
    assert page.evaluate("residentCrimeRate({crimes: 0, residents: 100})") == 0


def test_cross_borough_crime_rate_and_missing_population(visit):
    page = visit("#/compare/E01034401/E01007009?show=crimeRate")
    charts = page.locator(".charts > div")
    expect(charts.first).to_contain_text("100")
    expect(charts.first).to_contain_text("415 crimes recorded · 4,154 residents in mid-2025")
    expect(charts.last).to_contain_text("372")
    expect(charts.last).to_contain_text("807 crimes recorded · 2,170 residents in mid-2025")
    # The production data has no missing denominators: simulate one in this isolated page.
    page.evaluate(
        "areaIn('E01034401').x.residents = 0; compare(['E01034401', 'E01007009'], new URLSearchParams('show=crimeRate'))"
    )
    expect(charts.first).to_contain_text("Unavailable")
    expect(charts.first).to_contain_text("415 crimes recorded")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    row = page.locator(".diff tr", has_text="Crimes per 1,000 residents")
    expect(row).to_contain_text("No comparison")
    expect(row).to_contain_text("Unavailable")
