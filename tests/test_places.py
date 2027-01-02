"""Sefton beside Liverpool: its figures counted again from the sources, and the pages that lead from one to the other."""

import csv
import json
import re
import statistics
import xml.etree.ElementTree as ET
from collections import Counter

import periods
import pytest
import shapely
from periods import SALES
from playwright.sync_api import expect
from shapely.geometry import shape
from test_data import ROOT, core, data
from test_site import look_up

pytest_plugins = ["test_site"]

sefton, facts, search = data("sefton/core"), data("sefton/facts"), data("sefton/search")
areas, wards, city = sefton["areas"], sefton["wards"], facts["city"]
index = {a["c"]: i for i, a in enumerate(areas)}
postcodes = {}
for entry in search["postcodes"].split():
    code, i, *w = entry.split(":")
    postcodes[code] = int(i), int(w[0]) if w else areas[int(i)]["w"]


def raw(name, encoding="utf-8"):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding=encoding) as f:
        return list(csv.DictReader(f))


def find(r, key="postcode"):
    return postcodes.get(r[key].replace(" ", ""))


def test_sefton_is_complete_and_apart_from_liverpool():
    assert (len(index), len({a["n"] for a in areas}), len({w["n"] for w in wards})) == (191, 191, 22)
    assert {a["w"] for a in areas} == set(range(22)) and len(postcodes) == 6713
    assert not index.keys() & {a["c"] for a in core["areas"]}
    assert sefton["origin"] == core["origin"]  # the maps of both are drawn from one point
    for a in areas:
        assert len(data(f"homes/{a['c']}").split(" ")) >= 15, a["n"]


def test_sold_prices():
    now = [r for r in raw("sales.csv") if r["council"] == "Sefton" and SALES[0] <= r["date"] < SALES[1]]
    now = [r for r in now if r["category"] == "A" and r["type"] in "DSTF"]
    assert sefton["citySold"][:2] == [round(statistics.median(int(r["price"]) for r in now)), len(now)]
    for level, k in ((areas, 0), (wards, 1)):
        prices = [[] for _ in level]
        for r in now:
            if place := find(r):
                prices[place[k]].append(int(r["price"]))
        for x, found in zip(level, prices):
            assert x["sold"][:2] == [round(statistics.median(found)) if found else None, len(found)], x["n"]


def test_crimes_searches_and_fires():
    crimes, fires = Counter(), Counter()
    for r in raw("crime.csv"):
        latest = r["month"] > periods.add(periods.NOW["crimes"], -12)
        crimes[index.get(r["lsoa"])] += latest and r["type"] != "Anti-social behaviour"
    for r in raw("fires.csv"):
        fires[index.get(r["lsoa"])] += int(r["fires"]) if r["cause"] == "Deliberate" else 0
    for i, x in enumerate(facts["areas"]):
        assert (x["crimes"], x["fires"]) == (crimes[i], fires[i])
    assert city["crimes"] == sum(x["crimes"] for x in facts["areas"])
    rows = [r for r in raw("stops.csv") if r["longitude"]]
    x, y = zip(*((float(r["longitude"]), float(r["latitude"])) for r in rows))
    outlines = json.loads((ROOT / "raw/wards.json").read_text())["features"]
    shapes = {f["properties"]["WD26CD"]: shape(f["geometry"]) for f in outlines}
    for ward, built in zip(wards, facts["wards"], strict=True):
        assert built["stopCount"] == shapely.contains_xy(shapes[ward["c"]], x, y).sum(), ward["n"]


def test_broadband_and_flood_risk():
    rows = [r for r in raw("broadband.csv") if r["lsoa"] in index]
    assert city["online"][0] == sum(int(r["homes"]) for r in rows)
    assert city["giga"] == round(100 * sum(int(r["gigabit"]) for r in rows) / city["online"][0], 1)
    found = [r for r in raw("flood.csv") if find(r, "Postcode")]
    assert city["risk"] == [sum(int(r[k]) for r in found) for k in ("HIGH_CNT", "MED_CNT", "LOW_CNT")]
    assert city["risk"] == [sum(x) for x in zip(*(w["risk"] for w in facts["wards"]))]
    assert f"{len(postcodes) - len(found)} of the {len(postcodes):,}" in (ROOT / "site/js/measures.js").read_text("utf-8")


