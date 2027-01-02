"""Saving a public place is explicit, local-only and reversible."""

import json

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site", "test_pages"]
KEY = "openliverpool.savedPlaces.v1"


def saved(page):
    return page.evaluate("(key) => JSON.parse(localStorage.getItem(key) || '[]')", KEY)


def open_saved(page):
    page.get_by_role("button", name="Saved places", exact=True).click()
    dialog = page.get_by_role("dialog", name="Saved places")
    expect(dialog).to_be_visible()
    return dialog


@pytest.mark.parametrize("route,width", [("web", 390), ("hash", 1280)])
def test_save_public_places_and_compare_without_postcode(browser, web, server, route, width):
    context = browser.new_context(viewport={"width": width, "height": 800})
    page = context.new_page()
    requests, errors = [], []
    page.on("request", lambda r: requests.append(r.url + str(r.post_data or "")))
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(web if route == "web" else server + "#/")
        field = page.get_by_role("combobox", name="Street or postcode")
        field.fill("L1 8JQ")
        field.press("Enter")
        expect(page.locator(".title")).to_contain_text("L1 8JQ")
        assert saved(page) == []
        save = page.get_by_role("button", name="Save area", exact=True)
        save.focus()
        save.press("Enter")
        expect(save).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".saved-status")).to_have_text("Saved on this device.")
        record = saved(page)
        assert record == [{"kind": "area", "code": "E01033756", "borough": "liverpool", "name": "Salthouse Quay"}]
        assert "L18JQ" not in json.dumps(record).replace(" ", "").upper()
        page.wait_for_load_state("networkidle")
        before = len(requests)
        dialog = open_saved(page)
        expect(dialog.get_by_role("link", name="Salthouse Quay area, Liverpool")).to_be_visible()
        assert len(requests) == before
        assert dialog.evaluate("(el) => el.scrollWidth <= el.clientWidth")
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        expect(page.get_by_role("button", name="Saved places", exact=True)).to_be_focused()
        page.get_by_role("tab", name="Homes").click()
        expect(page.get_by_role("button", name="Save area")).to_have_attribute("aria-pressed", "true")
        assert saved(page) == record
        page.reload()
        expect(page.get_by_role("button", name="Save area")).to_have_attribute("aria-pressed", "true")

        page.goto(
            web + "area/sarum-road/?street=Sandbrook+Road"
            if route == "web"
            else server + "#/area/E01006775?street=Sandbrook+Road"
        )
        expect(page.locator("h1")).to_have_text("Sandbrook Road")
        page.get_by_role("button", name="Save street").click()
        page.goto(web + "sefton/area/sandbrook-road/" if route == "web" else server + "#/sefton/area/E01006920")
        expect(page.locator("h1")).to_have_text("Sandbrook Road")
        page.get_by_role("button", name="Save street").click()
        page.goto(web + "sefton/ward/ainsdale/" if route == "web" else server + "#/sefton/ward/E05016325")
        expect(page.locator("h1")).to_have_text("Ainsdale")
        page.get_by_role("button", name="Save ward").click()
        assert len(saved(page)) == 4

        fresh = context.new_page()
        fresh.goto(web if route == "web" else server + "#/")
        dialog = open_saved(fresh)
        dialog.get_by_role("link", name="Salthouse Quay area, Liverpool").click()
        expect(fresh.locator("h1")).to_have_text("Salthouse Quay area")
        expect(fresh.locator(".title")).not_to_contain_text("L1 8JQ")
        assert "areaOnly=1" in fresh.url
        dialog = open_saved(fresh)
        expect(dialog.get_by_role("link", name="Sandbrook Road · Sarum Road area, Liverpool")).to_be_visible()
        expect(dialog.get_by_role("link", name="Sandbrook Road · Sandbrook Road area, Sefton")).to_be_visible()
        expect(dialog.get_by_role("link", name="Ainsdale ward, Sefton")).to_be_visible()
        expect(dialog.get_by_role("checkbox")).to_have_count(3)
        expect(dialog.get_by_role("button", name="Compare selected")).to_be_disabled()
        dialog.get_by_role("checkbox", name="Select Sandbrook Road · Sarum Road area, Liverpool for comparison").check()
        dialog.get_by_role("checkbox", name="Select Sandbrook Road · Sandbrook Road area, Sefton for comparison").check()
        expect(dialog.get_by_role("button", name="Compare selected")).to_be_enabled()
        expect(dialog.get_by_role("checkbox", name="Select Salthouse Quay area, Liverpool for comparison")).to_be_disabled()
        dialog.get_by_role("button", name="Compare selected").press("Enter")
        expect(fresh.locator(".charts h3")).to_have_count(2)
        expect(fresh.locator(".pair section h2").first).to_contain_text("Sandbrook Road")
        expect(fresh.locator(".pair section").first).to_contain_text("Liverpool")
        expect(fresh.locator(".pair section").last).to_contain_text("Sefton")
        dialog = open_saved(fresh)
        dialog.get_by_role("button", name="Remove Ainsdale ward, Sefton").click()
        expect(dialog.get_by_role("link", name="Ainsdale ward, Sefton")).to_have_count(0)
        assert len(saved(fresh)) == 3
        dialog.get_by_role("button", name="Clear saved places").click()
        expect(dialog.get_by_role("status")).to_have_text("Saved places cleared.")
        assert fresh.evaluate("(key) => localStorage.getItem(key)", KEY) is None
        expect(page.get_by_role("button", name="Save ward")).to_have_attribute("aria-pressed", "false")
        expect(page.locator(".saved-status")).to_have_text("")
        dialog.get_by_role("button", name="Close").click()
        fresh.reload()
        expect(open_saved(fresh).get_by_role("status")).to_have_text("No places saved yet.")
        assert not errors
        assert all("L18JQ" not in url.replace(" ", "").upper() for url in requests)
    finally:
        context.close()


