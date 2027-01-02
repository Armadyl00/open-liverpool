"""Compare must rank identical pairs consistently regardless of the route or side order."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site", "test_pages"]

LIVERPOOL = "E01006648"
SEFTON = "E01033797"


def all_rows(page):
    more = page.get_by_role("button", name=re.compile("^Show all"))
    if more.count():
        more.click()
    return page.locator(".diff tr").all()


def summary(rows):
    return [row.get_by_role("rowheader").inner_text() for row in rows]


def row_for(page, label):
    return page.locator(".diff tr").filter(has=page.get_by_role("rowheader", name=re.compile(label)))


@pytest.mark.parametrize("route", ["web", "hash"])
def test_cross_borough_order_depends_on_pair_not_route(browser, web, server, route):
    context = browser.new_context()
    try:
        pages = []
        for prefix, left, right in [
            ("", LIVERPOOL, SEFTON),
            ("sefton/", LIVERPOOL, SEFTON),
            ("", SEFTON, LIVERPOOL),
            ("sefton/", SEFTON, LIVERPOOL),
        ]:
            page = context.new_page()
            address = (
                f"{web}{prefix}compare/?areas={left},{right}" if route == "web" else f"{server}#/{prefix}compare/{left}/{right}"
            )
            page.goto(address)
            expect(page.locator(".diff")).to_be_visible()
            rows = all_rows(page)
            pages.append((page, summary(rows)))
        order = pages[0][1]
        assert all(labels == order for _, labels in pages[1:])
        # Independent population SD calculation of the pooled 493 small areas:
        # primary 2.8458, takeaways 2.7354, secondary 2.6667, aged 15–24 1.2036.
        indexes = [
            next(i for i, label in enumerate(order) if key in label)
            for key in ("Nearest state primary school", "Takeaways", "Nearest state secondary school", "Aged 15 to 24")
        ]
        assert indexes == sorted(indexes)
        for k, (page, _) in enumerate(pages):
            primary = row_for(page, "Nearest state primary school")
            expect(primary.locator(".bar")).to_have_text(["250 m", "900 m"] if k < 2 else ["900 m", "250 m"])
            expect(primary.get_by_role("cell").last).to_contain_text("650 m further in West Street")
            takeaways = row_for(page, "^Takeaways")
            expect(takeaways.locator(".bar")).to_have_text(["1", "10"] if k < 2 else ["10", "1"])
            expect(takeaways.get_by_role("cell").last).to_contain_text("9 more in West Street")
            expect(page.locator(".diff")).not_to_contain_text(
                "Addresses at medium or high risk of flooding per postcode with data"
            )
    finally:
        context.close()


def test_gap_ranking_zero_and_missing_variance(visit):
    page = visit()
    actual = page.evaluate("""() => [
        comparisonGapSize([0, 2], [0, 2, null, undefined, NaN]),
        comparisonGapSize([1, 1], [0, 2]),
        comparisonGapSize([1, 2], [1, 1]),
        comparisonGapSize([1, 2], [null, undefined]),
        comparisonGapSize([1, null], [0, 2]),
        comparisonGapSize([1, Infinity], [0, 2]),
        comparisonGapSize([1, 2], [1]),
        comparisonGapSize([1, 2], [Number.MAX_VALUE, -Number.MAX_VALUE]),
    ]""")
    assert actual == [2, 0, -1, -1, -1, -1, -1, -1]


def test_same_borough_order_uses_pair_borough_not_route(visit):
    addresses = [f"#/{prefix}compare/{LIVERPOOL}/E01006653" for prefix in ("", "sefton/")]
    pages = [visit(address) for address in addresses]
    orders = [summary(all_rows(page)) for page in pages]
    assert orders[0] == orders[1]
    for page in pages:
        expect(page.locator(".result .cap").first).to_contain_text("small areas in Liverpool")
        expect(page.locator(".diff")).to_contain_text("Addresses at medium or high risk of flooding per postcode with data")
