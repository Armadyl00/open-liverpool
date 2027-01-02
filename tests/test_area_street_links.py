"""Each distinct published street section keeps its identity in an area's street list."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("width", [375, 1280])
def test_broad_lane_area_links_distinguish_both_published_sections(visit, width):
    base = "#/area/E01034396?areaOnly=1&show=price"
    page = visit(base, width=width)
    listing = page.locator(".streets")
    listing.locator("summary").click()
    links = listing.get_by_role("link", name=re.compile("^Broad Lane"))
    expect(links).to_have_count(2)
    expect(links.nth(0)).to_have_attribute("href", re.compile(r"section=E01006600.E01006603.E01034396"))
    expect(links.nth(1)).to_have_attribute("href", re.compile(r"section=E01006604.E01034396.E01034397"))
    expect(links.nth(0)).to_contain_text("Flemington Avenue")
    expect(links.nth(1)).to_contain_text("Lewisham Road")
    ordinary = listing.get_by_role("link", name="Angelica Drive", exact=True)
    expect(ordinary).to_have_attribute("href", "#/area/E01034396?street=Angelica%20Drive")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    links.nth(0).click()
    expect(page.locator(".onstreet")).to_contain_text("£143,000")
    page.reload()
    expect(page.locator(".onstreet")).to_contain_text("£143,000")
    page.goto(page.url.split("#")[0] + base)
    page.locator(".streets summary").click()
    links.nth(1).click()
    expect(page.locator(".onstreet")).to_contain_text("£260,000")
    assert "section=E01006604.E01034396.E01034397" in page.url


def test_indistinguishable_area_set_does_not_create_duplicate_links(visit):
    page = visit("#/area/E01006659?areaOnly=1", width=375)
    page.locator(".streets summary").click()
    links = page.locator(".streets").get_by_role("link", name=re.compile("^Higher Lane"))
    expect(links).to_have_count(2)
    shared = links.filter(has_text="2 published sections share these areas")
    expect(shared).to_have_count(1)
    expect(shared).to_have_attribute("href", re.compile(r"section=E01006659$"))
