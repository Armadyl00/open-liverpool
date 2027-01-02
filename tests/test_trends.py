"""Compare the published series with independent counts from HM Land Registry."""

import csv
import statistics
from collections import defaultdict

import pytest
from periods import SALES_YEAR, for_site
from playwright.sync_api import expect
from test_data import ROOT, SALES, core, facts, postcodes
from test_site import look_up

pytest_plugins = ["test_site"]


def test_every_year_has_a_count_and_a_gap_only_without_sales():
    years = facts["years"]
    assert [t[0] for t in years] == list(range(2013, SALES_YEAR + 1))
    for area in facts["areas"]:
        assert len(area["years"]) == len(years)
        for price, count in area["years"]:
            assert count >= 0 and (price is None) == (count == 0)
            assert price is None or price > 0


def test_every_annual_price_matches_the_source():
    path = ROOT / "raw/sales.csv"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    groups = defaultdict(list)
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (
                r["council"] != "Liverpool"
                or r["category"] != "A"
                or r["type"] not in ("D", "S", "T", "F")
                or not "2013-01-01" <= r["date"] < SALES[1]
            ):
                continue
            year = int(r["date"][:4])
            groups[year].append(int(r["price"]))
            if place := postcodes.get(r["postcode"].replace(" ", "")):
                groups[year, place[0]].append(int(r["price"]))

    def expected(prices):
        return [
            round(statistics.median(prices)) if prices else None,
            len(prices),
        ]

    for j, (year, value, count) in enumerate(facts["years"]):
        assert [value, count] == expected(groups[year])
        for i, area in enumerate(facts["areas"]):
            assert area["years"][j] == expected(groups[year, i])


@pytest.mark.parametrize("width", [320, 390, 1024])
def test_yearly_prices_from_the_city_into_a_street(visit, width):
    page = visit("#/?show=price", width=width)
    select = page.locator(".price-history-chart .trend select")
    expect(select.locator("option:checked")).to_have_text(for_site()["salesYearLabel"])
    select.select_option(label="2013")
    expect(page.locator(".price-history-chart .reading:visible")).to_contain_text(f"£{facts['years'][0][1]:,}")
    look_up(page, "Smithdown Road")
    expect(page.locator(".title")).to_contain_text("Russell Road area")
    expect(page.locator(".sheet tr.on")).to_contain_text("Typical home price")
    history = page.locator(".history")
    if history.count() and not history.evaluate("e => e.open"):
        history.locator("summary").first.click()
    expect(page.locator(".trend")).to_be_visible()
    i = next(i for i, a in enumerate(core["areas"]) if a["n"] == "Russell Road")
    select.select_option(label="2014")
    value, count = facts["areas"][i]["years"][1]
    expect(page.locator(".reading:visible")).to_contain_text(f"£{value:,}")
    expect(page.locator(".reading:visible")).to_contain_text(f"{count} standard sales")
    expect(page.locator(".reading:visible")).to_contain_text(f"Liverpool £{facts['years'][1][1]:,}")
    page.locator(".trend summary").click()
    expect(page.locator(".trend tbody tr")).to_have_count(14)
    assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_no_line_joins_up_across_missing_prices(visit):
    for i, area in enumerate(facts["areas"]):
        known = [v is not None for v, _ in area["years"]]
        if any(known[j - 1] and not known[j] and known[j + 1] for j in range(1, len(known) - 1)) and core["areas"][i]["sold"][0]:
            break
    else:
        pytest.fail("The fixture needs an area with a gap")
    page = visit(f"#/area/{core['areas'][i]['c']}?show=price")
    trace = page.locator(".primary path").get_attribute("d")
    assert trace.count("M") == sum(visible and (not j or not known[j - 1]) for j, visible in enumerate(known))
    expect(page.locator(".primary .point")).to_have_count(sum(known))
    page.locator(".trend select").select_option(str(known.index(False)))
    expect(page.locator(".reading:visible")).to_contain_text("No sales")
    expect(page.locator(".primary .point.chosen")).to_have_count(0)


def test_selecting_a_station_year_by_pointer_and_keyboard(visit):
    page = visit("#/?show=stations", width=390)
    page.locator(".plot").click(position={"x": 1, "y": 30})
    expect(page.locator(".trend select option:checked")).to_have_text("2008/09")
    expect(page.locator(".reading:visible")).to_contain_text(f"{facts['city']['stationYears'][0][1]:,}")
    page.locator(".trend select").press("ArrowDown")
    expect(page.locator(".trend select option:checked")).to_have_text("2009/10")
    expect(page.locator(".reading:visible")).to_contain_text(f"{facts['city']['stationYears'][1][1]:,}")


def test_a_chart_opens_on_the_latest_year_with_a_price(visit):
    i = next(
        i
        for i, area in enumerate(facts["areas"])
        if area["years"][-1][0] is None and area["years"][-2][0] and core["areas"][i]["sold"][0]
    )
    page = visit(f"#/area/{core['areas'][i]['c']}?show=price")
    expect(page.locator(".trend select option:checked")).to_have_text("2025")
    expect(page.locator(".reading:visible")).to_contain_text(f"£{facts['areas'][i]['years'][-2][0]:,}")
