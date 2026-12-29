"""Ofsted results, broadband and flood risk, counted again from the downloaded files."""

import csv
import re
from collections import defaultdict

import pytest
from playwright.sync_api import expect
from test_data import ROOT, core, facts, postcodes
from test_site import pick

pytest_plugins = ["test_site"]


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_broadband_matches_ofcoms_total_for_liverpool():
    rows = [r for r in raw("broadband.csv") if r["lsoa"]]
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
    missing = f"{len(postcodes) - found} of the {len(postcodes):,} Liverpool postcodes"
    assert missing in (ROOT / "site/js/pages/sources.js").read_text(encoding="utf-8")


def test_each_school_has_its_latest_inspection():
    rows = {r["URN"]: r for r in raw("ofsted.csv")}
    text = lambda d: "/".join(reversed(d.split("-")))
    dates = [
        "Inspection start date",
        "Inspection start date of latest OEIF graded inspection",
        "Date of latest ungraded inspection",
    ]
    for s in facts["schools"]:
        r, o = rows[s["urn"]], s["ofsted"]
        if not o:
            assert not any(r[k] for k in dates), s["n"]
            continue
        assert r[dates[o["k"]]] == text(o["d"])
        assert o["d"] == max("-".join(reversed(r[k].split("/"))) for k in dates if r[k]), s["n"]
        if o["k"] == 0:  # every grade on the report card is shown, and nothing else
            graded = {k: v for k, v in r.items() if v in {g for g, _ in o["r"]} and v}
            assert sum(len(re.split(", ", areas)) for _, areas in o["r"]) == len(graded) >= 6
            assert r["Safeguarding standards"] == "Met"  # the site doesn't mention it, so this must stay true


def test_schools_in_a_category_of_concern_say_so():
    marked = {s["n"]: s["ofsted"]["c"] for s in facts["schools"] if s["ofsted"] and s["ofsted"]["c"]}
    here = {s["urn"] for s in facts["schools"]}
    concern = [r for r in raw("ofsted.csv") if r["URN"] in here and r["Most recent category of concern"]]
    assert set(marked) == {s["n"] for s in facts["schools"] if s["urn"] in {r["URN"] for r in concern}}
    assert set(marked.values()) <= {"In special measures", "Requires significant improvement", "Serious weaknesses"}


def test_topics_on_the_city_map(visit):
    page = visit("#/?show=price")
    pick(page, "giga")
    expect(page.locator(".headline")).to_have_text("93% of Liverpool homes could get gigabit broadband")
    pick(page, "flood")
    expect(page.locator(".headline")).to_contain_text("12,111 Liverpool addresses")
    expect(page.locator(".explain a")).to_have_attribute("href", "https://www.gov.uk/check-long-term-flood-risk")
    pick(page, "ofsted")
    expect(page.locator(".headline")).to_contain_text(f"{sum(bool(s['ofsted']) for s in facts['schools'])} of 142")
    fills = page.locator(".home .map path.leaflet-interactive").evaluate_all("(all) => all.map((p) => p.getAttribute('fill'))")
    assert len(fills) == 142 and len(set(fills)) == 1  # never coloured by grade
    expect(page.locator(".finder")).to_be_hidden()
    schools = page.locator(".ofsted li")
    expect(schools.locator("visible=true").locator("h3")).to_have_count(12)
    page.get_by_role("button", name=f"Show all {len(facts['schools'])}").click()
    names = schools.locator("h3").all_inner_texts()
    plain = lambda n: re.sub(r"[^a-z]", "", n.lower())
    assert sorted(names) == sorted(s["n"] for s in facts["schools"]) and plain(names[0])[0] == "a" and plain(names[-1])[0] == "w"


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
    expect(page.locator(".ofsted li")).to_have_count(sum(s["w"] == a["w"] for s in facts["schools"]))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_every_area_and_ward_can_show_them(visit):
    page = visit()
    empty = page.evaluate("""() => [...core.areas, ...core.wards].flatMap((p) => ["giga", "flood"]
        .filter((k) => !/^[\\d,.]+%?$|^Over 99%$/.test(show(k, get(p, k)))).map((k) => [p.n, k]))""")
    assert empty == []


def test_front_page_figures(visit):
    page = visit()
    figures = {"Gigabit broadband": "93% of homes", "Flood risk": "12,111 addresses", "Ofsted results": "139 schools"}
    for name, said in figures.items():
        expect(page.locator(".index a", has_text=name)).to_contain_text(said)
