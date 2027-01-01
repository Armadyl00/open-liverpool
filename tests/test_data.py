"""Checks on the built data in site/data."""

import csv
import datetime
import io
import json
import re
import statistics
import zipfile
from fractions import Fraction
from pathlib import Path

import pytest
import shapely
from periods import RESOLD, SALES, SPANS
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parent.parent


def data(name):
    text = (ROOT / "site/data" / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


core, search, facts = data("core"), data("search"), data("facts")
postcodes = {p.split(":")[0]: [int(x) for x in p.split(":")[1:]] for p in search["postcodes"].split()}


def test_every_area_and_ward_is_there():
    assert len({a["c"] for a in core["areas"]}) == len({a["n"] for a in core["areas"]}) == 302
    assert len({w["c"] for w in core["wards"]}) == 64
    assert {a["w"] for a in core["areas"]} == set(range(64))


def test_figures_are_sensible():
    for a in core["areas"]:
        people, decile, *shares = a["v"]
        assert 900 < people < 5000 and decile in range(1, 11)
        assert all(0 <= s <= 100 for s in shares)
        assert 90 < a["v"][3] + a["v"][4] + a["v"][5] <= 100.2  # the rest is shared ownership or rent free


def test_city_figures_match_the_published_ones():
    assert core["city"] == [486088, None, 40.1, 26.1, 26.4, 46.8, 11.9, 3.5]
    assert abs(sum(a["v"][0] for a in core["areas"]) - 486088) < 50


def test_wards_have_no_figure_added_up_from_whole_areas():
    for w, x in zip(core["wards"], facts["wards"], strict=True):
        assert w["v"][1] is None and w["v"][6] is None  # deprivation and fuel poverty
        assert not {"tenth", "age"} & w.keys() and not {"bill", "bandCounts", "bandTotal", "tax", "fires", "burned"} & x.keys()
        assert x["areas"] and all(partly in (0, 1) for _, partly in x["areas"])


def test_house_ages_and_prices():
    assert all(len(a["age"]["shares"]) == 5 and sum(a["age"]["icons"]) == 100 for a in core["areas"])
    assert sum(core["cityAge"]["icons"]) == 100 and core["cityAge"]["icons"][0] == 26  # 62,510 of about 243,000 homes
    for item in core["areas"] + core["wards"]:
        now, sales, then, before, types = item["sold"]
        assert (now is None) == (sales == 0) and (then is None) == (before == 0)
        assert now is None or 40_000 < now < 1_500_000
        assert sum(n for _, n in types.values()) == sales
    for places in ("areas", "wards"):  # a few sales have postcodes with no known location
        assert 0 <= core["citySold"][1] - sum(p["sold"][1] for p in core[places]) < 50


def test_ward_prices_use_the_official_ward():
    """Counted again from the original sales, as an area can lie across two wards."""
    sales = ROOT / "raw/sales.csv"
    if not sales.exists():
        pytest.skip("run pipeline/fetch.py first")
    counts = [0] * 64
    with sales.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            place = postcodes.get(r["postcode"].replace(" ", ""))
            if (
                r["council"] == "Liverpool"
                and place
                and r["category"] == "A"
                and r["type"] in "DSTF"
                and SALES[0] <= r["date"] < SALES[1]
            ):
                counts[place[1] if len(place) > 1 else core["areas"][place[0]]["w"]] += 1
    assert counts == [w["sold"][1] for w in core["wards"]]


def test_every_area_has_homes_on_the_map():
    for a in core["areas"]:
        assert len(data(f"homes/{a['c']}").split(" ")) >= 15, a["n"]


@pytest.mark.parametrize("name", ["Bold Street", "Lark Lane", "Goodison Road", "Penny Lane", "Hildebrand Road", "Smithdown Road"])
def test_known_streets(name):
    assert any(n == name and areas for n, areas in search["streets"])


def test_postcodes_use_their_official_ward():
    source = ROOT / "raw/codepo.zip"
    if not source.exists():
        pytest.skip("run pipeline/fetch.py first")
    with zipfile.ZipFile(source) as z:
        rows = {r[0].replace(" ", ""): r[9] for r in csv.reader(io.TextIOWrapper(z.open("Data/CSV/l.csv"), "utf-8"))}
    for code, (area, *ward) in postcodes.items():
        assert core["wards"][ward[0] if ward else core["areas"][area]["w"]]["c"] == rows[code]


def test_facts_line_up_with_the_areas():
    assert len(facts["areas"]) == len(facts["rank"]) == 302 and len(facts["wards"]) == 64
    for a, x in zip(core["areas"], facts["areas"]):
        assert len(x["bandCounts"]) == 8 and x["bandTotal"] > 0 and 1782 <= x["bill"] <= 5347
        assert x["btlSales"] <= x["sales"] and (x["btl"] is None) == (x["sales"] == 0)
        assert (x["crime"] is None) == (x["outcomeCrimes"] == 0) and sum(k[1] for k in x["kinds"]) == x["crimes"]
        assert len(x["shops"]) == x["take"]
        if a["sold"][0]:
            assert x["tax"] == pytest.approx(100 * x["bill"] / a["sold"][0], abs=0.02)


@pytest.mark.parametrize("place", ["", "sefton/"])
def test_no_figure_is_hidden_for_having_few_cases(place):
    found = data(f"{place}facts")
    for x in found["areas"]:
        assert x["btl"] == round(100 * x["btlSales"] / x["sales"])
        assert x["crime"] is not None and x["court"] is not None
    for x in found["wards"]:
        assert all(x["twice"][span]["all"][1] > 0 for span in SPANS)
        assert x["stops"] == round(100 * dict(x["stopResults"])["No further action"] / x["stopCount"])


def test_repeat_sales_match_the_source():
    """All nominal counts and, when present, exact transaction-month-adjusted median changes."""
    path = ROOT / "raw/sales.csv"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    cpi_path = ROOT / "raw/cpi.json"
    monthly = {}
    if cpi_path.exists():
        payload = json.loads(cpi_path.read_text(encoding="utf-8"))
        assert payload["description"]["cdid"] == "D7BT"
        for row in payload["months"]:
            month = datetime.datetime.strptime(row["date"], "%Y %b").strftime("%Y-%m")
            assert month not in monthly
            monthly[month] = Fraction(row["value"])
            assert monthly[month] > 0
    sold = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["council"] == "Liverpool" and r["category"] == "A" and r["type"] in "DSTF" and r["postcode"] and r["number"]:
                if r["date"] < SALES[1]:
                    home = r["postcode"], r["number"], r["flat"], r["street"], r["type"] == "F"
                    sold.setdefault(home, []).append((r["date"], int(r["price"])))
    groups = {"decade": (RESOLD[1], RESOLD[2]), "before": (RESOLD[0], RESOLD[1]), "whole": (RESOLD[0], RESOLD[2])}
    assert groups.keys() == SPANS.keys()
    for span, (early, late) in groups.items():
        everyone, changes = [], {}
        for home, sales in sold.items():
            sales = sorted(sales, key=lambda item: item[0])
            old, new = ([s for s in sales if start <= int(s[0][:4]) <= end] for start, end in (early, late))
            if old and new:
                old, new = old[0], new[-1]
                nominal = new[1] / old[1] - 1
                real = Fraction(new[1], old[1]) * monthly[old[0][:7]] / monthly[new[0][:7]] - 1 if monthly else None
                pair = (nominal, real)
                everyone.append(pair)
                if place := postcodes.get(home[0].replace(" ", "")):
                    ward = place[1] if len(place) == 2 else core["areas"][place[0]]["w"]
                    changes.setdefault(ward, []).append(pair)

        def summary(pairs, actual):
            nominal = [p[0] for p in pairs]
            result = [round(100 * statistics.median(nominal)), len(nominal), sum(c < 0 for c in nominal)]
            if len(actual) == 4:
                assert monthly, "The generated real figures must be checked against the original CPI file"
                result.append(round(100 * statistics.median(p[1] for p in pairs)))
            return result

        actual = facts["city"]["twice"][span]["all"]
        assert actual == summary(everyone, actual)
        for i, x in enumerate(facts["wards"]):
            actual = x["twice"][span]["all"]
            assert actual == summary(changes[i], actual), (span, core["wards"][i]["n"])


def test_parts_add_up_to_the_city():
    city = facts["city"]
    whole = sum(x["take"] for x in facts["areas"])
    assert whole == sum(x["take"] for x in facts["wards"]) and 0 <= city["take"] - whole < 10
    assert sum(t[1] for t in city["crimeTypes"]) == city["crimes"]
    assert sum(t[1] for t in city["outcomeTypes"]) == city["outcomeCrimes"]
    assert sum(city["ratings"]["Liverpool"]) == city["take"]
    for span, pairs in city["twice"].items():
        assert pairs["house"][1] + pairs["flat"][1] == pairs["all"][1] > 1400 and pairs["new"][1] <= pairs["flat"][1]
        assert sum(w["twice"][span]["all"][1] for w in facts["wards"]) <= pairs["all"][1]


def test_headline_findings_still_hold():
    """The site states these in words, so a rebuild that changes them needs a person to look."""
    city = facts["city"]
    decade, before = city["twice"]["decade"]["all"][0], city["twice"]["before"]["all"][0]
    assert before < 5 and decade > 50  # nearly all of the rise came in the last ten years
    assert city["btlYears"][0][1] < 20 < city["btlYears"][-2][1]


def test_low_ratings_are_sorted_and_public():
    low = facts["city"]["low"]
    assert [x[1] for x in low] == sorted(x[1] for x in low) and {x[1] for x in low} <= {"0", "1", "2"}
    assert all(x[0] and x[2] and x[3] for x in low)


def test_ages_of_food_ratings():
    city = facts["city"]
    for name in ("Liverpool", "Sefton"):
        assert sum(city["ages"][name]) == sum(city["ratings"][name][:6])  # unrated places have no age
    dates = [x[2] for x in city["old"]]
    date = city["foodDate"]
    assert dates == sorted(dates) and dates[-1] < f"{int(date[:4]) - 5}{date[4:]}" and all(x[1] in "012345" for x in city["old"])


def test_old_ratings_match_a_plain_count_of_the_source():
    source = ROOT / "raw/food_Liverpool.xml"
    if not source.exists():
        pytest.skip("run pipeline/fetch.py first")
    places = source.read_text(encoding="utf-8").split("<EstablishmentDetail>")[1:]
    field = lambda place, name: place.split(f"<{name}>")[1].split("<")[0] if f"<{name}>" in place else ""
    dates = [field(p, "RatingDate") for p in places if "<BusinessType>Takeaway/" in p and field(p, "RatingValue").isdigit()]
    ages = facts["city"]["ages"]["Liverpool"]
    date = facts["city"]["foodDate"]
    assert len(dates) == sum(ages) and sum(d < f"{int(date[:4]) - 3}{date[4:]}" for d in dates) == ages[2] + ages[3]


def test_stop_and_search():
    city = facts["city"]
    results = dict(city["stopResults"])
    assert city["stopCount"] == sum(results.values()) == sum(n for _, n, _ in city["stopObjects"]) > 10000
    assert sum(w["stopCount"] for w in facts["wards"]) == city["stopCount"]
    source = ROOT / "raw/stops.csv"
    if source.exists():
        assert source.read_text().splitlines()[0] == "month,longitude,latitude,object,outcome"  # nothing about the people


def test_stop_and_search_uses_official_wards():
    source, outlines = ROOT / "raw/stops.csv", ROOT / "raw/wards.json"
    if not source.exists() or not outlines.exists():
        pytest.skip("run pipeline/fetch.py first")
    with source.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["longitude"]]
    x, y = zip(*((float(r["longitude"]), float(r["latitude"])) for r in rows))
    shapes = {f["properties"]["WD26CD"]: shape(f["geometry"]) for f in json.loads(outlines.read_text())["features"]}
    for ward, built in zip(core["wards"], facts["wards"], strict=True):
        inside = shapely.contains_xy(shapes[ward["c"]], x, y).nonzero()[0]
        none = sum(rows[i]["outcome"] == "A no further action disposal" for i in inside)
        assert [built["stopCount"], dict(built["stopResults"])["No further action"]] == [len(inside), none], ward["n"]


