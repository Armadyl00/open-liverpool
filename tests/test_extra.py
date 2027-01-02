"""Ofsted results, broadband and flood risk, counted again from the downloaded files."""

import csv
import re
from collections import defaultdict

import pytest
from playwright.sync_api import expect
from test_data import ROOT, core, facts, postcodes
from test_site import pick

pytest_plugins = ["test_site"]
SCHOOLS = facts["schools"] + facts["otherSchools"]


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("Local authority", "Liverpool") == "Liverpool"]


def test_broadband_matches_ofcoms_total_for_liverpool():
    codes = {a["c"] for a in core["areas"]}
    rows = [r for r in raw("broadband.csv") if r["lsoa"] in codes]
    assert len(rows) == 1624
    homes, gigabit = (sum(int(r[k]) for r in rows) for k in ("homes", "gigabit"))
    city = facts["city"]
    assert homes == city["online"][0] == 219647  # the figure in Ofcom's own file for the council
    assert city["giga"] == round(100 * gigabit / homes, 1) == 92.5
    each = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        for i, k in enumerate(("homes", "gigabit", "under_30")):
            each[r["lsoa"]][i] += int(r[k])
    for a, x in zip(core["areas"], facts["areas"], strict=True):
        homes, gigabit, slow = each[a["c"]]
        assert x["online"][:2] == [homes, slow] and x["giga"] == pytest.approx(100 * gigabit / homes, abs=0.1)
        assert (x["giga"] == 100) == (gigabit == homes)


def test_flood_risk_uses_official_wards():
    wards, areas, found = [[0, 0, 0] for _ in range(64)], [[0, 0, 0] for _ in range(302)], 0
    for r in raw("flood.csv"):
        place = postcodes.get(r["Postcode"].replace(" ", ""))
        if not place:
            continue
        found += 1
        ward = place[1] if len(place) > 1 else core["areas"][place[0]]["w"]
        for i, k in enumerate(("HIGH_CNT", "MED_CNT", "LOW_CNT")):
            areas[place[0]][i] += int(r[k])
            wards[ward][i] += int(r[k])
        assert r["GWTR_RISK"] == "Unlikely"  # the site doesn't mention groundwater, so this must stay true
    assert [x["risk"] for x in facts["areas"]] == areas and [x["risk"] for x in facts["wards"]] == wards
    assert facts["city"]["risk"] == [sum(x) for x in zip(*areas)]
    assert all(x["flood"] == sum(x["risk"][:2]) for x in [facts["city"], *facts["areas"], *facts["wards"]])
    missing = f"{len(postcodes) - found} of the {len(postcodes):,}"
    assert missing in (ROOT / "site/js/measures.js").read_text(encoding="utf-8")


def test_each_school_has_its_latest_inspection():
    rows = {r["URN"]: r for r in raw("ofsted.csv")}
    text = lambda d: "/".join(reversed(d.split("-")))
    dates = [
        "Inspection start date",
        "Inspection start date of latest OEIF graded inspection",
        "Date of latest ungraded inspection",
    ]
    register = {r["URN"]: r for r in raw("schools.csv") if r["council"] == "Liverpool"}
    mainstream = {
        urn
        for urn, r in register.items()
        if r["PhaseOfEducation (name)"] in ("Primary", "Secondary", "All-through")
        and r["EstablishmentTypeGroup (name)"] in ("Academies", "Free Schools", "Local authority maintained schools")
    }
    assert sorted((rows.keys() & register.keys()) | mainstream) == sorted(s["urn"] for s in SCHOOLS)
    for s in SCHOOLS:
        if s["urn"] not in rows:
            assert s["ofsted"] is None
            continue
        r, o = rows[s["urn"]], s["ofsted"]
        if not o:
            assert not any(r[k] for k in dates), s["n"]
            continue
        assert r[dates[o["k"]]] == text(o["d"])
        said = dates if r["Ungraded inspection overall outcome"] else dates[:2]  # a visit can be listed without a result
        assert o["d"] == max("-".join(reversed(r[k].split("/"))) for k in said if r[k]), s["n"]
        if o["k"] == 0:  # every grade on the report card is shown, and nothing else
            graded = {k: v for k, v in r.items() if v in {g for g, _ in o["r"]} and v}
            assert sum(len(re.split(", ", areas)) for _, areas in o["r"]) == len(graded) >= 6
            assert r["Safeguarding standards"] == "Met"  # the site doesn't mention it, so this must stay true


def test_schools_in_a_category_of_concern_say_so():
    marked = {s["n"]: s["ofsted"]["c"] for s in SCHOOLS if s["ofsted"] and s["ofsted"]["c"]}
    concern = [r for r in raw("ofsted.csv") if r["Most recent category of concern"]]
    assert set(marked) == {s["n"] for s in SCHOOLS if s["urn"] in {r["URN"] for r in concern}}
    assert set(marked.values()) <= {"In special measures", "Requires significant improvement", "Serious weaknesses"}


