"""Road injuries: Department for Transport records, counted for each borough, area and ward."""

import csv
import json

import pytest
from playwright.sync_api import expect
from test_data import ROOT, data

pytest_plugins = ["test_site"]

PLACES = {"Liverpool": "", "Sefton": "sefton/"}
FACTS = {name: data(path + "facts") for name, path in PLACES.items()}
CORE = {name: data(path + "core") for name, path in PLACES.items()}


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("name", PLACES)
def test_borough_totals_match_the_records(name):
    city, found = FACTS[name]["city"], [r for r in raw("roads.csv") if r["council"] == name]
    assert city["hurt"] == len(found) == {"Liverpool": 3262, "Sefton": 1236}[name]
    assert city["killed"] == sum(r["severity"] == "1" for r in found) == {"Liverpool": 17, "Sefton": 11}[name]
    assert city["hurtBadly"] == sum(r["severity"] in "12" for r in found)
    assert city["hurtChildren"] == sum(r["child"] == "1" for r in found)
    assert city["hurtWho"][1] == sum(r["type"] == "0" for r in found)  # on foot
    assert city["hurtWho"][4] == sum(r["escooter"] == "1" for r in found)
    assert city["hurtWho"][7] < city["hurt"] / 50  # few are left unexplained
    assert sum(n for _, n in city["hurtYears"]) == sum(city["hurtWho"]) == city["hurt"]
    assert sum(city["hurtBadlyWho"]) == city["hurtBadly"]
    assert city["hurtBadlyWho"][1] == sum(r["type"] == "0" and r["severity"] in "12" for r in found)
    assert sum(city["hurtHours"]) == city["hurt"]
    assert len(FACTS[name]["roads"]) <= len({r["collision"] for r in found if r["severity"] in "12"})


@pytest.mark.parametrize("name", PLACES)
def test_areas_count_everyone_in_them_or_on_their_edge(name):
    shapely = pytest.importorskip("shapely")
    found = [r for r in raw("roads.csv") if r["council"] == name]
    shapes = json.loads((ROOT / "raw/lsoa_bng.json").read_text())["features"]
    shapes = {f["properties"]["LSOA21CD"]: shapely.geometry.shape(f["geometry"]).buffer(20) for f in shapes}
    spots = [(shapely.Point(float(r["easting"]), float(r["northing"])), r["severity"]) for r in found]
    for a, x in list(zip(CORE[name]["areas"], FACTS[name]["areas"], strict=True))[::12]:
        here = [severity for p, severity in spots if shapes[a["c"]].contains(p)]
        assert abs(x["hurt"] - len(here)) <= 1, a["n"]  # a buffered corner is drawn with short straight lines
        assert abs(x["hurtBadly"] - sum(s in "12" for s in here)) <= 1
    for x in [*FACTS[name]["areas"], *FACTS[name]["wards"]]:
        assert sum(x["hurtWho"]) == x["hurt"]


@pytest.mark.parametrize("name", PLACES)
def test_a_ward_is_between_its_biggest_area_and_the_borough(name):
    facts = FACTS[name]
    assert sum(w["hurt"] for w in facts["wards"]) >= facts["city"]["hurt"] - 5
    for w in facts["wards"]:
        whole = [facts["areas"][i]["hurt"] for i, partly in w["areas"] if not partly]
        assert max(whole, default=0) <= w["hurt"] < facts["city"]["hurt"]


@pytest.mark.parametrize("name", PLACES)
def test_schools_nearby(name):
    schools = {r["URN"]: r for r in raw("schools.csv")}
    found = [r for r in raw("roads.csv") if r["council"] == name]

    def near(urn):
        e, n = int(schools[urn]["Easting"]), int(schools[urn]["Northing"])
        return {i for i, r in enumerate(found) if (float(r["easting"]) - e) ** 2 + (float(r["northing"]) - n) ** 2 <= 200**2}

    by_school = {
        urn: near(urn)
        for urn, s in schools.items()
        if s["PhaseOfEducation (name)"] in ("Primary", "Secondary", "All-through")
        and s["EstablishmentTypeGroup (name)"] in ("Academies", "Local authority maintained schools", "Free Schools")
        and s["Easting"]
        and s["Northing"]
    }
    if name == "Liverpool":
        old = set().union(*(by_school[s["urn"]] for s in FACTS[name]["schools"]))
        assert [len(by_school[u] - old) for u in ("152032", "152406", "152623", "152871")] == [1, 1, 1, 6]
    assert FACTS[name]["city"]["hurtNearSchool"] == len(set().union(*by_school.values()))
    top = FACTS[name]["city"]["hurtSchools"]
    assert [n for *_, n in top] == sorted(map(len, by_school.values()), reverse=True)[:5]
    assert all(len(by_school[urn]) == n for _, urn, n in top)


