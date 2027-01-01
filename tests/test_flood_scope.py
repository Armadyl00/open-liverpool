"""Flood-risk postcode availability and denominator wording."""

import pytest
from playwright.sync_api import expect
from test_site import look_up

pytest_plugins = ["test_site"]


@pytest.mark.parametrize(
    "route,coverage,average",
    [
        ("area/E01033750", "40 of 67", "18.3"),
        ("ward/E05015333", "88 of 127", "13.3"),
        ("sefton/area/E01007098", "40 of 61", "3.9"),
        ("sefton/ward/E05016340", "249 of 272", "4.6"),
    ],
)
def test_flood_average_coverage(visit, route, coverage, average):
    page = visit(f"#/{route}?show=flood", width=390)
    detail = page.locator(".sentence" if "/ward/" in "/" + route else ".detail")
    expect(detail).to_contain_text(f"{average}")
    expect(detail).to_contain_text("per postcode with data")
    expect(detail).to_contain_text(f"EA coverage: {coverage} postcodes")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("code,missing", [("L3 4DJ", True), ("L3 4DH", False), ("L31 1FR", True), ("L31 1BE", False)])
def test_postcode_flood_card(visit, code, missing):
    page = visit("#/?show=flood", width=390)
    look_up(page, code)
    row = page.locator("tr[data-key=flood]")
    expect(row.locator("small")).to_have_text(f"At {code}")
    expect(row.locator(".here")).to_have_text("Not available" if missing else "Very low risk")
    row.get_by_role("button").click()
    detail = page.locator(".detail")
    if missing:
        expect(detail.get_by_role("heading", name="Flood risk not available")).to_be_visible()
        expect(detail).to_contain_text(f"has no entry for {code}")
        expect(detail).to_contain_text("Surrounding area:")
        expect(detail).to_contain_text("per postcode with data")
    else:
        expect(detail.get_by_role("heading", name=f"Very low risk of flooding at {code}")).to_be_visible()
        expect(detail).to_contain_text("No address there has a yearly chance of 1 in 1,000 or more.")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_failed_flood_asset_keeps_area_statistic(visit):
    page = visit("#/?show=flood")
    page.evaluate(
        """() => {
        const load = OL.load;
        OL.load = (name, ...rest) => name.endsWith("floodrisk") ? Promise.reject() : load(name, ...rest);
    }"""
    )
    look_up(page, "L3 4DH")
    row = page.locator("tr[data-key=flood]")
    expect(row.locator(".here")).to_have_text("Not available")
    row.get_by_role("button").click()
    expect(page.locator(".detail")).to_contain_text("could not be loaded")
    expect(page.locator(".detail")).to_contain_text("Surrounding area:")
    expect(page.locator(".detail")).to_contain_text("18.3 addresses at medium or high risk of flooding per postcode with data")


def test_flood_home_and_source_method(visit):
    page = visit("#/?show=flood")
    expect(page.locator(".explain")).to_contain_text("per postcode with data")
    expect(page.get_by_role("heading", name="Most per postcode with data, by area")).to_be_visible()
    page = visit("#/sources")
    details = page.locator("details").filter(has=page.locator("summary", has_text="Flood risk"))
    details.locator("summary").click()
    expect(details).to_contain_text("number of postcodes listed in the Environment Agency file")
    expect(details).to_contain_text("An unlisted postcode is not counted as zero risk.")
