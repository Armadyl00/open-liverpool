"""Exact postcode flood counts are separate from comparable area means."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site", "test_pages"]


def pick(page, slot, code):
    box = page.get_by_role("combobox", name=slot)
    box.fill(code)
    box.press("Enter")
    expect(page.locator(".pair h2").filter(has_text=code)).to_be_visible()


def pair(page, first, second):
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill(first)
    box.press("Enter")
    expect(page.locator(".title")).to_contain_text(first)
    page.get_by_role("link", name="Compare with another street").click()
    pick(page, "Second street or postcode", second)
    expect(page.locator("#show")).to_have_value("flood")


def flood_chart(page, code):
    return page.locator(".charts > div").filter(has=page.get_by_role("heading", name=code, exact=True))


def counts(card, expected):
    for level, n in zip(("High", "Medium", "Low"), expected):
        row = card.get_by_role("row", name=re.compile(f"^{level} "))
        expect(row.get_by_role("cell")).to_have_text(str(n))


@pytest.mark.parametrize("route", ["web", "hash"])
@pytest.mark.parametrize(
    "first,second,average,coverage,width",
    [("L10 1LB", "L10 1AA", "0.5", "28 of 28", 390), ("L10 2JD", "L10 3JG", "4.9", "47 of 47", 1280)],
)
def test_exact_flood_counts_with_equal_area_means(browser, web, server, route, first, second, average, coverage, width):
    page = browser.new_page(viewport={"width": width, "height": 800})
    requests = []
    page.on("request", lambda r: requests.append(r.url + str(r.post_data or "")))
    try:
        page.goto((web if route == "web" else server + "#/") + "?show=flood")
        pair(page, first, second)
        a, b = flood_chart(page, first), flood_chart(page, second)
        for chart in (a, b):
            expect(chart).to_contain_text("Surrounding area: Addresses at medium or high risk of flooding per postcode with data")
            expect(chart.locator(".area-flood .bar b")).to_have_text(average)
            expect(chart).to_contain_text(f"EA coverage: {coverage} postcodes")
        expect(a.locator(".postcode-flood")).to_contain_text("High risk")
        counts(a.locator(".postcode-flood"), [2, 0, 0])
        expect(b.locator(".postcode-flood")).to_contain_text("Very low risk")
        counts(b.locator(".postcode-flood"), [0, 0, 0])
        expect(b.locator(".postcode-flood")).to_contain_text("No address there has a yearly chance of 1 in 1,000 or more")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for value in (page.url, page.evaluate("JSON.stringify(history.state)"), *requests):
            compact = re.sub(r"\s|\+|%20", "", value.upper())
            assert all(code.replace(" ", "") not in compact for code in (first, second))
    finally:
        page.close()


@pytest.mark.parametrize("missing,zero", [("L3 4DJ", "L3 4DH"), ("L31 1FR", "L31 1BE")])
def test_missing_flood_is_not_listed_zero(visit, missing, zero):
    page = visit("#/?show=flood", width=390)
    pair(page, missing, zero)
    a, b = flood_chart(page, missing), flood_chart(page, zero)
    expect(a.locator(".postcode-flood")).to_contain_text(f"has no entry for {missing}")
    expect(a.locator(".postcode-flood")).to_contain_text("Flood risk not available")
    expect(a.locator(".postcode-flood table")).to_have_count(0)
    counts(b.locator(".postcode-flood"), [0, 0, 0])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_flood_mixed_scope_and_history(visit):
    page = visit("#/?show=flood", width=390)
    pair(page, "L10 1LB", "L3 4DH")
    expect(flood_chart(page, "L10 1LB").locator(".postcode-flood")).to_contain_text("High risk")
    pick(page, "Second street or postcode", "L10 1AA")
    expect(flood_chart(page, "L10 1AA").locator(".postcode-flood")).to_contain_text("Very low risk")
    page.go_back()
    counts(flood_chart(page, "L3 4DH").locator(".postcode-flood"), [0, 0, 0])
    page.go_forward()
    counts(flood_chart(page, "L10 1AA").locator(".postcode-flood"), [0, 0, 0])
    page.go_back()
    # Search a street rather than a postcode. Never label its area mean as exact postcode risk.
    box = page.get_by_role("combobox", name="Second street or postcode")
    box.fill("Lark Lane")
    page.get_by_role("option").first.click()
    street = page.locator(".charts > div").nth(1)
    expect(street).to_contain_text("Surrounding area:")
    expect(street.locator(".postcode-flood")).to_have_count(0)
    expect(flood_chart(page, "L10 1LB").locator(".postcode-flood")).to_contain_text("High risk")
    page.reload()
    expect(page.locator(".charts .area-flood")).to_have_count(2)
    expect(page.locator(".charts .postcode-flood")).to_have_count(0)
    expect(page.locator(".charts")).not_to_contain_text("L10 1LB")
    expect(page.locator("#show")).to_have_value("flood")


def test_compare_flood_asset_failure_is_not_zero(visit):
    page = visit("#/?show=flood")
    page.evaluate(
        """() => { const original = OL.load;
        OL.load = (name, ...args) => name.endsWith('floodrisk') ? Promise.reject() : original(name, ...args); }"""
    )
    pair(page, "L10 1LB", "L10 1AA")
    cards = page.locator(".postcode-flood")
    expect(cards).to_have_count(2)
    for card in cards.all():
        expect(card).to_contain_text("could not be loaded")
        expect(card.locator("table")).to_have_count(0)
    expect(page.locator(".area-flood").first).to_contain_text("0.5")


def test_cross_borough_comparison_does_not_offer_flood(visit):
    page = visit("#/?show=flood")
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill("L10 1LB")
    box.press("Enter")
    expect(page.locator(".title")).to_contain_text("L10 1LB")
    page.get_by_role("link", name="Compare with another street").click()
    pick(page, "Second street or postcode", "L10 2JD")
    expect(page.locator("#show option[value=flood]")).to_have_count(0)
    expect(page.locator(".result")).to_contain_text("Flood risk can’t be compared between Liverpool and Sefton")
    expect(page.locator(".postcode-flood")).to_have_count(0)


def test_direct_area_links_only_show_area_flood(visit):
    page = visit("#/compare/E01006653/E01033750?show=flood")
    cards = page.locator(".area-flood")
    expect(cards).to_have_count(2)
    expect(cards.first.locator(".bar b")).to_have_text("0.5")
    expect(cards.nth(1).locator(".bar b")).to_have_text("18.3")
    expect(page.locator(".postcode-flood")).to_have_count(0)
    expect(page.locator(".diff").get_by_role("rowheader", name=re.compile("Addresses at medium or high risk"))).to_contain_text(
        "Surrounding areas"
    )
    same = visit("#/compare/E01006653/E01006653?area0=1&area1=1&show=flood")
    expect(same.get_by_role("status")).to_contain_text("You selected the same place twice")
    expect(same.locator(".postcode-flood")).to_have_count(0)


def test_missing_distance_asset_keeps_exact_flood(visit):
    page = visit("#/?show=flood")
    page.evaluate("""() => { const original = OL.load;
        OL.load = (name, ...args) => name.endsWith('points') ? Promise.reject() : original(name, ...args); }""")
    pair(page, "L10 1LB", "L10 1AA")
    counts(flood_chart(page, "L10 1LB").locator(".postcode-flood"), [2, 0, 0])
    counts(flood_chart(page, "L10 1AA").locator(".postcode-flood"), [0, 0, 0])


@pytest.mark.parametrize(
    "first,second,first_counts,second_counts",
    [
        ("L10 1LB", "L10 1AA", [2, 0, 0], [0, 0, 0]),
        ("L10 2JD", "L10 3JG", [2, 0, 0], [0, 0, 0]),
        ("L3 4DJ", "L3 4DH", None, [0, 0, 0]),
        ("L3 4DH", "L3 4DJ", [0, 0, 0], None),
    ],
)
def test_compare_flood_recovers_first_postcode_after_later_load(visit, first, second, first_counts, second_counts):
    page = visit("#/?show=flood", width=390)
    page.evaluate(
        """() => {
            window.failFlood = true;
            const original = OL.load;
            OL.load = (name, ...args) =>
                name.endsWith('floodrisk') && window.failFlood ? Promise.reject() : original(name, ...args);
        }"""
    )
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill(first)
    box.press("Enter")
    expect(page.locator(".title")).to_contain_text(first)
    row = page.locator("tr[data-key=flood]")
    expect(row.locator(".here")).to_have_text("Not available")
    row.get_by_role("button").click()
    expect(page.locator(".detail")).to_contain_text("could not be loaded")
    page.get_by_role("link", name="Compare with another street").click()
    expect(page.locator(".pair h2").filter(has_text=first)).to_be_visible()
    page.evaluate("window.failFlood = false")
    pick(page, "Second street or postcode", second)
    expect(page.locator("#show")).to_have_value("flood")
    for code, expected in ((first, first_counts), (second, second_counts)):
        card = flood_chart(page, code).locator(".postcode-flood")
        if expected is None:
            expect(card).to_contain_text(f"has no entry for {code}")
            expect(card.locator("table")).to_have_count(0)
        else:
            counts(card, expected)
        expect(card).not_to_contain_text("could not be loaded")
    # The retry stays in this tab, never in a sharable URL.
    assert first.replace(" ", "") not in re.sub(r"\s|\+|%20", "", page.url.upper())
