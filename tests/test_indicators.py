"""Cross-check dated neighbourhood indicators against published examples and geographic coverage."""

import pytest
from playwright.sync_api import expect
from test_data import data
from test_site import look_up

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_indicator_coverage(prefix):
    indicators = data(prefix + "indicators")
    facts = data(prefix + "facts")
    assert set(indicators["areas"]) == {a["c"] for a in data(prefix + "core")["areas"]}
    assert set(indicators["schools"]) == {s["urn"] for s in facts["schools"] + facts["otherSchools"]}
    for no2, pm, *trips in indicators["areas"].values():
        assert 0 < no2 < 50 and 0 < pm < 20 and len(trips) == 3 and min(trips) >= 0
    assert indicators["rent"] == ([944, 626, 819, 1001, 1422] if prefix else [922, 692, 846, 975, 1307])


def test_official_examples():
    values = data("indicators")
    assert values["schools"]["104516"] == {"ks2": 55, "absence": 4.9}
    area = next(a for a in data("core")["areas"] if a["n"] == "Steers Croft")
    assert values["areas"][area["c"]][0] == 12.7


@pytest.mark.parametrize("width", [390, 1366])
def test_local_indicators(visit, width):
    page = visit(width=width)
    look_up(page, "Penny Lane")
    page.get_by_role("tab", name="Homes", exact=True).first.click()
    rent = page.locator(".indicators .local-stats")
    expect(rent.locator("dt")).to_have_text(
        ["Average monthly rent", "1 bedroom", "2 bedrooms", "3 bedrooms", "4 bedrooms or more"]
    )
    expect(rent.locator("dd")).to_have_text(["£922", "£692", "£846", "£975", "£1,307"])
    expect(page.locator(".housing-affordability")).to_have_count(1)
    expect(page.locator(".housing-affordability")).to_contain_text("4.73")
    expect(page.locator(".lha-rates")).to_have_count(1)
    page.get_by_role("tab", name="Local", exact=True).first.click()
    expect(page.locator(".indicators")).to_contain_text("14.3 µg/m³")
    expect(page.locator(".indicators .local-stats").first.locator("dt")).to_have_text(["Weekday", "Saturday", "Sunday"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [320, 390, 1366])
def test_sefton_rents_are_separate_monthly_figures(visit, width):
    code = data("sefton/core")["areas"][0]["c"]
    page = visit(f"#/sefton/area/{code}", width=width)
    page.get_by_role("tab", name="Homes", exact=True).first.click()
    rent = page.locator(".indicators .local-stats")
    expect(page.locator(".indicators h2")).to_have_text("Private rents in Sefton")
    expect(rent.locator("dt")).to_have_text(
        ["Average monthly rent", "1 bedroom", "2 bedrooms", "3 bedrooms", "4 bedrooms or more"]
    )
    expect(rent.locator("dd")).to_have_text(["£944", "£626", "£819", "£1,001", "£1,422"])
    expect(page.locator(".indicators .cap")).to_contain_text("November 2026. New and existing tenancies")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_school_results_follow_the_school(visit):
    page = visit("#/?show=ofsted")
    entry = page.evaluate("ofstedEntry(inspectedSchools().find(s => s.urn === '104516'))")
    assert "Banks Road Primary" in entry
    assert "55%" in entry and "4.9%" in entry
    assert "Attainment 8" not in entry
