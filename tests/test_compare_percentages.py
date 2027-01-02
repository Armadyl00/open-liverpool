"""The visual length of a proportional measure reflects its actual 0–100 scale."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


def widths(bars):
    return bars.evaluate_all("""els => els.map(el => {
        const track = el.querySelector(".percent-track");
        const ink = track.querySelector("i");
        return 100 * ink.getBoundingClientRect().width / track.getBoundingClientRect().width;
    })""")


def exact_widths(bars, expected):
    # Allow the browser's fractional-pixel layout rounding, not an arbitrary minimum fill.
    assert widths(bars) == pytest.approx(expected, abs=0.15)


@pytest.mark.parametrize("width", [320, 390, 1280])
def test_penny_lane_smithdown_uses_fixed_percentage_scale(visit, width):
    page = visit("#/compare/E01034404/E01006553?a=Penny+Lane&b=Smithdown+Road&show=alone", width=width)
    bars = page.locator(".charts .percent-bar")
    expect(bars.locator("b")).to_have_text(["26%", "23%"])
    expect(bars.locator(".percent-scale")).to_have_text(["0%100%", "0%100%"])
    exact_widths(bars, [26, 23])
    page.get_by_role("button", name=re.compile("^Show all")).click()
    row = page.locator(".diff tr", has_text="People living alone")
    exact_widths(row.locator(".percent-bar"), [26, 23])
    expect(row.locator(".percent-scale")).to_have_text("0%100%")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [390, 1280])
def test_percentage_endpoints_and_missing_are_not_rescaled(visit, width):
    page = visit("#/compare/E01007002/E01033800?show=old", width=width)
    bars = page.locator(".charts .percent-bar")
    expect(bars.first.locator("b")).to_have_text("0.7%")
    assert 0 < widths(bars)[0] < 1

    # Cross-borough area values, not a rate per thousand or a count.
    page = visit("#/compare/E01006525/E01006926?show=btl", width=width)
    bars = page.locator(".charts .percent-bar")
    expect(bars.locator("b")).to_have_text(["0%", "0%"])
    exact_widths(bars, [0, 0])

    page = visit("#/compare/E01034397/E01033800?show=giga", width=width)
    bars = page.locator(".charts .percent-bar")
    expect(bars.locator("b")).to_have_text(["100%", "100%"])
    exact_widths(bars, [100, 100])
    page.locator("#show").select_option("crimeRate")
    expect(page.locator(".charts .percent-bar")).to_have_count(0)
    expect(page.locator(".charts .bar")).to_have_count(2)
    page.locator("#show").select_option("price")
    expect(page.locator(".charts .percent-bar")).to_have_count(0)

    page = visit("#/compare/E01006537/E01007002?show=old", width=width)
    cards = page.locator(".charts > div")
    expect(cards.first).to_contain_text("Suppressed")
    expect(cards.first.locator(".percent-track")).to_have_count(0)
    expect(cards.last.locator(".percent-bar b")).to_have_text("0.7%")
    exact_widths(cards.last.locator(".percent-bar"), [1000 * 0.0007352941176470589])
