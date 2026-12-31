"""The ONS wider-neighbourhood life expectancy join and its presentation."""

import pytest
from facts import life_values
from playwright.sync_api import expect
from test_data import core, data, facts
from test_site import server as server
from test_site import visit as visit


def source_row(code, sex, value, low, high, imputed=0):
    return {
        "Period": "2019 to 2023",
        "Area code": code,
        "Area name": "Example 001",
        "Sex": sex,
        "LE": str(value),
        "LCI": str(low),
        "UCI": str(high),
        "LE imputed": str(imputed),
    }


def test_imputation_flag_and_confidence_interval_are_kept():
    rows = [source_row("E02000001", "Male", 75.94, 74.26, 77.72, 1)]
    assert life_values(rows)["E02000001", "Male"] == [75.9, 74.3, 77.7, 1]


def test_implausible_value_is_omitted_without_losing_the_other_sex():
    rows = [
        source_row("E02000001", "Male", 97.1, 76.6, 117.5),
        source_row("E02000001", "Female", 82.1, 80.2, 84.0),
    ]
    found = life_values(rows, unreliable={("E02000001", "Male")})
    assert found["E02000001", "Male"] is None
    assert found["E02000001", "Female"] == [82.1, 80.2, 84.0, 0]


@pytest.mark.parametrize(
    "place, neighbourhoods, flagged, male, female",
    [
        ("", 61, 2, [75.8, 75.5, 76.0, 0], [79.8, 79.5, 80.0, 0]),
        ("sefton/", 38, 1, [77.9, 77.6, 78.3, 0], [81.9, 81.5, 82.2, 0]),
    ],
)
def test_every_area_joins_to_one_msoa(place, neighbourhoods, flagged, male, female):
    found = data(f"{place}facts")
    msoas = {x["life"]["m"][0] for x in found["areas"]}
    assert len(msoas) == neighbourhoods
    imputed = set()
    for x in found["areas"]:
        code, name = x["life"]["m"]
        assert code.startswith("E020") and name.startswith(("Liverpool ", "Sefton "))
        for sex in ("male", "female"):
            value, low, high, count = x["life"][sex]
            assert 0 < low <= value <= high and isinstance(count, int)
            if count:
                imputed.add((code, sex))
    assert len(imputed) == flagged
    assert found["city"]["life"] == {"male": male, "female": female}
    assert found["city"]["lifeEngland"] == {
        "male": [79.1, 79.1, 79.2, 0],
        "female": [83.0, 83.0, 83.1, 0],
    }
    assert all("life" not in ward for ward in found["wards"])


def test_life_expectancy_has_no_borough_map_topic(visit):
    page = visit()
    assert page.locator('.index a[href*="show=life"]').count() == 0


@pytest.mark.parametrize("width, text_size", [(1280, "100%"), (390, "100%"), (390, "200%")])
def test_area_and_compare_show_the_wider_neighbourhood(visit, width, text_size):
    first, second = (area["c"] for area in core["areas"][:2])
    page = visit(f"#/area/{first}?show=lifeMale", width=width)
    page.evaluate("size => document.documentElement.style.fontSize = size", text_size)
    detail = page.locator(".detail")
    expect(page.locator(".sheet tr.on")).to_contain_text("Male life expectancy")
    expect(detail).to_contain_text("For the wider neighbourhood")
    expect(detail).to_contain_text("95% confidence interval")
    expect(detail).to_contain_text("Liverpool")
    expect(detail).to_contain_text("England")
    expect(detail).to_contain_text("not a prediction for a baby born there")
    expect(page.locator(".shade")).to_be_hidden()
    overflow = page.evaluate(
        """[...document.querySelectorAll('#part *, .title *')]
        .filter(e => e.getBoundingClientRect().right > innerWidth + 1)
        .map(e => `${e.tagName}.${e.className}: ${e.textContent.slice(0, 100)}`)"""
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), overflow

    page = visit(f"#/compare/{first}/{second}?show=lifeFemale", width=width)
    page.evaluate("size => document.documentElement.style.fontSize = size", text_size)
    charts = page.locator(".pair.charts")
    expect(charts).to_contain_text("For the wider neighbourhood")
    expect(charts).to_contain_text("95% confidence interval")
    expect(charts).to_contain_text("England")
    page.locator(".diff + button").click()
    expect(page.locator(".diff").get_by_role("row", name="Female life expectancy")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_an_imputed_estimate_says_so(visit):
    i = next(i for i, x in enumerate(facts["areas"]) if x["life"]["male"][3])
    page = visit(f"#/area/{core['areas'][i]['c']}?show=lifeMale")
    expect(page.locator(".detail")).to_contain_text("ONS imputed underlying population or deaths data for 1 age group")


def test_cross_borough_compare_uses_each_areas_own_borough(visit):
    liverpool = core["areas"][0]["c"]
    sefton = data("sefton/core")["areas"][0]["c"]
    page = visit(f"#/compare/{liverpool}/{sefton}?show=lifeMale")
    charts = page.locator(".pair.charts > div")
    expect(charts.nth(0)).to_contain_text("Liverpool")
    expect(charts.nth(1)).to_contain_text("Sefton")
    male = data("sefton/facts")["city"]["life"]["male"][0]
    expect(charts.nth(1)).to_contain_text(f"{male:.1f} years")


@pytest.mark.parametrize("prefix,name", [("", "Liverpool"), ("sefton/", "Sefton")])
def test_ward_explains_borough_life_expectancy(visit, prefix, name):
    code = data(prefix + "core")["wards"][0]["c"]
    page = visit(f"#/{prefix}ward/{code}", width=390)
    page.get_by_role("tab", name="People").click()
    panel = page.locator(".ward-life")
    expect(panel).to_contain_text(f"Life expectancy in {name}")
    expect(panel).to_contain_text("whole borough")
    for value, low, high, _ in data(prefix + "facts")["city"]["life"].values():
        expect(panel).to_contain_text(f"{value:.1f} years (95% confidence interval: {low:.1f} to {high:.1f} years)")
    page.get_by_role("tab", name="Homes").click()
    expect(panel).to_have_count(0)