def test_local_figures():
    register = [r for r in raw("gambling.csv", "utf-8-sig") if r["Local Authority"] == "Sefton Metropolitan Borough Council"]
    assert city["betEntries"] == sum(r["Premises Activity"] == "Betting Shop" for r in register)
    assert city["bets"] == sum(w["bets"] for w in facts["wards"])
    years = [r for r in raw("stations.csv") if r["council"] == "Sefton"]
    assert len(facts["stations"]) == len(years) == 18 and city["centre"] == 0
    assert city["stations"] == sum(int(list(r.values())[-1]) for r in years)
    assert not any(re.search(r"\bDr\b", s["n"]) for s in facts["gps"])
    assert city["bills"] == [1709.82, 1994.79, 2279.76, 2564.73, 3134.67, 3704.61, 4274.55, 5129.46]


def test_no_sefton_home_addresses_are_published():
    text = json.dumps({k: v for k, v in facts.items() if k != "gps"})
    assert not any(r["postcode"] in text for r in raw("sales.csv") if r["postcode"])


def test_overflows_monitored_for_part_of_the_year_say_so():
    pipes = [p for place in facts["overflows"] for p in place["pipes"]]
    assert len(pipes) == 31 and sum("% of the year)" in p[0] for p in pipes) == 4
    assert not any(re.search(r"CSO|WwTW|SEF\d|Site ID", p[0]) for p in pipes)


@pytest.mark.parametrize("text,title", [("Lord Street", "Lord Street"), ("Lord Street, Southport PR8", "Lord Street")])
def test_sefton_streets_come_first_on_its_own_pages(visit, text, title):
    page = visit("#/sefton/")
    look_up(page, text)
    if text.endswith("PR8"):
        page.get_by_role("option").filter(has_text="West Street area").click()
    expect(page.locator("h1")).to_have_text(title)
    expect(page.locator(".title")).to_contain_text("ward, Sefton")
    assert "#/sefton/area/" in page.url


def test_one_search_covers_both(visit, base):
    page = visit("#/", base=base)
    look_up(page, "L20 3EW")
    expect(page.locator(".title")).to_contain_text("Bootle East ward, Sefton")
    expect(page.locator(".mark").first).to_have_text("Sefton")
    expect(page.locator(".onstreet, .around").last).to_be_visible()
    look_up(page, "Penny Lane")
    expect(page.locator(".title")).to_contain_text("ward, Liverpool")
    expect(page.locator(".mark").first).to_have_text("Liverpool")


def test_a_town_opens_its_wards(visit):
    page = visit()
    look_up(page, "Southport")
    expect(page.locator(".like h2")).to_have_text("What is Southport like to live in?")
    expect(page.locator(".like")).to_contain_text("We use the wards that cover the town.")
    expect(page.locator(".home .everywhere li")).to_have_count(7)


def test_the_switch_keeps_the_topic_and_filters(visit):
    page = visit("#/?show=price&only=nocar-0")
    page.get_by_role("link", name="Sefton", exact=True).click()
    expect(page.locator(".headline")).to_contain_text("typical Sefton home")
    expect(page.locator(".chips")).to_contain_text("Homes without a car")
    page.locator("[data-key=fuel]").click()
    page.get_by_role("link", name="Liverpool", exact=True).click()
    expect(page.locator(".headline")).to_contain_text("Liverpool homes were in fuel poverty")


def test_streets_in_different_boroughs_compare(visit):
    liverpool, other = core["areas"][0], areas[0]
    page = visit(f"#/compare/{liverpool['c']}/{other['c']}?show=price")
    expect(page.locator(".pair").first).to_contain_text("ward, Liverpool")
    expect(page.locator(".pair").first).to_contain_text("ward, Sefton")
    prices = [f"£{int(a['sold'][0] / 1000 + 0.5) * 1000:,}" for a in (liverpool, other)]
    for price in prices:
        expect(page.locator(".charts")).to_contain_text(price)
    page.locator(".pair section").nth(1).get_by_role("link").first.click()
    expect(page.locator(".title")).to_contain_text("Sefton")


TOPICS = (
    "older young alone shared claims fuel decile price resale btl old electricity gas giga flood crimes crime stops fires".split()
)
TOPICS += "hurt market banks post pharmacy library rail take bets schools ofsted gps stations sewage".split()
PAGES = [f"?show={k}" for k in TOPICS] + ["", "sources", "food", "compare", "place/maghull"]
PAGES += [f"ward/{w['c']}" for w in wards[::5]] + [f"area/{a['c']}" for a in areas[::25]]


