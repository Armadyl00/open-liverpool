"""Distances to banks, Post Offices, pharmacies, council libraries, stations and schools, checked against source data."""

import csv
import math
import re
import statistics
import sys
import zipfile

import pytest
from playwright.sync_api import expect
from test_data import ROOT, data
from test_supermarkets import BOROUGHS, compare_postcodes, distances, postcode_rows, said

pytest_plugins = ["test_site"]

KINDS = ["bank", "post", "pharmacy", "library", "rail"]
WORDS = {
    "bank": "bank or building society",
    "post": "Post Office",
    "pharmacy": "pharmacy",
    "library": "council library",
    "rail": "train station",
    "primary": "state primary school",
    "secondary": "state secondary school",
}
CITY_KINDS = KINDS[1:]
DISTANCE_KINDS = KINDS + ["primary", "secondary"]


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def spaced(code):
    return f"{code[:-3]} {code[-3:]}"


def label(kind, place):
    if kind == "rail":
        return place["n"]
    return f"{place['n']}, {'near ' if kind == 'bank' else ''}{spaced(place['at'])}"


@pytest.mark.parametrize("kind", DISTANCE_KINDS)
@pytest.mark.parametrize("name", BOROUGHS)
def test_figures_are_the_middle_postcode(name, kind):
    core, facts, postcodes, points, *_ = BOROUGHS[name]
    codes, places = list(postcodes), facts["services"][kind]
    away = [distances(c, codes, points, places) for c in codes]
    nearest = [min(d) for d in away]
    assert facts["city"][kind] == pytest.approx(statistics.median(nearest), abs=1)
    assert facts["city"][f"{kind}Far"] == round(100 * sum(d > 1000 for d in nearest) / len(nearest))
    assert facts["city"][f"{kind}Count"] == sum(p["in"] for p in places)
    each, wards = [[] for _ in core["areas"]], [[] for _ in core["wards"]]
    for i, c in enumerate(codes):
        area, *ward = postcodes[c]
        each[area].append(i)
        wards[ward[0] if ward else core["areas"][area]["w"]].append(i)
    for x, some in zip([*facts["areas"], *facts["wards"]], [*each, *wards], strict=True):
        assert x[kind] == pytest.approx(statistics.median(nearest[i] for i in some), abs=1)
    for x, some in list(zip(facts["areas"], each, strict=True))[::15]:
        for j, metres in x["near"][kind]:
            assert metres == pytest.approx(statistics.median(away[i][j] for i in some), abs=1)


@pytest.mark.parametrize("name", BOROUGHS)
def test_every_listed_place_in_the_borough_is_shown(name):
    _, facts, postcodes, *_ = BOROUGHS[name]
    here = lambda r: r["postcode"].replace(" ", "") in postcodes
    shown = lambda kind: sorted(p["at"] for p in facts["services"][kind] if p["in"])
    offices, pharmacies = raw("post_offices.csv"), raw("pharmacies.csv")
    assert any("Drop + Collect" in r["name"] for r in offices if here(r))
    code = lambda r: r["postcode"].replace(" ", "")
    assert shown("post") == sorted(code(r) for r in offices if here(r) and "Drop + Collect" not in r["name"])
    assert shown("pharmacy") == sorted(code(r) for r in pharmacies if here(r))
    assert not any("Drop" in p["n"] for p in facts["services"]["post"])
    assert len(shown("library")) == {"Liverpool": 14, "Sefton": 6}[name]


def test_online_pharmacies_and_appliance_suppliers_are_left_out():
    names = {r["name"] for r in raw("pharmacies.csv")}
    assert "BOOTS" in names
    assert not names & {"WOOLLEYS INTERNET PHARMACY", "PRACTICE PHARMACY DIRECT", "INSTANT-PHARMA", "BULLENS"}


def test_banks_are_where_openstreetmap_has_them():
    for _, facts, *_ in BOROUGHS.values():
        mapped = sorted((b["n"].replace("'", "’"), b["x"], b["y"]) for b in facts["banks"])
        listed = sorted((p["n"], p["x"], p["y"]) for p in facts["services"]["bank"] if p["in"])
        assert len(mapped) == len(listed)
        for (n, x, y), (m, v, w) in zip(mapped, listed, strict=True):
            assert n == m and math.hypot(x - v, y - w) < 6  # two metres, in map pixels


def test_names_are_tidy():
    for _, facts, *_ in BOROUGHS.values():
        for kind in KINDS:
            for p in facts["services"][kind]:
                if kind != "rail":
                    assert re.fullmatch(r"(L|PR|WA|WN)\d+[A-Z]{2}", p["at"])
                assert not re.search(r"'|’S\b|\bMc[a-z]|\bAnd\b|  ", p["n"]), p["n"]


