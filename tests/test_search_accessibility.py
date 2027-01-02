"""Keep keyboard and assistive-technology search selection in agreement."""

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site", "test_pages"]


@pytest.mark.parametrize("route", ["web", "hash"])
def test_editing_query_clears_active_result_before_enter(browser, web, server, route):
    page = browser.new_page()
    try:
        page.goto(web if route == "web" else server + "#/")
        field = page.get_by_role("combobox", name="Street or postcode")
        field.fill("Smithdown")
        options = page.get_by_role("option")
        expect(options.first).to_contain_text("Smithdown Ward in Liverpool")
        field.press("ArrowDown")
        field.press("ArrowDown")
        expect(options.nth(1)).to_contain_text("Smithdown Lane")
        expect(options.nth(1)).to_have_attribute("aria-selected", "true")
        active = field.get_attribute("aria-activedescendant")
        assert active == options.nth(1).get_attribute("id")

        field.fill("zzzzzzzzz")
        expect(page.get_by_role("status")).to_contain_text("We can’t find")
        expect(field).to_have_attribute("aria-expanded", "false")
        assert field.get_attribute("aria-activedescendant") is None
        field.fill("Smithdown")
        expect(options.first).to_contain_text("Smithdown Ward in Liverpool")
        expect(page.locator("[role=option][aria-selected=true]")).to_have_count(0)
        assert field.get_attribute("aria-activedescendant") is None
        field.press("Enter")
        expect(page.get_by_role("heading", name="Smithdown", exact=True)).to_be_focused()
        assert "/ward/" in page.url
    finally:
        page.close()


def test_keyboard_highlight_remains_visible_at_large_mobile_text(visit):
    page = visit(width=390)
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    field = page.get_by_role("combobox", name="Street or postcode")
    field.fill("Smithdown")
    options = page.get_by_role("option")
    expect(options.last).to_be_visible()
    assert options.count() > 2
    field.press("ArrowUp")
    expect(options.last).to_have_attribute("aria-selected", "true")
    expect(options.last).to_be_in_viewport()
    expect(field).to_be_focused()
    expect(field).to_be_in_viewport()
    field.press("Escape")
    expect(field).to_have_attribute("aria-expanded", "false")
    assert field.get_attribute("aria-activedescendant") is None
    expect(field).to_be_focused()


def test_compare_slot_escape_blur_and_selection_keep_other_slot(visit):
    page = visit("#/compare")
    first = page.get_by_role("combobox", name="First street or postcode")
    first.fill("L1 8JQ")
    first.press("Enter")
    expect(page.locator(".pair h2").first).to_contain_text("L1 8JQ")
    second = page.get_by_role("combobox", name="Second street or postcode")
    second.fill("Smithdown")
    options = page.get_by_role("option")
    expect(options.first).to_be_visible()
    second.press("ArrowDown")
    second.press("ArrowDown")
    assert second.get_attribute("aria-activedescendant") == options.nth(1).get_attribute("id")
    second.fill("zzzzzzzzz")
    expect(page.get_by_role("status")).to_contain_text("We can’t find")
    assert second.get_attribute("aria-activedescendant") is None
    second.fill("Smithdown")
    expect(options.first).to_be_visible()
    second.press("ArrowDown")
    second.press("Escape")
    expect(second).to_be_focused()
    expect(second).to_have_attribute("aria-expanded", "false")
    assert second.get_attribute("aria-activedescendant") is None
    second.fill("Smithdown Road")
    expect(options.first).to_be_visible()
    second.press("ArrowDown")
    second.press("Tab")
    expect(page.locator(".pair section").nth(1).get_by_role("button", name="Search")).to_be_focused()
    expect(second).to_have_attribute("aria-expanded", "false")
    assert second.get_attribute("aria-activedescendant") is None
    second.fill("Smithdown Road")
    expect(options.first).to_be_visible()
    second.press("ArrowDown")
    chosen = options.first.locator("b").inner_text()
    second.press("Enter")
    expect(page.locator(".pair h2").first).to_contain_text("L1 8JQ")
    expect(page.locator(".pair h2").nth(1)).to_contain_text(chosen)
    expect(page.get_by_role("heading", level=1)).to_be_focused()


@pytest.mark.parametrize("name,code,width", [("Waterfront North", "E05015332", 1280), ("Bootle East", "E05016329", 390)])
def test_compare_offers_ward_search_when_no_street_matches(visit, name, code, width):
    page = visit("#/compare", width=width, has_touch=width == 390)
    side = "Second" if width == 390 else "First"
    field = page.get_by_role("combobox", name=f"{side} street or postcode")
    field.fill(name)
    option = page.get_by_role("option").filter(has_text="Compare ward")
    expect(option).to_contain_text(name)
    field.press("Enter")
    expect(field).to_be_visible()
    if width == 390:
        option.tap()
    else:
        field.press("ArrowDown")
        field.press("Enter")
    expect(page.get_by_label(f"{side} borough or ward")).to_have_value(code)
