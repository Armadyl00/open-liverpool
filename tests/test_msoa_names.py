"""Friendly wider-neighbourhood labels keep the official 2021 identity and figures."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]

RECEIPT = json.loads(Path(__file__).with_name("msoa-names-source-audit.json").read_text())
NAMES = RECEIPT["names"]


def test_msoa_name_source_receipt():
    assert RECEIPT["version"] == "2.3"
    assert RECEIPT["published"] == "2026-02-13"
    assert RECEIPT["source"] == "https://houseofcommonslibrary.github.io/msoanames/MSOA-Names-2.3.csv"
    assert RECEIPT["sha256"] == "87a409877889a9b750f713c240706191fb34fe326233405df9c7da1b64305b63"
    assert (RECEIPT["bytes"], RECEIPT["sourceRows"], RECEIPT["localRows"]) == (663408, 7264, 99)
    assert len(NAMES) == len({row["displayName"] for row in NAMES.values()}) == 99
    assert NAMES["E02001355"] == {"onsName": "Liverpool 009", "displayName": "Walton Hall", "borough": "Liverpool"}
    income = data("affordability")["income"]
    assert set(NAMES) == set(income)
    for prefix, borough, district, neighbourhoods, areas in (
        ("", "Liverpool", "E08000012", 61, 302),
        ("sefton/", "Sefton", "E08000014", 38, 191),
    ):
        expected = {code for code, row in NAMES.items() if row["borough"] == borough}
        assert expected == {code for code, row in income.items() if row["district"] == district}
        assert len(expected) == neighbourhoods
        assert all(income[code]["name"] == NAMES[code]["onsName"] for code in expected)
        life = [row["life"]["m"] for row in data(prefix + "facts")["areas"]]
        assert len(life) == areas and {code for code, _ in life} == expected
        assert all(NAMES[code]["onsName"] == name for code, name in life)


def test_display_mapping_matches_source_and_falls_back_to_official_identity(visit):
    page = visit()
    assert page.evaluate("MSOA_NAMES") == {code: [row["onsName"], row["displayName"]] for code, row in NAMES.items()}
    assert page.evaluate("msoaDisplayName(['E02001355', 'Liverpool 009'])") == "Walton Hall"
    assert page.evaluate("msoaDisplayName(['E02001355', 'Liverpool 999'])") == "Liverpool 999"
    assert page.evaluate("msoaDisplayName(['E02099999', 'Unknown 001'])") == "Unknown 001"
    assert page.evaluate("msoaDisplayName(null)") is None


@pytest.mark.parametrize(
    "route,code,name,width,text_size",
    [
        ("area/E01006609", "E02001355", "Walton Hall", 320, "100%"),
        ("area/E01006609", "E02001355", "Walton Hall", 1280, "100%"),
        ("area/E01006514", "E02001383", "Chinatown, St James & Georgian Quarter", 390, "200%"),
        ("sefton/area/E01006920", "E02001439", "Ainsdale East", 320, "100%"),
    ],
)
def test_area_life_labels_describe_wider_neighbourhood(visit, route, code, name, width, text_size):
    page = visit(f"#/{route}?show=lifeMale", width=width)
    page.evaluate("size => document.documentElement.style.fontSize = size", text_size)
    expect(page.locator(".sheet tr.on small.life")).to_have_text(f"Wider neighbourhood: {name}")
    detail = page.locator(".detail")
    expect(detail).to_contain_text(f"For the wider neighbourhood of {name}")
    expect(detail).to_contain_text("not the small area on the map")
    expect(detail).to_contain_text("95% confidence interval")
    expect(detail).not_to_contain_text(code)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize(
    "prefix,code,name,ons_name,count",
    [
        ("", "E02001355", "Walton Hall", "Liverpool 009", 61),
        ("sefton/", "E02001439", "Ainsdale East", "Sefton 011", 38),
    ],
)
def test_sources_keep_official_codes_and_licence(visit, prefix, code, name, ons_name, count):
    page = visit(f"#/{prefix}sources", width=320)
    detail = page.locator("details").filter(has=page.get_by_text("Wider neighbourhood names", exact=True))
    detail.locator("summary").click()
    expect(detail.get_by_role("link", name="House of Commons Library MSOA Names v2.3, 13 February 2026")).to_have_attribute(
        "href", RECEIPT["source"]
    )
    expect(detail.get_by_role("link", name="Open Parliament Licence v3.0")).to_have_attribute("href", RECEIPT["licence"])
    expect(detail).to_contain_text(RECEIPT["licenceAttribution"])
    expect(detail.locator(".grid tbody tr")).to_have_count(count)
    row = detail.locator(".grid tbody tr").filter(has_text=code)
    expect(row).to_contain_text(name)
    expect(row).to_contain_text(ons_name)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