@pytest.mark.parametrize("route", ["web", "hash"])
@pytest.mark.parametrize("via_sources", [False, True])
def test_open_saved_area_discards_same_tab_postcode(browser, web, server, route, via_sources):
    context = browser.new_context()
    page = context.new_page()
    try:
        page.goto(web if route == "web" else server + "#/")
        field = page.get_by_role("combobox", name="Street or postcode")
        field.fill("L1 8JQ")
        field.press("Enter")
        expect(page.locator(".title")).to_contain_text("L1 8JQ")
        page.get_by_role("button", name="Save area").click()
        record = saved(page)
        assert record == [{"kind": "area", "code": "E01033756", "borough": "liverpool", "name": "Salthouse Quay"}]
        if via_sources:
            page.get_by_role("link", name="Sources", exact=True).click()
            expect(page.get_by_role("link", name="Sources", exact=True)).to_have_attribute("aria-current", "page")

        open_saved(page).get_by_role("link", name="Salthouse Quay area, Liverpool").click()
        expect(page.get_by_role("dialog", name="Saved places")).to_have_count(0)
        expect(page.locator("h1")).to_have_text("Salthouse Quay area")
        expect(page.locator(".title")).not_to_contain_text("L1 8JQ")
        expect(page.get_by_role("combobox", name="Street or postcode")).to_have_value("")
        assert "areaOnly=1" in page.url
        assert saved(page) == record
    finally:
        context.close()


def test_saved_places_storage_unavailable(browser, server):
    context = browser.new_context()
    context.add_init_script("Object.defineProperty(window, 'localStorage', {get() {throw new Error('blocked')}})")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(server + "#/area/E01006775?street=Sandbrook+Road")
        page.get_by_role("button", name="Save street").click()
        expect(page.locator(".saved-status")).to_contain_text("unavailable")
        expect(page.get_by_role("button", name="Save street")).to_have_attribute("aria-pressed", "false")
        dialog = open_saved(page)
        expect(dialog.get_by_role("status")).to_contain_text("unavailable")
        dialog.get_by_role("button", name="Clear saved places").click()
        expect(dialog.get_by_role("status")).to_have_text("Could not clear saved places.")
        dialog.get_by_role("button", name="Close").click()
        expect(page.locator("h1")).to_have_text("Sandbrook Road")
        assert not errors
    finally:
        context.close()


def test_untrusted_saved_storage_only_renders_safe_public_link_shape(visit):
    page = visit()
    page.evaluate(
        """([key, value]) => localStorage.setItem(key, JSON.stringify(value))""",
        [
            KEY,
            [
                {"kind": "area", "code": "javascript:alert(1)", "borough": "liverpool", "name": "Invalid"},
                {"kind": "area", "code": "E01006775", "borough": "https://evil.example", "name": "Invalid"},
                {
                    "kind": "street",
                    "code": "E01006775",
                    "borough": "liverpool",
                    "name": "Sarum Road",
                    "street": "<img src=x onerror=alert(1)>",
                },
                {
                    "kind": "street",
                    "code": "E01006775",
                    "borough": "liverpool",
                    "name": "Sarum Road",
                    "street": "Sandbrook Road",
                    "section": "javascript:alert(1)",
                },
            ],
        ],
    )
    dialog = open_saved(page)
    expect(dialog.get_by_role("link")).to_have_count(1)
    expect(dialog.get_by_role("link")).to_contain_text("<img src=x onerror=alert(1)>")
    expect(dialog.locator("img")).to_have_count(0)
    assert dialog.get_by_role("link").get_attribute("href").startswith("#/area/E01006775?street=")