def test_topics_on_the_city_map(visit):
    page = visit("#/?show=price")
    pick(page, "giga")
    expect(page.locator(".headline")).to_have_text("93% of Liverpool homes could get gigabit broadband")
    pick(page, "flood")
    expect(page.locator(".headline")).to_contain_text("12,111 Liverpool addresses")
    expect(page.locator(".explain a")).to_have_attribute("href", "https://www.gov.uk/check-long-term-flood-risk")
    pick(page, "ofsted")
    expect(page.locator(".headline")).to_contain_text(
        f"{sum(bool(s['ofsted']) for s in SCHOOLS)} of {len(SCHOOLS)} state schools"
    )
    fills = page.locator(".home .map path.leaflet-interactive").evaluate_all("(all) => all.map((p) => p.getAttribute('fill'))")
    assert len(fills) == len(SCHOOLS) and len(set(fills)) == 1  # never coloured by grade
    expect(page.locator(".finder")).to_be_hidden()
    schools = page.locator(".ofsted li")
    expect(schools.locator("visible=true").locator("h3")).to_have_count(12)
    page.get_by_role("button", name=f"Show all {len(SCHOOLS)}").click()
    names = schools.locator("h3").all_inner_texts()
    plain = lambda n: re.sub(r"[^a-z]", "", n.lower())
    assert sorted(names) == sorted(s["n"] for s in SCHOOLS) and plain(names[0])[0] == "a" and plain(names[-1])[0] == "w"


def test_choosing_a_kind_of_school(visit):
    page = visit("#/?show=ofsted")
    main = ("Primary", "Secondary", "All-through")
    kinds = {
        "Primary": [s for s in SCHOOLS if s["k"] in ("Primary", "All-through")],
        "Secondary": [s for s in SCHOOLS if s["k"] in ("Secondary", "All-through")],
        "Special and other": [s for s in SCHOOLS if s["k"] not in main],
        "All": SCHOOLS,
    }
    for kind, found in kinds.items():
        button = page.locator(".pick").get_by_role("button", name=kind, exact=True)
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".ofsted li")).to_have_count(len(found))
        expect(page.locator(".home .map path.leaflet-interactive")).to_have_count(len(found))
        assert sorted(page.locator(".ofsted h3").all_text_contents()) == sorted(s["n"] for s in found)
    expect(page.locator(".mapkey")).to_contain_text("Bigger dots are secondary schools")
    pick(page, "price")
    expect(page.locator(".home .map path.leaflet-interactive")).to_have_count(0)


def test_a_ward_with_only_a_special_or_nursery_school(visit):
    """These have no published pupil numbers, so there is a result but no table of meals."""
    counted = {s["w"] for s in facts["schools"]}
    s = next(s for s in facts["otherSchools"] if s["w"] not in counted)
    page = visit(f"#/area/{next(a['c'] for a in core['areas'] if a['w'] == s['w'])}?show=schools")
    expect(page.locator(".detail .ofsted")).to_contain_text(s["n"])
    expect(page.locator(".detail .grid")).to_have_count(0)


@pytest.mark.parametrize("width", [390, 1280])
def test_street_page(visit, width):
    i = next(i for i, a in enumerate(core["areas"]) if any(s["w"] == a["w"] for s in facts["schools"]))
    a, x = core["areas"][i], facts["areas"][i]
    page = visit(f"#/area/{a['c']}?show=flood", width=width)
    expect(page.locator(".detail h2")).to_contain_text("medium or high risk of flooding")
    expect(page.locator(".detail .grid tbody td").first).to_have_text(f"{x['risk'][0]:,}")
    page.locator("tr[data-key=giga] button").click()
    expect(page.locator(".detail h2")).to_contain_text("could get gigabit broadband")
    page.get_by_role("tab", name="Local").click()
    page.locator("tr[data-key=schools] button").click()
    expect(page.locator(".ofsted li")).to_have_count(sum(s["w"] == a["w"] for s in SCHOOLS))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_every_area_and_ward_can_show_them(visit):
    page = visit()
    empty = page.evaluate("""() => [...core.areas, ...core.wards].flatMap((p) => ["giga", "flood"]
        .filter((k) => !/^[\\d,.]+%?$|^Over 99%$|^Under 0.1$/.test(show(k, get(p, k)))).map((k) => [p.n, k]))""")
    assert empty == []


def test_front_page_figures(visit):
    page = visit()
    figures = {
        "Gigabit broadband": "93% of homes",
        "Flood risk": "12,111 addresses",
        "Ofsted results": f"{sum(bool(s['ofsted']) for s in SCHOOLS)} schools",
        "Unemployment benefit claimants": "per 100 residents aged 16–64",
    }
    for name, said in figures.items():
        expect(page.locator(".index a", has_text=name)).to_contain_text(said)


def test_school_cohorts(visit):
    page = visit("#/?show=schools")
    expect(page.locator(".lists")).to_contain_text("Most unfilled places in May 2025")
    expect(page.locator(".headline")).to_contain_text("34.3%")
    page.get_by_role("button", name="Show all 142 schools").click()
    row = page.locator("tr").filter(has_text="Matthew Arnold Primary")
    expect(row).to_contain_text("51.1%")
    expect(row).to_contain_text("141 of 276")
    expect(row).to_contain_text("204 / 210")
    expect(page.locator("tr").filter(has_text="Holly Lodge Girls")).to_contain_text("986 / 1,200")


@pytest.mark.parametrize("route", ["area", "ward"])
def test_school_roll_on_mobile(visit, route):
    school = next(s for s in facts["schools"] if s["urn"] == "104557")
    ward = school["w"]
    code = core["wards"][ward]["c"] if route == "ward" else next(a["c"] for a in core["areas"] if a["w"] == ward)
    page = visit(f"#/{route}/{code}?show=schools", width=360)
    row = page.locator("tr").filter(has_text="Matthew Arnold Primary").last
    expect(row).to_contain_text("51.1%")
    row.locator("summary").click()
    expect(row).to_contain_text("141 of 218")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
