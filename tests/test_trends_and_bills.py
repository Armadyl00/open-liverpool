"""Three years of crime, unemployment benefits, energy use and each postcode's flood risk, checked against the sources."""

import csv
import json
import re
from collections import Counter
from pathlib import Path

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]
periods = pytest.importorskip("periods")
ROOT = Path(__file__).resolve().parent.parent


def data(name):
    text = (ROOT / f"site/data/{name}.js").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


def raw(name):
    if not (ROOT / "raw" / name).exists():
        pytest.skip("run pipeline/fetch.py first")
    with (ROOT / "raw" / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(params=["", "sefton/"], ids=["Liverpool", "Sefton"])
def borough(request):
    return {name: data(request.param + name) for name in ("core", "facts", "search", "floodrisk")}


def test_three_years_of_crimes(borough):
    city, areas = borough["facts"]["city"], borough["facts"]["areas"]
    assert len(city["crimeMonths"]) == 36
    totals = [sum(n for _, n in city["crimeMonths"][i : i + 12]) for i in (0, 12, 24)]
    assert city["crimeYears"] == totals == [sum(x["crimeYears"][i] for x in areas) for i in range(3)]
    for x in [city, *areas, *borough["facts"]["wards"]]:
        assert x["crimeYears"][2] == x["crimes"]


def test_older_crimes_match_the_police_file(borough):
    end = periods.NOW["crimes"]
    found = Counter()
    for r in raw("crime.csv"):
        if r["type"] != "Anti-social behaviour":
            found[r["lsoa"], r["month"] > periods.add(end, -24), r["month"] > periods.add(end, -12)] += 1
    for a, x in zip(borough["core"]["areas"], borough["facts"]["areas"], strict=True):
        assert x["crimeYears"] == [found[a["c"], *k] for k in ((False, False), (True, False), (True, True))]


def test_benefit_claimants_match_the_source(borough):
    found = {(r["month"], r["code"]): r for r in raw("claimants.csv")}
    for w, x in zip(borough["core"]["wards"], borough["facts"]["wards"], strict=True):
        r = found[periods.NOW["claims"], w["c"]]
        assert (x["claimants"], x["claims"]) == (int(r["people"]), float(r["share"]))
    city = borough["facts"]["city"]
    assert city["claimYears"][-1] == [int(periods.NOW["claims"][:4]), city["claims"], city["claimants"]]
    # Wards are rounded to 5, so they come close to the borough's own total.
    assert abs(sum(x["claimants"] for x in borough["facts"]["wards"]) - city["claimants"]) < 100


def test_energy_use_is_the_published_middle(borough):
    """The borough's own figure should sit among its areas, which were read from another file."""
    facts = borough["facts"]
    for kind in ("electricity", "gas"):
        used = sorted(x[kind][0] for x in facts["areas"])
        assert all(meters > 0 for _, meters in (x[kind] for x in facts["areas"]))
        assert used[len(used) // 4] < facts["city"][kind] < used[3 * len(used) // 4]
        assert not any(kind in x for x in facts["wards"])  # published for small areas only


def test_every_postcode_has_its_own_flood_risk(borough):
    codes = [entry.split(":")[0] for entry in borough["search"]["postcodes"].split()]
    found = {r["Postcode"].replace(" ", ""): [int(r[k]) for k in ("HIGH_CNT", "MED_CNT", "LOW_CNT")] for r in raw("flood.csv")}
    assert len(codes) == len(borough["floodrisk"])
    for code, risk in zip(codes, borough["floodrisk"], strict=True):
        assert (risk or [0, 0, 0]) == found.get(code, [0, 0, 0]) and (risk is None) == (code not in found)


def look_up(page, text):
    box = page.get_by_role("combobox")
    box.fill(text)
    box.press("Enter")


def spaced(code):
    return f"{code[:-3]} {code[-3:]}"


@pytest.mark.parametrize(
    "level, fits",
    [
        ("High", lambda r: r and r[0]),
        ("Medium", lambda r: r and not r[0] and r[1]),
        ("Low", lambda r: r and not r[0] and not r[1]),
        ("Very low", lambda r: r == 0),
    ],
)
def test_a_postcode_says_how_high_its_flood_risk_is(visit, level, fits):
    codes = [entry.split(":")[0] for entry in data("search")["postcodes"].split()]
    code = next(c for c, r in zip(codes, data("floodrisk")) if fits(r))
    page = visit("#/", width=390)
    look_up(page, spaced(code))
    page.get_by_role("tab", name="Homes").click()
    row = page.locator("tr[data-key=flood]")
    expect(row).to_contain_text(f"{level} risk")
    row.get_by_role("button").click()
    expect(page.locator(".detail h2").first).to_have_text(f"{level} risk of flooding at {spaced(code)}")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_a_postcode_missing_from_the_flood_file_says_so(visit):
    codes = [entry.split(":")[0] for entry in data("search")["postcodes"].split()]
    code = next(c for c, r in zip(codes, data("floodrisk")) if r is None)
    page = visit("#/")
    look_up(page, spaced(code))
    page.get_by_role("tab", name="Homes").click()
    page.locator("tr[data-key=flood] button").click()
    expect(page.locator(".detail")).to_contain_text(f"has no entry for {spaced(code)}")


def test_flood_risk_is_only_compared_inside_one_borough(visit):
    here, there = data("core")["areas"], data("sefton/core")["areas"]
    page = visit(f"#/compare/{here[0]['c']}/{there[0]['c']}?show=flood")
    expect(page.locator("#show option[value=flood]")).to_have_count(0)
    expect(page.locator(".result")).to_contain_text("Flood risk can’t be compared")
    page = visit(f"#/compare/{here[0]['c']}/{here[40]['c']}?show=flood")
    expect(page.locator("#show")).to_have_value("flood")


@pytest.mark.parametrize("width", [390, 1280])
def test_city_and_street_pages(visit, width):
    city, x = data("facts")["city"], data("facts")["areas"][5]
    page = visit("#/?show=crimes", width=width)
    expect(page.locator(".trend .reading:not([hidden])")).to_contain_text(f"{city['crimeMonths'][-1][1]:,}")
    expect(page.locator(".trend summary")).to_have_text("Figures for every month")
    for key in ("electricity", "gas"):
        page = visit(f"#/area/{data('core')['areas'][5]['c']}?show={key}", width=width)
        expect(page.locator(".detail h2").first).to_contain_text(f"{x[key][0]:,} kWh")
        expect(page.locator(".detail")).to_contain_text(f"£{city[key + 'Bill'][1]:,}")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page = visit(f"#/ward/{data('core')['wards'][0]['c']}?show=claims", width=width)
    expect(page.locator(".sentence")).to_contain_text(f"{data('facts')['wards'][0]['claimants']:,} people were claiming")


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_claimant_rankings_use_wards_only(visit, prefix):
    page = visit(f"#/{prefix}?show=claims", width=390)
    for heading in ("Highest", "Lowest"):
        rows = page.get_by_role("heading", name=heading, exact=True).locator("..").locator("li")
        expect(rows).to_have_count(5)
        expect(rows.locator('a[href*="/ward/"]')).to_have_count(5)
    expect(page.locator(".divides")).to_have_count(0)


def test_energy_labels_and_download_use_separate_release_years(visit, monkeypatch):
    # Serve a future period fixture to the real page without changing committed figures.
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"energy": {"electricity": 2027, "gas": 2026}})
    page = visit("#/sources", width=390)
    future_dates = "const WHEN = " + json.dumps(periods.for_site()) + ";"
    page.route("**/js/dates.js", lambda route: route.fulfill(content_type="application/javascript", body=future_dates))
    page.reload()
    expect(page.get_by_role("heading", name="Sources and limits")).to_be_visible()
    expect(
        page.get_by_role("row", name="Electricity use Small areas and boroughs, Department for Energy Security and Net Zero 2027")
    ).to_be_visible()
    expect(
        page.get_by_role(
            "row",
            name="Gas use Small areas and boroughs, Department for Energy Security and Net Zero mid-May 2026 to mid-May 2027",
        )
    ).to_be_visible()
    shown = page.evaluate("""() => {
      facts.city.electricityBill[0] = 2027;
      facts.city.gasBill[0] = 2026;
      facts.city.electricityBill[3] = true;
      facts.city.gasBill[3] = false;
      sources();
      return {
        electricity: MEASURES.electricity.source,
        gas: MEASURES.gas.source,
        columns: Object.keys(COLUMNS),
        bills: energyBills(),
      };
    }""")
    assert shown["electricity"].endswith("2027")
    assert "mid-May 2026 to mid-May 2027" in shown["gas"]
    assert "electricity_median_kwh_2027" in shown["columns"]
    assert "gas_median_kwh_may26_may27" in shown["columns"]
    assert (
        "Standard electricity<small>2027 (provisional)</small>" in shown["bills"] and "Gas<small>2026</small>" in shown["bills"]
    )
    expect(page.get_by_role("row", name=re.compile("Average energy bills"))).to_contain_text(
        "Standard electricity: 2027 (provisional); gas: 2026"
    )


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_published_bills_retain_provisional_marker(prefix):
    city = data(prefix + "facts")["city"]
    assert city["electricityBill"] == [2026, 1164, 3400, True]
    assert city["gasBill"] == [2026, 844, 11200, True]


