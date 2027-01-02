"""Keep rating table neighbourhood links available at narrow viewing widths."""

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("prefix", ["", "sefton/"])
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_rating_lists_keep_type_and_neighbourhood_link(visit, prefix, width):
    page = visit(f"#/{prefix}?show=take", width=width)
    ratings = page.locator(".ratings")
    for order in ("Lowest rating", "Oldest rating"):
        ratings.get_by_role("button", name=order, exact=True).click()
        row = ratings.locator("tbody tr").filter(has=page.locator("td:nth-child(4) a")).first
        original_type = row.locator("td:nth-child(3)")
        original_area = row.locator("td:nth-child(4) a")
        area_name = original_area.text_content().strip()
        area_href = original_area.get_attribute("href")
        details = row.locator(".rating-row-details")
        expect(details).to_contain_text(original_type.text_content())
        expect(details.locator("a")).to_have_attribute("href", area_href)
        accessible_area = row.get_by_role("link", name=area_name, exact=True)
        expect(accessible_area).to_have_count(1)
        expect(accessible_area).to_be_visible()
        expect(accessible_area).to_have_attribute("href", area_href)
        expect(row.get_by_role("rowheader").get_by_role("link").first).to_be_visible()
        expect(row.locator("td:nth-child(2)")).to_be_visible()
        expect(row.locator("td:nth-child(5)")).to_be_visible()
        if width <= 760:
            expect(details).to_be_visible()
            expect(original_type).to_be_hidden()
            expect(original_area).to_be_hidden()
        else:
            expect(details).to_be_hidden()
            expect(original_type).to_be_visible()
            expect(original_area).to_be_visible()
        assert ratings.locator("table").evaluate(
            "(table) => table.getBoundingClientRect().right <= document.documentElement.clientWidth"
        )