def test_a_shop_listed_under_two_postcodes_counts_once():
    assert facts["city"]["bets"] == 116
    woolton = next(x for w, x in zip(core["wards"], facts["wards"]) if w["n"] == "Woolton Village")
    assert [address for _, address in woolton["betting"]].count("55 Allerton Road, Woolton") == 1


def test_streets_that_share_a_name_are_counted_apart():
    """Allerton Road in Mossley Hill has three betting shops. The one in Woolton is a different road."""
    shops = [address for x in facts["wards"] for _, address in x["betting"] if "Allerton Road" in address]
    assert sum("Mossley Hill" in address for address in shops) == 3 and sum("Woolton" in address for address in shops) == 1
    assert all(n <= 3 for name, n, *_ in facts["city"]["betStreets"] if name == "Allerton Road")
    assert [s[:2] for s in facts["city"]["takeStreets"]] == [
        ["Smithdown Road", 36], ["Prescot Road", 26], ["County Road", 23], ["Aigburth Road", 20], ["London Road", 17],
    ]  # fmt: skip


def test_betting_shops():
    city = facts["city"]
    assert city["bets"] == sum(w["bets"] for w in facts["wards"]) > 50
    assert all(w["bets"] == len(w["betting"]) and all(name and address for name, address in w["betting"]) for w in facts["wards"])
    assert city["betMain"] <= city["bets"] <= sum(n for _, n in city["betCompanies"])  # two addresses are listed by two companies
    source = ROOT / "raw/gambling.csv"
    if not source.exists():
        pytest.skip("run pipeline/fetch.py first")
    with source.open(encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["Local Authority"] == "Liverpool City Council"]
    assert sum(r["Premises Activity"] == "Betting Shop" for r in rows) == city["betEntries"] >= city["bets"]