@pytest.mark.parametrize("all_unavailable", [False, True])
def test_unavailable_energy_remains_visible_and_does_not_become_zero(visit, all_unavailable):
    core, modified = data("core"), data("facts")
    ward_index = next(i for i, w in enumerate(modified["wards"]) if len(w["areas"]) > 1)
    ward, area_indices = core["wards"][ward_index], [i for i, _ in modified["wards"][ward_index]["areas"]]
    for index in area_indices if all_unavailable else area_indices[:1]:
        modified["areas"][index]["gas"] = None
    area = core["areas"][area_indices[0]]
    page = visit(f"#/area/{area['c']}?show=gas", width=390)
    body = 'OL.data("facts",' + json.dumps(modified, ensure_ascii=False, separators=(",", ":")) + ");"
    page.route("**/data/facts.js", lambda route: route.fulfill(content_type="application/javascript", body=body))
    page.reload()
    expect(page.locator("tr[data-key=gas] .here")).to_have_text("No published figure")
    expect(page.locator(".detail h2").first).to_have_text("No published gas use figure")
    expect(page.locator(".detail")).to_contain_text("Standard electricity")
    expect(page.locator(".detail")).to_contain_text("2026 (provisional)")
    page.goto(page.url.split("#")[0] + f"#/ward/{ward['c']}?show=gas")
    sentence = page.locator(".sentence")
    expected = 0 if all_unavailable else len(area_indices) - 1
    expect(sentence).to_contain_text(f"Published figures are available for {expected} of {len(area_indices)} areas.")
    if all_unavailable:
        expect(sentence).to_contain_text("No published figure")
    else:
        available = [modified["areas"][i]["gas"][0] for i in area_indices if modified["areas"][i]["gas"] is not None]
        low, high = min(available), max(available)
        expected_range = f"{low:,} kWh" if low == high else f"{low:,} kWh to {high:,} kWh"
        expect(sentence).to_contain_text(expected_range)
    expect(page.locator(".inside")).to_contain_text("No published figure")
