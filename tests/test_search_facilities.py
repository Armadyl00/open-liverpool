from urllib.parse import parse_qs

import pytest
from playwright.sync_api import expect
from test_site import look_up

pytest_plugins = ["test_site"]


@pytest.mark.parametrize(
    "borough,street,postcode,ward",
    [("", "Gwladys Street", "L4 4EJ", "County"), ("sefton/", "Sandbrook Road, Ainsdale", "PR8 3HR", "Ainsdale")],
)
@pytest.mark.parametrize(
    "topic,local,label",
    [
        ("schools", "schools", None),
        ("ofsted", "schools", None),
        ("banks", "bank", "Nearest bank"),
        ("stations", "rail", "Nearest train station"),
    ],
)
def test_search_from_facility_map(visit, borough, street, postcode, ward, topic, local, label):
    page = visit(f"#/{borough}?show={topic}")
    for query in (street, postcode, ward):
        expect(page.locator(".headline")).to_be_visible()
        look_up(page, query)
        expect(page.locator("#part")).to_be_visible()
        params = parse_qs(page.url.split("?")[-1])
        assert params.get("show") == [local]
        assert ("areaOnly" in params) == (query == postcode)
        expect(page.get_by_role("tab", name="Local")).to_have_attribute("aria-selected", "true")
        if local == "schools":
            heading = "Schools with free school meal figures" + (f" in {ward}" if query != ward else "")
            expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            expect(page.get_by_role("heading", name="Ofsted results")).to_be_visible()
        elif query == ward:
            expect(page.locator("#show option:checked")).to_have_text(label)
        else:
            expect(page.locator(".sheet tr.on")).to_contain_text(label)
            origin = f"From {postcode}" if query == postcode else "Typical for this area"
            expect(page.locator(".sheet tr.on small")).to_have_text(origin)
        page.go_back()


@pytest.mark.parametrize("topic", ["schools", "ofsted"])
def test_school_search_in_a_ward_without_listings(visit, topic):
    page = visit(f"#/?show={topic}")
    for query in ("Fern Grove, Arundel", "L8 0QF", "Arundel"):
        expect(page.locator(".headline")).to_be_visible()
        look_up(page, query)
        expect(page.get_by_role("tab", name="Local")).to_have_attribute("aria-selected", "true")
        expect(page.get_by_text("No schools are listed for this ward.", exact=True)).to_be_visible()
        expect(page.locator(".ofsted")).to_have_count(0)
        if query != "Arundel":
            expect(page.locator(".sheet tr.on .here")).to_have_text("None listed")
        page.go_back()