@pytest.mark.parametrize("path", PAGES)
def test_sefton_pages_have_no_broken_values_or_liverpool_averages(visit, path):
    page = visit(f"#/sefton/{path}", width=390)
    page.wait_for_function("document.fonts.status === 'loaded'")
    text = page.locator("main").inner_text()
    assert not re.search(r"undefined|NaN|\bnull\b|\[object", text)
    assert "Sefton" in text + page.title()
    if path != "sources":
        # Quoted speeches are someone else's words, so only our own text is checked.
        for quote in page.locator(".speeches").all_inner_texts():
            text = text.replace(quote, "")
        for wrong in ("across Liverpool", "Across Liverpool", "typical Liverpool", "into the Mersey had", "the city "):
            assert wrong not in text
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_businesses_with_a_hidden_address_are_nowhere():
    path = ROOT / "raw/food_Sefton.xml"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    rows = [{f.tag: f.text for f in e} for e in ET.parse(path).iter("EstablishmentDetail")]
    hidden = {
        int(r["FHRSID"])
        for r in rows
        if not r.get("PostCode") and not any((r.get(f"AddressLine{i}") or "").strip() for i in range(1, 5))
    }
    shown = {p[3] for p in data("sefton/food")["places"]} | {s[3] for k in ("low", "old") for s in city[k]}
    shown |= {s[3] for x in facts["areas"] for s in x["shops"]} | set(city["pending"])
    assert hidden and not hidden & shown


def test_streets_that_share_a_name_are_counted_apart():
    path = ROOT / "raw/food_Sefton.xml"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    shops = [{f.tag: f.text or "" for f in e} for e in ET.parse(path).iter("EstablishmentDetail")]
    on = [
        r["PostCode"][:3]
        for r in shops
        if r["BusinessType"].startswith("Takeaway")
        and r.get("PostCode")
        and any("Liverpool Road" in r.get(f"AddressLine{i}", "") for i in (1, 2, 3))
    ]
    listed = [(n, ward) for name, n, *ward in city["takeStreets"] if name == "Liverpool Road"]
    assert {"PR8", "L23", "L31"} <= set(on), "several towns have a Liverpool Road"
    assert all(n <= on.count("PR8") and ward for n, ward in listed)
    stanley = [n for name, n, *_ in city["takeStreets"] if name == "Stanley Road"]
    assert stanley == [17], "all of them are on the one in Bootle, which runs along the edge of some areas"


def test_the_unrated_list_includes_sefton(visit):
    page = visit("#/sefton/?show=take")
    expect(page.locator("main")).to_contain_text(re.compile(r"Food businesses not rated yet.*Sefton\s*5%", re.S))