def test_storm_overflows():
    pipes = [p for place in facts["overflows"] for p in place["pipes"]]
    assert (len(facts["overflows"]), len(pipes), sum(p[1] for p in pipes)) == (17, 19, 390)
    assert sum(p[2] for p in pipes) == pytest.approx(1432, abs=1)
    assert max(pipes, key=lambda p: p[2]) == ["Liverpool sewage works, inlet", 118, 563.0]


def test_no_home_addresses_are_published():
    text = json.dumps({k: v for k, v in facts.items() if k != "gps"})  # surgeries are listed with their own postcodes
    source = ROOT / "raw/sales.csv"
    if not source.exists():
        pytest.skip("run pipeline/fetch.py first")
    with source.open(encoding="utf-8") as f:
        codes = {r["postcode"] for r in csv.DictReader(f) if r["postcode"]}
    assert not any(c in text for c in codes)


def test_patients_per_gp():
    city, gps = facts["city"], facts["gps"]
    assert (len(gps), sum(s["patients"] for s in gps)) == (85, 601737)
    assert (city["gps"], city["gpsEngland"]) == (1854, 2138)
    for s in gps:
        assert (s["each"] is None) == (s["gps"] in ("Not reported", "Partly estimated", "Under 1"))
        assert s["each"] is None or s["gps"] >= 1
        assert not re.search(r"\bdrs?\b", s["n"], re.I)
    assert len({s["n"] for s in gps}) == 85


