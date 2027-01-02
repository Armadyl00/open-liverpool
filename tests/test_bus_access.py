"""Scheduled-bus snapshot: release identity, semantic recount, and Local browser journeys."""

import hashlib
import json
import re
import statistics
from collections import defaultdict

import pytest
from lha import site_links
from playwright.sync_api import expect
from test_data import ROOT, data
from test_site import look_up

pytest_plugins = ["test_site"]
DATES = ["2027-01-05", "2027-01-09", "2027-01-10"]
ASSETS = {
    "bus-summary": "17b6ad38f0792b9a9dff9e2c2ed14c4749565b2795bc5ac23885f896ca8f5f44",
    "bus-postcodes": "221175a321562da12f4ca57946b58f529b53f917362ba20e31628ddf8e212d35",
    "sefton/bus-postcodes": "a212ba584b4a7aa9f23ed402eb8ad3909dc75f6a294d630ecddf70b5667080c3",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_bus_source_snapshot():
    """Bind the release to the independently checked source snapshot; no raw feed needed in CI."""
    summary = data("bus-summary")
    report = json.loads((ROOT / "tests/bus-source-audit.json").read_text())
    assert summary["dates"] == DATES
    assert summary["feed"]["feed_version"] == report["sourceFeed"] == "20270101_045843"
    assert (
        summary["sourceHashes"]["bods-nw.zip"]
        == report["bodsSha256"]
        == "252b4262b65f7f936e2c1f2ccabe423a737096fc0cf6e175a7ef1a03d8218e5c"
    )
    assert sha(ROOT / "pipeline/reviewed-bods-stops.json") == summary["reviewedReceiptSha256"] == report["reviewedReceiptSha256"]
    assert (
        summary["places"]["E08000012"]
        == report["boroughs"]["Liverpool"]
        == {"postcodes": 10618, "days": [[126, 10515, 9042], [128, 10478, 8651], [135, 10375, 7808]]}
    )
    assert (
        summary["places"]["E08000014"]
        == report["boroughs"]["Sefton"]
        == {"postcodes": 6713, "days": [[126, 6563, 4077], [128, 6553, 3777], [143, 6084, 2385]]}
    )
    # Both features use the same exact feed, but their cohorts and measures differ.
    indicator_sources = json.loads((ROOT / "pipeline/indicator-sources.json").read_text())
    assert indicator_sources["bus.zip"]["sha256"] == report["bodsSha256"]
    assert report["changedPostcodeDayRows"] == 10
    assert report["unchangedCoveragePlaceCount"] == 581
    assert report["unchangedFrequentDistanceCount"] == 51993
    assert {name: sha(ROOT / "site/data" / (name + ".js")) for name in ASSETS} == ASSETS

    # Recount every postcode's membership and area/ward/borough coverage using the
    # actual published index, independent of the generator; refuse missing or duplicate codes.
    links = site_links(ROOT / "site/data")
    by_place = defaultdict(list)
    seen = set()
    for prefix, district in (("", "E08000012"), ("sefton/", "E08000014")):
        shard = data(prefix + "bus-postcodes")
        assert shard["dates"] == DATES and shard["feedVersion"] == summary["feed"]["feed_version"]
        assert set(shard["postcodes"]) == {code for code, link in links.items() if link[0] == district}
        assert not seen.intersection(shard["postcodes"])
        seen.update(shard["postcodes"])
        for code, rows in shard["postcodes"].items():
            assert len(rows) == 3
            for i, (stop_id, distance, frequent, best) in enumerate(rows):
                assert 0 <= stop_id < len(shard["stops"])
                stop = shard["stops"][stop_id]
                daily, daytime, morning, midday, evening = stop[5][i]
                assert daily > 0 and 0 <= daytime <= daily
                assert morning + midday + evening == daytime
                assert 0 <= distance <= frequent
                assert (distance <= 400) == (best >= 0)
                assert (frequent <= 400) == (best >= 48)
                if distance <= 400:
                    assert best >= daytime
                for route, _ in stop[6][i]:
                    assert 0 <= route < len(shard["routes"])
            for place in links[code]:
                by_place[place].append(rows)
    assert len(seen) == 17331
    assert len(by_place) == len(summary["places"]) == 581
    assert set(by_place) == set(summary["places"])
    for place, rows in by_place.items():
        recorded = summary["places"][place]
        assert recorded["postcodes"] == len(rows)
        for i, (median, served, frequent) in enumerate(recorded["days"]):
            assert served == sum(row[i][1] <= 400 for row in rows)
            assert frequent == sum(row[i][2] <= 400 for row in rows)
            # The exact source median uses unrounded coordinates, while compact
            # postcode distances use ceil; the difference can be at most 1.5m.
            assert abs(median - statistics.median(row[i][1] for row in rows)) <= 1.5


@pytest.mark.parametrize(
    "prefix,postcode,stop,metres,daytime,frequent",
    [
        ("", "L182DD", "Wembley Road", 32, [210, 190, 117], [32, 32, 32]),
        ("sefton/", "PR84BL", "Birkdale Interchange", 62, [76, 65, 33], [62, 62, 619]),
        ("sefton/", "L376AE", "Park Avenue", 31, [12, 12, 11], [410, 441, 591]),
    ],
)
def test_bus_independently_recounted_examples(prefix, postcode, stop, metres, daytime, frequent):
    shard = data(prefix + "bus-postcodes")
    rows = shard["postcodes"][postcode]
    assert rows[0][1] == metres
    assert shard["stops"][rows[0][0]][1] == stop
    assert [row[2] for row in rows] == frequent
    assert [shard["stops"][r[0]][5][i][1] for i, r in enumerate(rows)] == daytime
    if postcode == "L376AE":
        assert shard["stops"][rows[0][0]][7] == "BODS timetable-listed; NaPTAN missing"
        assert shard["stops"][rows[2][0]][1] == "Harebell Close"
        assert not shard["stops"][rows[2][0]][7:]


@pytest.mark.parametrize(
    "postcode,stop,departures,sunday,shard",
    [
        ("L18 2DD", "Wembley Road", "210", "117", "bus-postcodes"),
        ("PR8 4BL", "Birkdale Interchange", "76", "33", "sefton/bus-postcodes"),
        ("L37 6AE", "Park Avenue", "12", "11", "sefton/bus-postcodes"),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_bus_exact_local_day_choice(visit, postcode, stop, departures, sunday, shard, width):
    page = visit(width=width)
    requests = []
    page.on("request", lambda req: requests.append(req.url))
    look_up(page, postcode)
    page.get_by_role("tab", name="Local").click()
    section = page.locator(".bus-access")
    expect(section.get_by_role("heading", name="Bus services nearby")).to_be_visible()
    expect(section.locator(".bus-day")).to_contain_text(stop)
    expect(section.locator(".bus-day")).to_contain_text(departures + " scheduled daytime departures")
    # Keep the distinct-trip area median unchanged alongside actual single-stop departures.
    daily = {"L18 2DD": (808, 708.5, 505), "PR8 4BL": (183, 154, 76), "L37 6AE": (147, 138, 98)}[postcode]
    indicators = page.locator(".indicators")
    expect(indicators.get_by_role("heading", name="Typical bus trips within 400 m")).to_be_visible()
    expect(indicators).to_contain_text("Area median, straight-line distance; not departures at one stop")
    expect(indicators.locator(".local-stats").first.locator("dt")).to_have_text(["Weekday", "Saturday", "Sunday"])
    expect(indicators).to_contain_text("January 2027 timetable sample")
    expect(section).to_contain_text("Timetable snapshot, not live arrivals")
    expect(section).to_contain_text("Straight-line distances")
    expect(section.get_by_role("link", name="Check current timetables")).to_have_attribute(
        "href", "https://www.merseytravel.gov.uk/timetables/"
    )
    expect(section.get_by_role("link", name="Sources and definitions")).to_have_attribute(
        "href", "#/sefton/sources" if shard.startswith("sefton/") else "#/sources"
    )
    expect(indicators.locator(".local-stats").first.locator("dd")).to_have_text([str(value) for value in daily])
    expect(section.locator(".bus-day")).not_to_contain_text("area median")
    expect(section.locator("select").locator("option")).to_have_text(
        [
            re.compile(r"Tuesday,? 5 January 2027"),
            re.compile(r"Saturday,? 9 January 2027"),
            re.compile(r"Sunday,? 10 January 2027"),
        ]
    )
    expect(section.locator(".bus-day")).to_contain_text(postcode)
    if postcode == "L37 6AE":
        expect(section.locator(".bus-day")).to_contain_text("BODS timetable-listed; NaPTAN missing")
        expect(section.locator(".bus-day")).to_contain_text("410 m")
    section.get_by_label("Scheduled services on").select_option("2")
    expect(section.locator(".bus-day")).to_contain_text(sunday + " scheduled daytime departures")
    if postcode == "L37 6AE":
        expect(section.locator(".bus-day")).to_contain_text("Harebell Close")
        expect(section.locator(".bus-day")).not_to_contain_text("NaPTAN missing")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("document.documentElement.style.fontSize = ''")
    assert len([url for url in requests if url.endswith("/" + shard + ".js")]) == 1
    assert len([url for url in requests if url.endswith("/bus-postcodes.js")]) == 1
    assert all(postcode.replace(" ", "") not in url.replace("%20", "") for url in requests + [page.url])
    page.get_by_role("tab", name="Homes").click()
    expect(section).to_have_count(0)
    page.get_by_role("tab", name="Local").click()
    expect(section.locator(".bus-day")).to_contain_text(stop)
    page.reload()
    expect(section.locator(".bus-day")).to_contain_text("Typical distance to a bus stop")


@pytest.mark.parametrize("route", ["area/E01006609", "sefton/ward/E05016345"])
@pytest.mark.parametrize("width", [320, 1280])
def test_bus_area_scope_and_lazy_loading(visit, route, width):
    page = visit("#/" + route, width=width)
    requests = []
    page.on("request", lambda req: requests.append(req.url))
    page.get_by_role("tab", name="Homes").click()
    assert not page.locator(".bus-access").count()
    page.get_by_role("tab", name="Local").click()
    section = page.locator(".bus-access")
    panel = section.locator(".bus-day")
    expect(panel.locator("dt")).to_have_text(
        ["Typical distance to a bus stop", "Postcodes within 400 m of a bus stop", "Within 400 m of frequent services"]
    )
    ward = route.startswith("sefton/")
    expect(panel.locator("dd")).to_have_text(["141 m", "97.2%", "30.2%"] if ward else ["118 m", "100%", "100%"])
    denominator = "Based on 318 postcodes in this ward." if ward else "Based on 28 postcodes in this area."
    expect(panel).to_contain_text(denominator)
    section.get_by_label("Scheduled services on").select_option("2")
    expect(panel.locator("dd")).to_have_text(["228 m", "65.7%", "19.2%"] if ward else ["118 m", "100%", "0%"])
    if not ward:
        indicators = page.locator(".indicators")
        expect(indicators.get_by_role("heading", name="Typical bus trips within 400 m")).to_be_visible()
        expect(indicators.locator(".local-stats").first.locator("dt")).to_have_text(["Weekday", "Saturday", "Sunday"])
        expect(indicators.locator(".local-stats").first.locator("dd")).to_have_text(["376", "322", "184"])
        expect(indicators.get_by_role("heading", name="Air quality (2025)")).to_be_visible()
        air = indicators.locator(".local-stats").last
        expect(air.locator("dt").first).to_contain_text("Nitrogen dioxide (NO₂)")
        expect(air.locator("dt").last).to_contain_text("Fine particles (PM₂.₅)")
        expect(air.locator("dt small")).to_have_text(
            ["Above WHO recommended level (10 µg/m³)", "Above WHO recommended level (5 µg/m³)"]
        )
        expect(indicators.locator(".local-stats").last.locator("dd")).to_have_text(["16.8 µg/m³", "7.4 µg/m³"])
        expect(indicators).to_contain_text("Annual modelled background levels")
        expect(indicators).to_contain_text("Lower is better")
    expect(section.get_by_role("link", name="Sources and definitions")).to_be_visible()
    assert not any(url.endswith("/bus-postcodes.js") for url in requests)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_bus_offline(visit, base):
    page = visit(base=base, width=320)
    look_up(page, "PR8 4BL")
    page.get_by_role("tab", name="Local").click()
    section = page.locator(".bus-access")
    expect(section.locator(".bus-day")).to_contain_text("Birkdale Interchange")
    section.get_by_label("Scheduled services on").select_option("2")
    expect(section.locator(".bus-day")).to_contain_text("33 scheduled daytime departures")
    expect(section.locator(".bus-day")).to_contain_text("619 m")


def test_bus_missing_exact_shard_not_presented_as_area(visit):
    page = visit(width=320)
    look_up(page, "PR8 4BL")
    page.get_by_role("tab", name="Homes").click()
    page.evaluate("""() => {
        const load = OL.load;
        OL.load = (...args) => args[0] === "sefton/bus-postcodes"
            ? Promise.reject(new Error("synthetic missing bus shard"))
            : load(...args);
    }""")
    page.get_by_role("tab", name="Local").click()
    section = page.locator(".bus-access")
    expect(section).to_contain_text("Bus timetable figures unavailable")
    expect(section).not_to_contain_text("Typical distance to a bus stop")
    expect(section.get_by_role("link", name="Check current timetables")).to_be_visible()


def test_bus_sources_include_snapshot_dates(visit):
    page = visit("#/sources")
    detail = page.locator("details").filter(has=page.get_by_text("Bus services nearby", exact=True))
    detail.locator("summary").click()
    expect(detail).to_contain_text("5, Saturday 9 and Sunday 10 January 2027")
    expect(detail).to_contain_text("Park Avenue in Formby and Woodend Lane in Speke")
    expect(detail).to_contain_text("not current departures")
    expect(detail).to_contain_text("counts each distinct daily trip once")
    expect(detail).to_contain_text("in either direction within 400 m in a straight line of a postcode centre")
    expect(detail).to_contain_text("Frequent services means a stop with at least 48 scheduled daytime pickups (7am to 7pm)")
    expect(detail).to_contain_text("four per hour on average, not a fixed interval or the same route or destination")
    expect(detail).to_contain_text("These measures are not added together")
    air = page.locator("details").filter(has=page.get_by_text("Air quality", exact=True))
    air.locator("summary").click()
    expect(air).to_contain_text("Defra 2025 modelled annual background concentrations")
    expect(air).to_contain_text("1 km grid values at postcode centres")
    expect(air).to_contain_text("Roadside levels can differ")
    expect(air).to_contain_text("recommend 10 µg/m³ for NO₂ and 5 µg/m³ for PM₂.₅")
    expect(air).to_contain_text("not legal limits or a guarantee of no harm")


def test_local_stats_preserve_zeros_and_small_positive_coverage(visit):
    page = visit()
    assert page.evaluate(
        "[busCoverage(0, 10000), busCoverage(10000, 10000), busCoverage(2, 3), "
        "busCoverage(1, 10000), busCoverage(9999, 10000), busCoverage(1, 2)]"
    ) == ["0%", "100%", "66.7%", "<0.1%", ">99.9%", "50%"]
    assert page.evaluate("localStats([['Zero', 0], ['Missing', null]])").endswith(
        "<div><dt>Zero</dt><dd>0</dd></div><div><dt>Missing</dt><dd>Unavailable</dd></div></dl>"
    )
    html = page.evaluate("localIndicators({c: 'x', at: {indicators: {areas: {x: [null, 5, 0, null, 1]}}}}, 'local')")
    assert "At/below WHO recommended level (5 µg/m³)" in html
    assert "WHO recommended level (10 µg/m³)" not in html
    assert "<dd>0</dd>" in html and html.count("<dd>Unavailable</dd>") == 2