def test_sefton_ward_population_and_crime_rate(visit):
    ward = next(w for w in wards if w["n"] == "Ainsdale")
    page = visit(f"#/sefton/ward/{ward['c']}?show=crimes", width=390)
    expect(page.locator(".like")).to_contain_text("45 per 1,000 residents in mid-2025")
    expect(page.locator(".figures")).to_contain_text("12,900 residents")
    expect(page.locator(".figures")).to_contain_text("287,583 residents")
    expect(page.locator(".map canvas").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page = visit("#/sefton/place/southport")
    expect(page.locator(".like")).to_contain_text("Crimes per 1,000 residents in mid-2025")
    expect(page.locator(".figures")).to_contain_text("Crimes per 1,000 residents in mid-2025")


def test_a_sefton_postcode_gets_its_own_distances(visit):
    page = visit("#/sefton/")
    look_up(page, "PR8 1RH")
    page.get_by_role("tab", name="Local").click()
    expect(page.locator(".detail h2")).to_contain_text("from PR8 1RH to")
    assert "PR81RH" not in page.url


def test_sefton_downloads(visit):
    page = visit("#/sefton/sources")
    for button, rows, file in (("191 Sefton areas", 191, "sefton"), ("22 Sefton wards", 22, "sefton-wards")):
        with page.expect_download() as got:
            page.get_by_role("button", name=button).click()
        table = list(csv.DictReader(got.value.path().read_text(encoding="utf-8").splitlines()))
        assert len(table) == rows and got.value.suggested_filename == f"open-liverpool-{file}.csv"
        assert not any(v in ("undefined", "null") for r in table for v in r.values())
    assert {r["residents_estimate_year"] for r in table} == {"2025"}
    assert {r["ward_code"]: int(r["residents_mid_year_estimate"]) for r in table} == {
        w["c"]: x["residents"] for w, x in zip(wards, facts["wards"], strict=True)
    }
    assert "ONS has no estimates" not in page.locator("main").inner_text()


@pytest.mark.parametrize(
    "start, text, expected",
    [
        ("#/", "Lord Street, Southport PR8", "Duke's ward, Sefton"),
        ("#/", "Lord Street, PR9", "Duke's ward, Sefton"),
        ("#/sefton/", "Lord Street, Liverpool", "City Centre South ward, Liverpool"),
        ("#/sefton/", "Lord Street, Liverpool L19", "Garston ward, Liverpool"),
        ("#/", "South Road, Waterloo", "Waterloo ward, Sefton"),
        ("#/", "Albert Road, Southport", "Cambridge ward, Sefton"),
        ("#/sefton/", "Albert Road, Liverpool", "Tuebrook Breckside Park ward, Liverpool"),
        ("#/", "Chapel Lane, Maghull", "Aintree & Maghull South ward, Sefton"),
    ],
)
def test_address_locality_overrides_the_active_borough(visit, start, text, expected):
    page = visit(start, width=390)
    look_up(page, text)
    district = text.split()[-1]
    choices = {"PR8": "West Street", "PR9": "Chapel Street", "L19": "York Way"}
    if district in choices:
        page.get_by_role("option").filter(has_text=choices[district] + " area").click()
    expect(page.locator(".title")).to_contain_text(expected)
    if "PR9" in text:
        assert page.evaluate("core.areas.find(a => location.hash.includes(a.c)).pc.includes('PR9')")
    page.reload()
    expect(page.locator(".title")).to_contain_text(expected)


@pytest.mark.parametrize("text, option", [("Crosby", "Great Crosby"), ("Penny Lane, Southport", "Penny Lane")])
def test_uncertain_locality_requires_a_choice(visit, text, option):
    page = visit()
    look_up(page, text)
    expect(page.get_by_role("option").first).to_contain_text(option)
    expect(page.locator(".front")).to_be_visible()


@pytest.mark.parametrize(
    "street, suffix, expected",
    [
        ("Penny Lane", ", Liverpool L18", "ward, Liverpool"),
        ("Lord Street", ", Southport", "Duke's ward, Sefton"),
    ],
)
def test_keep_matches_while_typing_an_address(visit, street, suffix, expected):
    page = visit(width=390)
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill(street)
    expect(page.get_by_role("option").first).to_contain_text(street)
    for char in suffix:
        box.press_sequentially(char)
        expect(page.get_by_role("option").first).to_contain_text(street)
        expect(page.locator(".none")).to_be_hidden()
        assert not page.evaluate("find(document.querySelector('[role=combobox]').value).none")
    if suffix.endswith("L18"):
        box.press("ArrowDown")
    box.press("Enter")
    expect(page.locator(".title")).to_contain_text(expected)


@pytest.mark.parametrize(
    "query",
    [
        "Penny Lane, Liv",
        "Penny Lane Liverpool L",
        "Penny Lane Liverpool L1",
        "Stanley Road, Boot",
        "Lord Street, Southp",
        "Lord Street, PR",
    ],
)
def test_incomplete_address_waits_for_confirmation(visit, query):
    page = visit()
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill(query)
    expect(page.locator(".unfinished")).to_be_visible()
    box.press("Enter")
    expect(page.locator(".front")).to_be_visible()
    expect(page.get_by_role("option").first).to_be_visible()


@pytest.mark.parametrize(
    "query,areas",
    [
        ("Low Hill L7", ["Great Newton Street", "Connaught Road", "Schomberg Street"]),
        ("Lord Street PR9", ["West Street", "Chapel Street", "Marlborough Road", "Back Bath Street"]),
    ],
)
def test_street_district_offers_all_matching_areas(visit, query, areas):
    page = visit(width=390)
    look_up(page, query)
    options = page.get_by_role("option")
    expect(options).to_have_count(len(areas))
    for option, area in zip(options.all(), areas, strict=True):
        expect(option).to_contain_text(f"{area} area")
    options.first.click()
    expect(page.locator(".title")).to_contain_text(areas[0])
    if query == "Low Hill L7":
        assert "E01006747" in page.url
        look_up(page, "L7 8TN")
        expect(page.locator(".title")).to_contain_text("L7 8TN")
        assert "E01006747" in page.url