def test_deliberate_fires():
    city = facts["city"]
    assert (city["fires"], city["allFires"], city["fireShare"], city["fireShareEngland"]) == (2890, 4638, 62, 56)
    assert sum(city["fireMonths"]) == city["fires"]
    assert sum(x["fires"] for x in facts["areas"]) == city["fires"]
    assert all(sum(n for _, n in x["burned"]) == x["fires"] for x in facts["areas"])


def test_train_stations():
    city, stations = facts["city"], facts["stations"]
    together = [s["n"] for s in stations if s["used"] is None]
    assert len(stations) == 22 and len(together) == 4
    assert (city["stations"], city["centre"]) == (57472906, 42735280)
    assert sum(s["used"] or 0 for s in stations) + city["centre"] == city["stations"] == city["stationYears"][-1][1]
    assert [y for y, _ in city["stationYears"]][::17] == ["2008/09", "2025/26"]


HOUSEHOLD = "Household composition"
TOTAL = f"{HOUSEHOLD}: Total"


def test_people_add_up_and_match_the_census():
    for place in [facts["city"], *facts["areas"], *facts["wards"]]:
        for name, size in (("aged", 5), ("living", 4), ("religion", 5)):
            assert len(place[name]) == size and sum(place[name]) == 100
        assert len(place["ethnic"]) == 5 and sum(place["ethnic"]) == sum(place["ethnicity"]) > 0
    if not (ROOT / "raw/ts003.zip").exists():
        pytest.skip("run pipeline/fetch.py first")
    with zipfile.ZipFile(ROOT / "raw/ts003.zip") as z:
        text = z.read("census2021-ts003-lsoa.csv").decode("utf-8-sig")
    alone = {}
    for r in csv.DictReader(text.splitlines()):
        found = [int(v) for k, v in r.items() if k.split(";")[0] in (TOTAL, f"{HOUSEHOLD}: One person household")]
        alone[r["geography code"]] = 100 * found[1] / found[0]
    assert all(abs(x["living"][0] - alone[a["c"]]) < 1 for a, x in zip(core["areas"], facts["areas"]))


def test_crime_kinds_add_up_everywhere():
    for x in [*facts["areas"], *facts["wards"]]:
        assert sum(n for _, n in x["kinds"]) == x["crimes"]
        assert sum(n for _, n, _ in x["outcomeTypes"]) == x["outcomeCrimes"]
        n = x["outcomeCrimes"]
        assert x["crime"] == round(100 * sum(r[2] for r in x["outcomeTypes"]) / n)
    for name in ("crimes", "antisocial", "outcomeCrimes"):
        missing, extra = (facts["city"][name + place] for place in ("OutsideWards", "FromNextDoor"))
        assert 0 <= missing < facts["city"][name] / 100
        assert sum(x[name] for x in facts["areas"]) == facts["city"][name]
        assert sum(x[name] for x in facts["wards"]) + missing - extra == facts["city"][name]
