"""Compare published national deprivation ranks, not only broad bands."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


def deprivation_row(page):
    button = page.get_by_role("button", name=re.compile("^Show all"))
    if button.count():
        button.click()
    return page.locator(".diff tr", has_text="Deprivation")


@pytest.mark.parametrize("width", [320, 375, 1280])
def test_same_band_different_national_ranks(visit, width):
    page = visit("#/compare/E01006611/E01006536?show=decile", width=width)
    cards = page.locator(".charts > div")
    expect(cards.first).to_contain_text("Very high deprivation")
    expect(cards.last).to_contain_text("Very high deprivation")
    expect(cards.first).to_contain_text("National rank 46 of 33,755")
    expect(cards.first).to_contain_text("Decile 1")
    expect(cards.last).to_contain_text("National rank 6,622 of 33,755")
    expect(cards.last).to_contain_text("Decile 2")
    row = deprivation_row(page)
    expect(row).to_contain_text("Rank 46 of 33,755 · Decile 1")
    expect(row).to_contain_text("Rank 6,622 of 33,755 · Decile 2")
    expect(row.locator("td").last).to_have_text("Eton Street area ranks as more deprived")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize(
    "route,areas",
    [
        ("", "E01006667/E01007030"),
        ("sefton/", "E01006667/E01007030"),
        ("sefton/", "E01007030/E01006667"),
    ],
)
def test_cross_borough_rank_uses_own_data(visit, route, areas):
    page = visit(f"#/{route}compare/{areas}?show=decile", width=375)
    charts = page.locator(".charts")
    expect(charts).to_contain_text("National rank 6,759 of 33,755 · Decile 3")
    expect(charts).to_contain_text("National rank 13,439 of 33,755 · Decile 4")
    row = deprivation_row(page)
    expect(row.locator("td").last).to_have_text("Abbeyfield Drive area ranks as more deprived")


def test_same_neighbourhood_and_missing_national_rank(visit):
    page = visit("#/compare/E01006594/E01006594?a=Lynnbank+Road&b=Troutbeck+Road&show=decile")
    expect(deprivation_row(page).locator("td").last).to_have_text("Same national rank")

    page = visit("#/compare/E01006611/E01006536?show=decile")
    page.evaluate("""() => {
        const a = areaIn("E01006611");
        const b = areaIn("E01006536");
        a.at.facts.rank[a.at.core.areas.indexOf(a)] = 1;
        b.at.facts.rank[b.at.core.areas.indexOf(b)] = null;
        compare([a.c, b.c], new URLSearchParams("show=decile"));
    }""")
    cards = page.locator(".charts > div")
    expect(cards.first).to_contain_text("National rank 1 of 33,755")
    expect(cards.last).to_contain_text("Rank unavailable")
    expect(deprivation_row(page).locator("td").last).to_have_text("No comparison")