def test_nothing_about_a_person_or_a_date_is_published():
    for facts in FACTS.values():
        assert all(len(spot) == 2 for spot in facts["roads"])
        for x in [*facts["areas"], *facts["wards"]]:  # severity by travel could describe one person here
            assert {k for k in x if k.startswith("hurt") or k == "killed"} == {"hurt", "hurtBadly", "hurtWho"}
            assert all(isinstance(n, int) for n in x["hurtWho"])
        text = json.dumps(facts)
        assert not any(r["collision"] in text for r in raw("roads.csv")[::50])


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("name", PLACES)
def test_the_city_page(visit, name, width):
    city = FACTS[name]["city"]
    page = visit(f"#/{PLACES[name]}?show=hurt", width=width)
    expect(page.locator(".headline")).to_have_text(
        f"Police recorded {city['hurt']:,} people hurt on {name}’s roads from 2023 to 2025"
    )
    expect(page.locator(".explain")).to_contain_text(f"{city['killed']} were killed")
    expect(page.locator(".explain")).to_contain_text(
        f"{city['hurtBadlyWho'][1]} of those were walking, more than any other group"
    )
    assert city["hurtBadlyWho"][1] == max(city["hurtBadlyWho"])
    expect(page.locator(".mapkey")).to_contain_text("Dots are where someone was killed or seriously hurt")
    expect(page.locator(".home .map svg path[fill='#23303a']")).to_have_count(len(FACTS[name]["roads"]))
    expect(page.locator(".lists")).to_contain_text(city["hurtSchools"][0][0])
    expect(page.locator(".chart").get_by_role("row", name="Walking")).to_contain_text(str(city["hurtBadlyWho"][1]))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_an_area_and_a_ward(visit):
    core, facts = CORE["Liverpool"], FACTS["Liverpool"]
    i = max(range(302), key=lambda i: facts["areas"][i]["hurt"])
    page = visit(f"#/area/{core['areas'][i]['c']}?show=hurt")
    expect(page.locator(".detail h2")).to_have_text(f"{facts['areas'][i]['hurt']} people hurt on the roads in three years")
    expect(page.locator(".detail")).to_contain_text("around its edge")
    expect(page.locator(".detail thead")).not_to_contain_text("seriously")
    page = visit(f"#/ward/{core['wards'][5]['c']}?show=hurt")
    expect(page.locator(".sentence")).to_contain_text(f"{facts['wards'][5]['hurt']} people hurt")


# DfT STATS20, casualty type (p.49). Recounted from 2023–25 collision/casualty
# records by ONS district, e-scooter flag first, KSI = severity 1 or 2.
# https://www.gov.uk/government/statistical-data-sets/road-safety-open-data
@pytest.mark.parametrize(
    "name,all_users,ksi",
    [
        ("Liverpool", [1300, 1038, 457, 223, 108, 69, 45, 22], [113, 277, 118, 81, 33, 6, 5, 4]),
        ("Sefton", [632, 234, 216, 86, 8, 26, 23, 11], [62, 69, 52, 37, 5, 9, 1, 3]),
    ],
)
def test_published_road_users(name, all_users, ksi):
    city = FACTS[name]["city"]
    assert city["hurtWho"] == all_users
    assert city["hurtBadlyWho"] == ksi


def test_road_user_codes():
    from facts import road_user

    for index, codes in enumerate(((8, 9), (0,), (1,), (2, 3, 4, 5, 23, 97), (), (10, 11), (19, 20, 21, 98), (-1, 22, 33, 90))):
        for code in codes:
            assert road_user({"type": str(code), "escooter": "0"}) == index
            assert road_user({"type": str(code), "escooter": "1"}) == 4
