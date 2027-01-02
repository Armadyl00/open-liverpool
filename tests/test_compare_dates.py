"""Comparison date context stays available without a long chronology on every view."""

import pytest
from periods import for_site
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("width", [375, 1280])
@pytest.mark.parametrize(
    "route,source",
    [
        ("#/compare/E01006653/E01033750?show=nocar&area0=1&area1=1", "#/sources"),
        ("#/sefton/compare/E01006920/E01006936?show=nocar&area0=1&area1=1", "#/sefton/sources"),
    ],
)
def test_comparison_dates_are_available_from_the_concise_note(visit, route, source, width):
    page = visit(route, width=width)
    note = page.locator(".comparison-periods")
    expect(note).to_have_text("Figures use different dates. Sources and dates.")
    link = note.get_by_role("link", name="Sources and dates", exact=True)
    expect(link).to_have_attribute("href", source)
    expect(page.locator(".result")).to_contain_text("This is not statistical significance.")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#show").select_option("price")
    expect(page.locator(".comparison-periods")).to_have_text("Figures use different dates. Sources and dates.")
    expect(page.locator(".charts")).to_contain_text("Surrounding area median")
    period = for_site()["sales"]
    expect(page.locator(".charts")).to_contain_text(period)
    link.click()
    expect(page.get_by_role("heading", name="Sources and limits")).to_be_visible()
    price_source = page.locator(".credits").get_by_role("row", name="Sold prices", exact=False)
    expect(price_source).to_contain_text(f"Current comparison: {period}")
    expect(page.locator(".credits")).to_contain_text("March 2021")
    expect(page.locator(".credits")).to_contain_text("April 2023 to March 2026")
    expect(page.locator(".credits")).to_contain_text("2024")
    expect(page.locator(".credits")).to_contain_text("2019 to 2023")


def test_cross_borough_comparison_links_both_sources_and_keeps_flood_limit(visit):
    page = visit("#/compare/E01006653/E01006920?show=nocar&area0=1&area1=1", width=375)
    note = page.locator(".comparison-periods")
    expect(note).to_contain_text("Figures use different dates.")
    expect(note.get_by_role("link", name="Liverpool sources and dates")).to_have_attribute("href", "#/sources")
    expect(note.get_by_role("link", name="Sefton sources and dates")).to_have_attribute("href", "#/sefton/sources")
    expect(note).to_contain_text("Flood risk can’t be compared between Liverpool and Sefton")
    expect(page.locator("#show option[value=flood]")).to_have_count(0)
    expect(page.locator(".result")).to_contain_text("Liverpool and Sefton. This is not statistical significance.")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
