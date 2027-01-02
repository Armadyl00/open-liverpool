"""Exact same-name streets and complete postcode district/area coverage."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize(
    "start,query,wards,count",
    [
        ("#/", "James Street", ("City Centre North", "Garston"), 2),
        ("#/sefton/", "Lord Street", ("Duke's", "City Centre South", "Garston"), 3),
        ("#/sefton/", "Albert Road", ("Cambridge", "Formby West", "Waterloo", "Tuebrook Breckside Park"), 4),
    ],
)
def test_ambiguous_exact_street_requires_a_choice(visit, start, query, wards, count):
    page = visit(start, width=390, has_touch=True)
    field = page.get_by_role("combobox", name="Street or postcode")
    field.fill(query)
    options = page.get_by_role("option").filter(has=page.locator("b", has_text=re.compile(f"^{query}$")))
    expect(options).to_have_count(count)
    for ward in wards:
        expect(options.filter(has_text=ward)).to_have_count(1)
    field.press("Enter")
    expect(page.locator(".front")).to_be_visible()
    expect(field).to_have_attribute("aria-expanded", "true")
    expect(page.locator(".choice-hint")).to_contain_text("Choose")
    assert field.get_attribute("aria-activedescendant") is None
    page.get_by_role("button", name="Search", exact=True).click()
    expect(options.first).to_be_visible()
    expect(field).to_be_focused()
    field.press("ArrowDown")
    expect(options.first).to_have_attribute("aria-selected", "true")
    field.press("Enter")
    expect(page.locator("h1")).to_have_text(query)


@pytest.mark.parametrize(
    "start,query,names,selected",
    [
        ("#/", "Low Hill L7", ("Great Newton Street", "Connaught Road", "Schomberg Street"), "E01006747"),
        ("#/sefton/", "Lord Street PR9", ("West Street", "Chapel Street", "Marlborough Road", "Back Bath Street"), "E01033797"),
        ("#/sefton/", "Akenside Street L20", ("New Fort Way", "Pope Street", "Hapsford Road", "Webster Street"), "E01007016"),
    ],
)
def test_all_matching_district_areas_remain_selectable(visit, start, query, names, selected):
    page = visit(start, width=390, has_touch=True)
    field = page.get_by_role("combobox", name="Street or postcode")
    field.fill(query)
    options = page.get_by_role("option")
    expect(options).to_have_count(len(names))
    assert all("area match" in option.inner_text() for option in options.all())
    for name in names:
        expect(options.filter(has_text=name + " area")).to_have_count(1)
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.locator(".front")).to_be_visible()
    expect(field).to_be_focused()
    option = (
        options.filter(has_text=names[0] + " area")
        if query != "Akenside Street L20"
        else options.filter(has_text="Hapsford Road area")
    )
    option.tap()
    expect(page.locator("h1")).to_have_text(query.rsplit(" ", 1)[0])
    assert selected in page.url


def test_exact_full_postcode_still_opens_the_right_area(visit):
    page = visit()
    field = page.get_by_role("combobox", name="Street or postcode")
    field.fill("L7 8TN")
    field.press("Enter")
    expect(page.locator(".title")).to_contain_text("Includes L7 8TN")
    assert "E01006747" in page.url
    assert "L78TN" not in page.url.replace("%20", "").replace("+", "")


@pytest.mark.parametrize(
    "start,queries",
    [
        (
            "#/",
            [
                ("North Dingle L4", "North Dingle", ("E01006702", "E01006701", "E01034398")),
                ("North Dingle L5", "North Dingle", ("E01006702", "E01034398")),
                ("Queens Drive Stoneycroft L12", "Queens Drive Stoneycroft", ("E01006569",)),
                ("Queens Drive Stoneycroft L13", "Queens Drive Stoneycroft", ("E01006569", "E01006719", "E01006713")),
                ("Queens Drive Stoneycroft L14", "Queens Drive Stoneycroft", ("E01006569",)),
                ("Flat 2 North Dingle Liverpool L4", "North Dingle", ("E01006702", "E01006701", "E01034398")),
            ],
        ),
        (
            "#/sefton/",
            [
                ("Town Lane Kew PR8", "Town Lane Kew", ("E01006999", "E01007002", "E01007000")),
                ("Town Lane Kew PR9", "Town Lane Kew", ("E01007002",)),
                ("Unit Road PR8", "Unit Road", ("E01006920",)),
                ("Apartment 10 Unit Road, Sefton PR8", "Unit Road", ("E01006920",)),
                ("Unit Road, Ainsdale PR8", "Unit Road", ("E01006920",)),
                (
                    "Flat 9 Lord Street Southport PR9",
                    "Lord Street",
                    ("E01033797", "E01033798", "E01033097", "E01033094"),
                ),
            ],
        ),
    ],
)
def test_exact_street_names_survive_address_parsing(visit, start, queries):
    page = visit(start, width=390, has_touch=True)
    field = page.get_by_role("combobox", name="Street or postcode")
    for query, name, codes in queries:
        field.fill(query)
        options = page.get_by_role("option")
        expect(options).to_have_count(len(codes))
        expect(options.filter(has=page.locator("b", has_text=re.compile(f"^{re.escape(name)}$")))).to_have_count(len(codes))
        assert page.evaluate("(query) => find(query).list.map(r => r.a.c)", query) == list(codes)
        field.press("Enter")
        expect(page.locator(".front")).to_be_visible()
    options.first.tap()
    expect(page.locator("h1")).to_have_text(name)
    assert codes[0] in page.url


@pytest.mark.parametrize("street,district,area", [("Bell Street", "L13", "E01032508"), ("Bird Street", "L15", "E01034401")])
def test_typing_partial_district_keeps_exact_street_name(visit, street, district, area):
    page = visit()
    field = page.get_by_role("combobox", name="Street or postcode")
    field.fill(street + " L1")
    options = page.get_by_role("option")
    expect(options).to_have_count(1)
    expect(options.first.locator("b")).to_have_text(street)
    field.press("Enter")
    expect(page.locator(".front")).to_be_visible()
    field.fill(f"{street} {district}")
    expect(options).to_have_count(1)
    expect(options.first.locator("b")).to_have_text(street)
    options.first.click()
    expect(page.locator("h1")).to_have_text(street)
    assert area in page.url