def test_the_quarters_of_the_nhs_year():
    sys.path.insert(0, str(ROOT / "pipeline"))
    fetch = pytest.importorskip("fetch")
    ends = [fetch.quarter_end(f"202627q{q}") for q in (1, 2, 3, 4)]
    assert ends == ["2026-06", "2026-09", "2026-12", "2027-03"]


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("kind", CITY_KINDS)
@pytest.mark.parametrize("name", BOROUGHS)
def test_the_borough_page(visit, name, kind, width):
    facts = BOROUGHS[name][1]
    page = visit(f"#/{'' if name == 'Liverpool' else 'sefton/'}?show={kind}", width=width)
    near = 100 - facts["city"][f"{kind}Far"]
    expect(page.locator(".headline")).to_have_text(
        f"{near}% of {name} postcodes are within 1 km of a {WORDS[kind]}, in a straight line"
    )
    inside = [p for p in facts["services"][kind] if p["in"]]
    expect(page.locator(".home .map svg path[fill='#23303a']")).to_have_count(len(inside))
    expect(page.locator(".chart")).to_contain_text(f"There are {len(inside)}.")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("kind", DISTANCE_KINDS)
def test_a_postcode_gets_its_own_distances(visit, kind, width):
    _, facts, postcodes, points, *_ = BOROUGHS["Liverpool"]
    codes, places = list(postcodes), facts["services"][kind]
    code = max(codes[::50], key=lambda c: min(distances(c, codes, points, places)))
    away = distances(code, codes, points, places)
    order = sorted(range(len(places)), key=away.__getitem__)
    page = visit(width=width)
    page.get_by_role("combobox").fill(spaced(code))
    page.keyboard.press("Enter")
    page.get_by_role("tab", name="Local").click()
    row = page.locator(f".sheet tr[data-key={kind}]")
    expect(row).to_contain_text(f"From {spaced(code)}")
    expect(row.locator(".here")).to_have_text(said(away[order[0]]))
    row.get_by_role("button").click()
    first = places[order[0]]
    expect(page.locator(".detail h2")).to_have_text(f"{said(away[order[0]])} from {spaced(code)} to {label(kind, first)}")
    expected = []
    for index in order[:3]:
        place = places[index]
        notes = " · ".join(place.get("notes", []))
        expected.append(label(kind, place) + (f"\n{notes}" if notes else ""))
    assert page.locator(".detail .grid tbody th").all_inner_texts() == expected
    assert code not in page.url
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("kind", DISTANCE_KINDS)
def test_an_area_and_a_ward(visit, kind):
    core, facts, *_ = BOROUGHS["Sefton"]
    a, x = core["areas"][40], facts["areas"][40]
    page = visit(f"#/sefton/area/{a['c']}?show={kind}")
    expect(page.locator(".detail h2")).to_have_text(f"Typically {said(x[kind])} to the nearest {WORDS[kind]}")
    expect(page.locator(".detail .grid tbody tr")).to_have_count(3)
    page = visit(f"#/sefton/ward/{core['wards'][a['w']]['c']}?show={kind}")
    expect(page.locator(".sentence")).to_contain_text(said(facts["wards"][a["w"]][kind]))


def test_compare_uses_each_postcodes_own_distance(visit):
    _, facts, postcodes, points, *_ = BOROUGHS["Liverpool"]
    page = visit()
    pair = "L24 5RJ", "L12 4ZN"
    compare_postcodes(page, *pair)
    for kind in DISTANCE_KINDS:
        page.locator("#show").select_option(kind)
        for code in pair:
            away = min(distances(code.replace(" ", ""), list(postcodes), points, facts["services"][kind]))
            expect(page.locator(".charts")).to_contain_text(said(away))
            expect(page.locator(".charts")).to_contain_text(f"from {code}")


def test_the_bank_distance_opens_the_bank_page_for_a_whole_borough(visit):
    page = visit("#/?show=bank")
    expect(page.locator(".headline")).to_contain_text("banks in")
    assert data("facts")["city"]["banksEngland"]


