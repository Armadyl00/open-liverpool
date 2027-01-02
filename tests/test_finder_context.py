"""Retain filtered area comparison context on narrow screens."""

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


def check_table(page, width, headings):
    match = page.locator(".matches")
    scroll = match.get_by_role("region", name="Filtered area figures")
    expect(match.locator("thead th")).to_have_text(headings)
    for cell in match.locator("thead th, tbody tr:first-child > *").all():
        expect(cell).to_be_visible()
    expect(scroll).to_have_attribute("tabindex", "0")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if width <= 760:
        expect(match.locator(".match-scroll-note")).to_be_visible()
        assert scroll.evaluate("(element) => element.scrollWidth > element.clientWidth")
        scroll.focus()
        expect(scroll).to_be_focused()
        assert scroll.evaluate("(element) => { element.scrollLeft = element.scrollWidth; return element.scrollLeft > 0; }")
    else:
        expect(match.locator(".match-scroll-note")).to_be_hidden()


@pytest.mark.parametrize("prefix", ["", "sefton/"])
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_filter_context_kept_on_screen(visit, prefix, width):
    page = visit(f"#/{prefix}?show=crimeRate&only=price-0", width=width)
    headings = ["Area", "Crimes per 1,000 residents", "Crimes recorded", "Typical home price", "Residents"]
    check_table(page, width, headings)
    page.locator(".finder").get_by_role("button", name="Clear", exact=True).click()
    expect(page.locator(".matches")).to_have_count(0)
    page.locator(".finder summary").click()
    page.locator("input[name=maxprice]").fill("140000")
    page.get_by_role("button", name="Apply limits", exact=True).click()
    headings[3] = "Median sold price"
    check_table(page, width, headings)
    expect(page.locator(".threshold-matches tbody tr:first-child td:nth-child(4) small")).to_contain_text("standard sales")

    page = visit(f"#/{prefix}?show=price&only=old-0", width=width)
    check_table(page, width, ["Area", "Typical home price", "Homes built before 1900"])
