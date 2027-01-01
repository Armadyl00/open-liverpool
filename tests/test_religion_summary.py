"""Religion summaries must use the same counts as the detailed Census table."""

import pytest
from playwright.sync_api import expect
from test_site import look_up

pytest_plugins = ["test_site"]


@pytest.mark.parametrize(
    "postcode,area,here,city,count",
    [
        ("L4 4EJ", "Gwladys Street area", "1.4%", "5.3%", "19 of 1,396"),
        ("PR8 3HR", "Sandbrook Road area", "0.3%", "0.8%", "5 of 1,611"),
    ],
)
@pytest.mark.parametrize("width", [390, 1280])
def test_religion_summary_matches_counts(visit, postcode, area, here, city, count, width):
    page = visit(width=width)
    look_up(page, postcode)
    expect(page.get_by_role("heading", name=area, exact=True).first).to_be_visible()
    row = page.locator(".mix").get_by_role("row").filter(has=page.get_by_role("rowheader", name="Muslim", exact=True))
    expect(row.locator(".here")).to_have_text(here)
    expect(row.locator(".city")).to_have_text(city)
    details = page.locator("details").filter(has=page.locator("summary").get_by_text("Religion", exact=True))
    details.locator("summary").click()
    detail = details.get_by_role("row").filter(has=page.get_by_role("rowheader", name="Muslim", exact=True))
    expect(detail).to_contain_text(here)
    expect(detail).to_contain_text(count)


def test_positive_faith_share_below_display_precision(visit):
    page = visit("#/sefton/area/E01006977")
    row = page.locator(".mix").get_by_role("row").filter(has=page.get_by_role("rowheader", name="Muslim", exact=True))
    expect(row.locator(".here")).to_have_text("<0.1%")
    detail = page.locator("details").filter(has=page.locator("summary").get_by_text("Religion", exact=True))
    detail.locator("summary").click()
    expect(detail.get_by_role("row", name="Muslim", exact=False)).to_contain_text("<0.1%")
    expect(detail.get_by_role("row", name="Muslim", exact=False)).to_contain_text("1 of 2,076")
