"""Official property checks use static borough links on Homes views."""

import pytest
from playwright.sync_api import expect
from test_site import look_up

pytest_plugins = ["test_site"]

CHECKS = {
    "": [
        (
            "Search planning applications",
            "https://liverpool.gov.uk/planning-and-building-control/search-and-track-planning-applications/search-for-planning-applications/",
        ),
        (
            "Search the housing licence register",
            "https://liverpool.gov.uk/business/licences-and-permits/landlord-licensing/register-licensed-properties/",
        ),
    ],
    "sefton/": [
        ("Search planning applications", "https://www.sefton.gov.uk/planapps"),
        (
            "Request the housing licence register",
            "https://www.sefton.gov.uk/housing/private-sector-housing/landlord-licensing-and-accreditation/public-register-of-housing-licences/",
        ),
    ],
}
COMMON = [
    ("Check Council Tax band", "https://www.gov.uk/council-tax-bands"),
    ("Find an energy performance certificate (EPC)", "https://www.gov.uk/find-energy-certificate"),
]


@pytest.mark.parametrize(
    "borough,area,ward,street,postcode",
    [
        ("", "E01034401", "E05015296", "Gwladys Street", "L4 4EJ"),
        ("sefton/", "E01006920", "E05016325", "Sandbrook Road, Ainsdale", "PR8 3HR"),
    ],
)
@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("route", ["area", "ward", "street", "postcode"])
def test_official_home_checks(visit, borough, area, ward, street, postcode, width, route):
    if route in ("area", "ward"):
        code = area if route == "area" else ward
        page = visit(f"#/{borough}{route}/{code}?show=price", width=width)
    else:
        page = visit(f"#/{borough}?show=price", width=width)
        look_up(page, street if route == "street" else postcode)
    homes = page.get_by_role("tab", name="Homes")
    expect(homes).to_have_attribute("aria-selected", "true")
    section = page.get_by_role("region", name="Official checks for a home")
    expect(section).to_be_visible()
    expect(section.get_by_role("link")).to_have_count(4)
    for name, url in COMMON + CHECKS[borough]:
        link = section.get_by_role("link", name=name, exact=True)
        expect(link).to_have_attribute("href", url)
        expect(link).to_have_attribute("referrerpolicy", "no-referrer")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("tab", name="Local").click()
    expect(section).to_have_count(0)
    homes.click()
    expect(section).to_be_visible()
    first = section.get_by_role("link", name="Check Council Tax band")
    first.focus()
    expect(first).to_be_focused()