def test_saved_places_in_normal_and_offline_bundle_or_disk(visit, base):
    page = visit("#/area/E01006775?street=Sandbrook+Road", base=base)
    page.get_by_role("button", name="Save street").click()
    expect(page.get_by_role("button", name="Save street")).to_have_attribute("aria-pressed", "true")
    dialog = open_saved(page)
    expect(dialog.get_by_role("link", name="Sandbrook Road · Sarum Road area, Liverpool")).to_be_visible()
    dialog.get_by_role("button", name="Close").click()
    page.get_by_role("button", name="Save street").click()
    expect(page.get_by_role("button", name="Save street")).to_have_attribute("aria-pressed", "false")
    assert saved(page) == []


def test_save_distinct_published_street_sections_and_compare(visit):
    first = "E01006604.E01034396.E01034397"
    second = "E01006600.E01006603.E01034396"
    page = visit(f"#/area/E01034396?street=Broad+Lane&section={first}&show=price", width=375)
    expect(page.locator(".onstreet")).to_contain_text("£260,000 street median")
    page.get_by_role("button", name="Save street").click()
    page.goto(f"{page.url.split('#')[0]}#/area/E01034396?street=Broad+Lane&section={second}&show=price")
    expect(page.locator(".onstreet")).to_contain_text("£143,000 street median")
    page.get_by_role("button", name="Save street").click()
    assert [p["section"] for p in saved(page)] == [first, second]
    assert all(p["street"] == "Broad Lane" and p["code"] == "E01034396" for p in saved(page))
    assert saved(page)[0]["detail"] != saved(page)[1]["detail"]
    dialog = open_saved(page)
    expect(
        dialog.get_by_role(
            "link", name="Broad Lane · Lorenzo Drive area · Also covers Lewisham Road area, Circular Road East area, Liverpool"
        )
    ).to_be_visible()
    dialog.get_by_role("link").first.click()
    expect(page.locator(".onstreet")).to_contain_text("£260,000")
    assert f"section={first}" in page.url
    dialog = open_saved(page)
    dialog.get_by_role("checkbox").first.check()
    dialog.get_by_role("checkbox").last.check()
    dialog.get_by_role("button", name="Compare selected").click()
    page.locator("#show").select_option("price")
    expect(page.locator(".street-price").first).to_contain_text("£260,000")
    expect(page.locator(".street-price").last).to_contain_text("£142,500")
    assert page.locator(".charts h3").first.inner_text() != page.locator(".charts h3").last.inner_text()
    assert f"section0={first}" in page.url and f"section1={second}" in page.url


def test_unselected_or_invalid_section_can_save_area_without_inventing_section(visit):
    page = visit("#/area/E01034396?street=Broad+Lane&section=PR84BL&show=price")
    expect(page.locator(".onstreet")).to_contain_text("No unique match for this street section")
    page.get_by_role("button", name="Save area").click()
    assert saved(page) == [{"kind": "area", "code": "E01034396", "borough": "liverpool", "name": "Lorenzo Drive"}]
    assert "PR84BL" not in json.dumps(saved(page)).upper()
    dialog = open_saved(page)
    link = dialog.get_by_role("link", name="Lorenzo Drive area, Liverpool")
    assert "PR84BL" not in link.get_attribute("href")
    link.click()
    expect(page.locator("h1")).to_have_text("Lorenzo Drive area")
    assert "areaOnly=1" in page.url and "PR84BL" not in page.url


def test_saved_places_mobile_at_double_text_size(visit):
    page = visit("#/area/E01006775?street=Sandbrook+Road", width=320)
    page.get_by_role("button", name="Save street").click()
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    dialog = open_saved(page)
    expect(dialog.get_by_role("link", name="Sandbrook Road · Sarum Road area, Liverpool")).to_be_visible()
    assert dialog.evaluate("(el) => el.scrollWidth <= el.clientWidth")
    dialog.get_by_role("button", name="Remove Sandbrook Road · Sarum Road area, Liverpool").click()
    dialog.get_by_role("button", name="Close").click()
    expect(page.get_by_role("button", name="Save street")).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".saved-status")).to_have_text("")