@pytest.mark.parametrize("missing", ["points", "floodrisk"])
def test_postcode_distances_and_flood_risk_load_independently(visit, missing):
    page = visit(width=390)
    page.evaluate(
        """missing => {
        const load = OL.load;
        OL.load = (name, ...rest) => name.endsWith(missing) ? Promise.reject() : load(name, ...rest);
    }""",
        missing,
    )
    page.get_by_role("combobox").fill("L24 5RJ")
    page.keyboard.press("Enter")
    page.get_by_role("tab", name="Local").click()
    expect(page.locator("tr[data-key=post]")).to_contain_text(
        "From L24 5RJ" if missing == "floodrisk" else "Typical for this area"
    )
    page.get_by_role("tab", name="Homes").click()
    page.locator("tr[data-key=flood] button").click()
    expect(page.locator(".detail")).to_contain_text(
        "could not be loaded" if missing == "floodrisk" else "risk of flooding at L24 5RJ"
    )


@pytest.mark.parametrize("name", BOROUGHS)
def test_nearest_station_from_source_coordinates(name):
    _, facts, codes, points, files, _ = BOROUGHS[name]
    stations = raw("stations.csv")
    latest = max(key for key in stations[0] if re.fullmatch(r"\d{4}/\d{2}", key))
    assert facts["city"]["stationYears"][-1][0] == latest
    eligible = {
        r["station"].removesuffix(" (Merseyside)"): (int(r["easting"]), int(r["northing"]))
        for r in stations
        if r["council"] not in {"Wirral", "Cheshire West and Chester", "Blackpool", "Fylde"}
        and r[latest] != "[z]"
        and int(r[latest]) > 0
    }
    places = facts["services"]["rail"]
    assert all(s["n"] in eligible for s in places)
    assert {s["n"] for s in places if s["in"]} == {s["n"] for s in facts["stations"]}
    with zipfile.ZipFile(ROOT / "raw/codepo.zip") as z:
        grid = {r[0].replace(" ", ""): (int(r[2]), int(r[3])) for r in postcode_rows(z, files) if r[0].replace(" ", "") in codes}
    outside = 0
    for i, code in enumerate(codes):
        x, y = (int(points[6 * i + k : 6 * i + k + 3], 36) for k in (0, 3))
        nearest = min(places, key=lambda s: math.hypot(x - s["e"], y - s["s"]))
        outside += not nearest["in"]
        actual = math.hypot(x - nearest["e"], y - nearest["s"])
        expected = min(math.dist(grid[code], location) for location in eligible.values())
        assert actual == pytest.approx(expected, abs=1), code
    assert outside > 0


@pytest.mark.parametrize("name,postcode", [("Liverpool", "L12 4ZN"), ("Sefton", "PR8 1RH")])
def test_schools_from_postcode(visit, name, postcode):
    _, facts, _, _, files, _ = BOROUGHS[name]
    schools = raw("schools.csv")
    with zipfile.ZipFile(ROOT / "raw/codepo.zip") as z:
        row = next(r for r in postcode_rows(z, files) if r[0].replace(" ", "") == postcode.replace(" ", ""))
    origin = int(row[2]), int(row[3])
    page = visit(width=390)
    page.get_by_role("combobox").fill(postcode)
    page.keyboard.press("Enter")
    page.get_by_role("tab", name="Local").click()
    for phase in ("Primary", "Secondary"):
        eligible = [
            s
            for s in schools
            if s["PhaseOfEducation (name)"] in (phase, "All-through")
            and s["EstablishmentTypeGroup (name)"] not in ("Independent schools", "Online provider")
        ]

        def metres(s):
            return math.dist(origin, (int(s["Easting"]), int(s["Northing"])))

        first = min(eligible, key=metres)
        page.locator(f".sheet tr[data-key={phase.lower()}] button").click()
        expect(page.locator(".detail h2")).to_contain_text(
            f"{said(metres(first))} from {postcode} to {first['EstablishmentName']}"
        )
        expect(page.locator(".detail")).to_contain_text("catchment")
        assert any(not s["in"] for s in facts["services"][phase.lower()])
    independent = [s for s in schools if s["council"] == name and s["EstablishmentTypeGroup (name)"] == "Independent schools"]
    assert {s["n"] for s in facts["independent"]} == {s["EstablishmentName"] for s in independent}
    assert not {s["URN"] for s in independent} & {s["urn"] for s in facts["schools"] + facts["otherSchools"]}


@pytest.mark.parametrize("prefix,count", [("", 9), ("sefton/", 2)])
@pytest.mark.parametrize("width", [390, 1280])
def test_independent_school_list(visit, prefix, count, width):
    page = visit(f"#/{prefix}?show=schools", width=width)
    page.get_by_text("Independent schools in", exact=False).first.click()
    expect(page.locator(".chart details tbody tr")).to_have_count(count)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
