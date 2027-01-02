"""Keep the register and free-school-meal cohorts distinct in Local views."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]

OFSTED_AUDIT = json.loads(Path(__file__).with_name("ofsted-provider-url-audit.json").read_text())


@pytest.mark.parametrize(
    "prefix,ward,area,ward_code,listed,counted",
    [
        ("", "Edge Hill", "E01034401", "E05015296", 5, 4),
        ("", "Canning", "E01006512", "E05015285", 1, 0),
        ("", "Arundel", "E01006552", "E05015280", 0, 0),
        ("sefton/", "Ainsdale", "E01006920", "E05016325", 5, 4),
        ("sefton/", "Birkdale", "E01006928", "E05016327", 5, 5),
    ],
)
@pytest.mark.parametrize("route", ["area", "ward"])
@pytest.mark.parametrize("width", [390, 1280])
def test_local_school_cohorts(visit, prefix, ward, area, ward_code, listed, counted, route, width):
    code = area if route == "area" else ward_code
    page = visit(f"#/{prefix}{route}/{code}?show=schools", width=width)
    expect(page.get_by_role("tab", name="Local")).to_have_attribute("aria-selected", "true")
    detail = page.locator(".detail" if route == "area" else ".extra")
    if route == "area":
        expect(page.locator(".sheet tr[data-key=schools] .here")).to_have_text(str(listed) if listed else "None listed")
    heading = "Schools with free school meal figures" + (f" in {ward}" if route == "area" else "")
    meal_heading = detail.get_by_role("heading", name=heading, exact=True)
    empty_meals = detail.get_by_text("No free school meal figures for schools in this ward.", exact=True)
    if not listed:
        expect(detail.get_by_text("No schools are listed for this ward.", exact=True)).to_be_visible()
        expect(empty_meals).to_have_count(0)
    elif not counted:
        expect(empty_meals).to_be_visible()
        expect(detail.get_by_text("No schools are listed for this ward.", exact=True)).to_have_count(0)
    else:
        expect(meal_heading).to_be_visible()
        expect(empty_meals).to_have_count(0)
    expect(meal_heading).to_have_count(1 if counted else 0)
    expect(detail.locator(".grid tbody tr")).to_have_count(counted)
    expect(detail.locator(".ofsted li")).to_have_count(listed)
    if listed:
        expect(detail.get_by_role("heading", name="Ofsted results", exact=True)).to_be_visible()
    facts = data(f"{prefix}facts")
    core = data(f"{prefix}core")
    ward_index = next(i for i, w in enumerate(core["wards"]) if w["c"] == ward_code)
    schools = [s for s in facts["schools"] + facts["otherSchools"] if s["w"] == ward_index]
    expected = OFSTED_AUDIT["boroughs"]["Sefton" if prefix else "Liverpool"]
    for school in schools:
        expect(detail.locator(".ofsted").get_by_role("link", name=school["n"], exact=True)).to_have_attribute(
            "href", expected[school["urn"]]
        )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("route", ["area/E01034401", "sefton/ward/E05016325"])
def test_failed_school_data_does_not_appear_empty(browser, server, route):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.route("**/facts.js", lambda request: request.abort())
        page.goto(f"{server}#/{route}?show=schools")
        expect(page.get_by_text("The data couldn’t load. Check your connection and reload the page.")).to_be_visible()
        expect(page.get_by_text("No schools are listed for this ward.", exact=True)).to_have_count(0)
        expect(page.get_by_text("No free school meal figures for schools in this ward.", exact=True)).to_have_count(0)
    finally:
        context.close()
