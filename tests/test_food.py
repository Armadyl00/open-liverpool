"""Check every hygiene record against the source, and the common phone and desktop journeys."""

import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from types import SimpleNamespace

import facts as pipeline_facts
import pytest
from playwright.sync_api import expect
from test_data import ROOT, core, data, facts, postcodes, search
from test_site import look_up

pytest_plugins = ["test_site"]

food = data("food")
places = food["places"]


def test_register_keeps_status_and_drops_private_address_fields():
    names = {street for street, _ in search["streets"]}
    assert len({s[3] for s in places}) == len(places) > 4000
    assert food["date"] == facts["city"]["foodDate"]
    # Hidden addresses may count towards totals, never expose a business ID outside the public directory.
    public_ids = {s[3] for s in places}
    assert set(facts["city"]["pending"]) <= public_ids
    for key in ("low", "old"):
        assert {row[3] for row in facts["city"][key]} <= public_ids
    assert {row[3] for area in facts["areas"] for row in area["shops"]} <= public_ids
    assert {s[7] for s in places if s[7]} == set(facts["city"]["foodStreets"]) <= names
    assert len(facts["city"]["foodStreets"]) > 600
    for name, score, rated, key, kind, area, ward, _street in places:
        assert name and kind and key > 0
        assert (area is None) == (ward is None)
        if type(score) is int:
            assert 0 <= score <= 5 and rated <= food["date"]
        else:
            assert score in ("AwaitingInspection", "Exempt")
    for level, column in (("areas", 5), ("wards", 6)):
        totals = Counter(s[column] for s in places)
        assert [a["food"] for a in facts[level]] == [totals[i] for i in range(len(core[level]))]
    assert 0 <= facts["city"]["take"] - sum(s[4] == "Takeaway" for s in places) < 10  # the rest have hidden addresses


def test_every_business_agrees_with_fsa():
    path = ROOT / "raw/food_Liverpool.xml"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    doc = ET.parse(path)
    assert food["date"] == doc.findtext("Header/ExtractDate")
    entries = {int(e.findtext("FHRSID")): e for e in doc.iter("EstablishmentDetail")}
    assert len(entries) == int(doc.findtext("Header/ItemCount"))
    assert {s[3] for s in places} == {key for key, e in entries.items() if e.findtext("PostCode")}  # none with a hidden address
    for name, score, rated, key, _, area, ward, street in places:
        e = entries[key]
        assert (name, str(score), rated) == (
            e.findtext("BusinessName").strip(),
            e.findtext("RatingValue"),
            e.findtext("RatingDate") or None,
        )
        assert (key in facts["city"]["pending"]) == (e.findtext("NewRatingPending") == "True")
        code = (e.findtext("PostCode") or "").replace(" ", "")
        if code in postcodes:
            i, *w = postcodes[code]
            assert (area, ward) == (i, w[0] if w else core["areas"][i]["w"])
        else:
            assert area is None and ward is None
        if not code:
            assert street is None
    assert sum(s[7] == "Lark Lane" for s in places) == sum(
        any((e.findtext(f"AddressLine{i}") or "").endswith("Lark Lane") for i in range(1, 5)) and bool(e.findtext("PostCode"))
        for e in entries.values()
    )


def test_food_search_on_disk_and_online(visit, base):
    page = visit(base=base)
    page.get_by_role("link", name="Food hygiene ratings").click()
    search = page.get_by_role("searchbox")
    search.fill("lark ln")
    expected = [s for s in places if s[7] == "Lark Lane"]
    expect(page.get_by_role("status")).to_contain_text(f"of {len(expected)} businesses")
    while page.locator(".morefood").is_visible():
        page.locator(".morefood").click()
    rows = page.locator(".food tbody tr")
    expect(rows).to_have_count(len(expected))
    assert all("Lark Lane" in t for t in rows.locator("td:first-of-type").all_text_contents())
    assert "lark" not in page.url.lower()
    page.get_by_role("combobox", name="Order").select_option("low")
    values = [int(x) for x in rows.locator("td b").all_text_contents()]
    assert values and values == sorted(values)
    page.get_by_role("combobox", name="Rating").select_option("AwaitingInspection")
    expect(rows).to_have_count(sum(s[1] == "AwaitingInspection" for s in expected))
    expect(rows.first).to_contain_text("Awaiting inspection")
    expect(rows.first.locator("a")).to_have_attribute("href", re.compile(r"https://ratings.food.gov.uk/business/\d+$"))
    page.get_by_role("button", name="Clear filters").click()
    expect(search).to_have_value("")
    expect(rows).to_have_count(20)


def test_street_and_area_are_distinct(visit):
    page = visit(width=390)
    look_up(page, "Smithdown Road")
    page.wait_for_url(re.compile(r"#/area/E01"))
    area = page.evaluate('core.areas.findIndex(a=>a.c===address().split("/")[1].split("?")[0])')
    page.get_by_role("tab", name="Local").click()
    page.locator(".localfood").get_by_role("link", name="On Smithdown Road").click()
    expect(page.get_by_role("status")).to_contain_text(str(sum(s[7] == "Smithdown Road" for s in places)))
    page.go_back()
    page.locator(".localfood").get_by_role("link", name="In this area").click()
    expected = facts["areas"][area]["food"]
    expect(page.get_by_role("status")).to_contain_text(str(expected))
    expect(page.locator(".food .lead")).to_contain_text(core["areas"][area]["n"])
    page.get_by_role("link", name="Search all of Liverpool").click()
    expect(page.get_by_role("status")).to_contain_text(f"{len(places):,}")


def test_zero_and_waiting_are_different(visit):
    page = visit("#/food", width=320)
    page.get_by_role("combobox", name="Rating").select_option("0")
    rows = page.locator(".food tbody tr")
    expect(rows).to_have_count(20)
    assert set(rows.locator("td b").all_text_contents()) == {"0"}
    for score in ["Exempt", "AwaitingInspection", "5"]:
        page.get_by_role("combobox", name="Rating").select_option(score)
        assert page.evaluate("document.documentElement.scrollWidth") <= 320
    page.get_by_role("searchbox").fill("no such business <img>")
    expect(page.get_by_role("status")).to_contain_text("No matches")
    expect(page.locator(".food table")).to_be_hidden()
    page.get_by_role("button", name="Clear filters").click()
    expect(page.get_by_role("searchbox")).to_be_focused()
    expect(page.locator(".food table")).to_be_visible()


def test_incomplete_download_keeps_the_last_good_files(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(ROOT / "pipeline"))
    import fetch

    def xml(name, count):
        return f"""<FHRSEstablishment><Header><ExtractDate>2026-01-02</ExtractDate><ItemCount>{count}</ItemCount>
          <ReturnCode>Success</ReturnCode></Header><EstablishmentDetail><BusinessName>Cafe</BusinessName>
          <FHRSID>27</FHRSID><LocalAuthorityName>{name}</LocalAuthorityName><NewRatingPending>False</NewRatingPending>
          <RatingValue>AwaitingInspection</RatingValue></EstablishmentDetail></FHRSEstablishment>""".encode()

    files = {name: xml(name, 1) for name in ("Liverpool", "Sefton")}
    items = [{"Name": name, "FileName": name} for name in files]

    def get(url, **_):
        if url == fetch.FOOD:
            return SimpleNamespace(json=lambda: {"authorities": items})
        return SimpleNamespace(content=files[url])

    monkeypatch.setattr(fetch, "get", get)
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "FOOD_COMPARED", list(files))
    summary = tmp_path / "food_cities.json"
    fetch.food(summary)
    before = {f: f.read_bytes() for f in tmp_path.iterdir()}
    files["Liverpool"] = files["Liverpool"].replace(b"Cafe", b"Bakery")
    files["Sefton"] = xml("Sefton", 2)
    with pytest.raises(ValueError, match="Incomplete"):
        fetch.food(summary)
    assert before == {f: f.read_bytes() for f in tmp_path.iterdir()}


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_homepage_food_count_matches_directory(prefix):
    directory = data(f"{prefix}food")
    city = data(f"{prefix}facts")["city"]
    assert len({row[3] for row in directory["places"]}) == len(directory["places"])
    assert city["foodDate"] == directory["date"]
    assert city["foodBusinesses"] == len(directory["places"])


@pytest.mark.parametrize("borough", ["liverpool", "sefton"])
def test_food_build_counts_the_published_directory(tmp_path, monkeypatch, borough):
    # Rated, awaiting and exempt businesses count; hidden records do not. The
    # directory includes public postcodes which cannot be matched to a ward.
    def body(name):
        rows = [("5", "L1 1AA"), ("AwaitingInspection", "L1 1AA"), ("Exempt", "XX1 1XX"), ("5", "")]
        items = "".join(
            f"<EstablishmentDetail><BusinessName>Example {i}</BusinessName><BusinessType>Restaurant/Cafe/Canteen</BusinessType>"
            f"<FHRSID>{i}</FHRSID><LocalAuthorityName>{name}</LocalAuthorityName><RatingValue>{rating}</RatingValue>"
            f"<RatingDate>{'2026-01-01' if rating.isdigit() else ''}</RatingDate><PostCode>{postcode}</PostCode>"
            "<NewRatingPending>False</NewRatingPending></EstablishmentDetail>"
            for i, (rating, postcode) in enumerate(rows, 1)
        )
        return (
            "<FHRSEstablishment><Header><ExtractDate>2026-02-01</ExtractDate><ItemCount>4</ItemCount>"
            "<ReturnCode>Success</ReturnCode></Header>" + items + "</FHRSEstablishment>"
        )

    for place in pipeline_facts.PLACES.values():
        (tmp_path / f"food_{place.name}.xml").write_text(body(place.name))
    (tmp_path / "food_cities.json").write_text(json.dumps({"Example": [1, 4]}))
    monkeypatch.setattr(pipeline_facts, "RAW", tmp_path)
    monkeypatch.setattr(pipeline_facts, "HERE", pipeline_facts.PLACES[borough])
    monkeypatch.setattr(pipeline_facts.build, "postcode_points", lambda: {"L11AA": (1, 2)})
    city = SimpleNamespace(
        patterns={"Example Street": None},
        postcodes={"L11AA": (0, 0)},
        to_map=lambda points: points,
        out={"city": {}, "areas": [{}], "wards": [{}]},
        find=lambda postcode: (0, 0) if postcode == "L1 1AA" else None,
        busiest=lambda addresses: [],
    )
    pipeline_facts.food(city)
    assert city.out["city"]["foodBusinesses"] == len(city.directory["places"]) == 3
    assert city.out["areas"][0]["food"] == city.out["wards"][0]["food"] == 2
    assert city.out["city"]["take"] == 0


@pytest.mark.parametrize("prefix", ["", "sefton/"])
@pytest.mark.parametrize("width", [390, 1280])
def test_homepage_food_metric(visit, prefix, width):
    directory = data(f"{prefix}food")
    page = visit(f"#/{prefix}", width=width)
    link = page.locator(".index a").filter(has_text="Food hygiene ratings")
    expect(link.locator("b")).to_have_text(f"{len(directory['places']):,} businesses")
    assert page.evaluate("!OL.store[(borough.path || '') + 'food']")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    link.click()
    expect(page.get_by_role("heading", name="Food hygiene ratings")).to_be_visible()
    expect(page.get_by_role("status")).to_contain_text(f"of {len(directory['places']):,} businesses")


def test_food_locations_only_use_public_coordinates_and_postcode_fallback():
    import ratings

    fixture = b"""<FHRSEstablishment><Header><ExtractDate>2027-01-01</ExtractDate><ItemCount>1</ItemCount>
      <ReturnCode>Success</ReturnCode></Header><EstablishmentDetail><BusinessName>Cafe</BusinessName>
      <FHRSID>27</FHRSID><LocalAuthorityName>Liverpool</LocalAuthorityName><NewRatingPending>False</NewRatingPending>
      <RatingValue>AwaitingInspection</RatingValue><PostCode>L1 8JQ</PostCode>
      <AddressLine1>Test Street</AddressLine1>
      <Geocode><Longitude>-3.00</Longitude><Latitude>53.4</Latitude></Geocode></EstablishmentDetail></FHRSEstablishment>"""
    date, records = ratings.records(fixture, "Liverpool")
    assert date == "2027-01-01"
    exact = records[0]
    rows = [
        exact,
        dict(exact, FHRSID="28", PostCode=None),
        dict(exact, FHRSID="29", Geocode={"Latitude": "NaN", "Longitude": "0"}),
        dict(exact, FHRSID="30", PostCode="XX1 1XX", Geocode=None),
        dict(exact, FHRSID="31", Geocode={"Latitude": "0", "Longitude": "0"}),
        dict(exact, FHRSID="32", PostCode="L1 8JQ", Geocode={"Latitude": "53.4", "Longitude": "inf"}),
        dict(exact, FHRSID="33", PostCode=None, Geocode=None),
        dict(exact, FHRSID="34", AddressLine1=None),
    ]
    points = ratings.locations(rows, {"L18JQ": [1, 2]}, lambda lon, lat: (lon * 100, lat * 100))
    assert points == {"27": [-300, 5340], "29": [1, 2, 1], "31": [1, 2, 1], "32": [1, 2, 1]}


@pytest.mark.parametrize("council", ["Liverpool", "Sefton"])
def test_generated_food_distance_payload_matches_directory(council):
    # The old snapshot lacks the optional payload. Once rebuilt, all location records must match the same extract.

    path = "" if council == "Liverpool" else "sefton/"
    directory = data(path + "food")
    if "locationVersion" not in directory:
        pytest.skip("run the normal food refresh/build to create the distance payload")
    assert directory["locationVersion"] == 1
    assert directory["date"] == data(path + "facts")["city"]["foodDate"]
    assert set(directory["locations"]) <= {str(s[3]) for s in directory["places"]}
    assert set(directory["postcodeLocations"]) == {r.split(":")[0] for r in data(path + "search")["postcodes"].split()}
    assert all(len(point) == 2 and all(type(v) is int for v in point) for point in directory["postcodeLocations"].values())
    assert all(len(point) in (2, 3) and all(type(v) is int for v in point) for point in directory["locations"].values())


@pytest.mark.parametrize("council", ["Liverpool", "Sefton"])
def test_generated_food_locations_match_raw_source(council):
    import math

    path = "" if council == "Liverpool" else "sefton/"
    directory = data(path + "food")
    raw = ROOT / f"raw/food_{council}.xml"
    if "locationVersion" not in directory or not raw.exists():
        pytest.skip("run the normal food refresh/build for the raw-source distance recount")
    doc = ET.parse(raw)
    assert doc.findtext("Header/ExtractDate") == directory["date"]
    origin = data(path + "core")["origin"]
    size = 256 * 2**18
    expected = {}
    for row in doc.iter("EstablishmentDetail"):
        code = row.findtext("PostCode")
        if not code or not any((row.findtext(f"AddressLine{i}") or "").strip() for i in range(1, 5)):
            continue
        key = row.findtext("FHRSID")
        try:
            latitude = float(row.findtext("Geocode/Latitude"))
            longitude = float(row.findtext("Geocode/Longitude"))
        except (ValueError, TypeError):
            latitude, longitude = math.nan, math.nan
        if 49 <= latitude <= 61 and -9 <= longitude <= 3:
            x = (longitude + 180) * size / 360
            y = (1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) * size / 2
            expected[key] = [round(x - origin[0]), round(y - origin[1])]
        elif code.replace(" ", "").upper() in directory["postcodeLocations"]:
            expected[key] = [*directory["postcodeLocations"][code.replace(" ", "").upper()], 1]
    assert directory["locations"] == expected


def test_old_food_snapshot_nearest_is_disabled(visit):
    page = visit("#/food")
    if "locationVersion" in food:
        pytest.skip("the data has been rebuilt")
    expect(page.locator("option[value=nearest]")).to_have_attribute("disabled", "")
    expect(page.locator(".food-nearest")).to_be_hidden()


@pytest.mark.parametrize("council,width", [("Liverpool", 320), ("Sefton", 1280)])
def test_food_nearest_orders_all_ratings_and_keeps_origin_private(visit, council, width):
    import json
    import math

    page = visit(width=width)
    # Synthetic versioned payload with real postcode format and independent distance oracle.
    # The production directory is untouched; synthetic IDs intentionally don't refer to any real business.
    rows = [
        ["Tie B fixture", 5, "2026-12-28", 990006, "Takeaway", 0, 0, "Test Street"],
        ["Unknown fixture", 4, "2026-12-29", 990004, "Shop", 0, 0, "Test Street"],
        ["Closest fixture", "AwaitingInspection", None, 990001, "Shop", 0, 0, "Test Street"],
        ["Tie A fixture", 5, "2026-12-30", 990005, "Takeaway", 0, 0, "Test Street"],
        ["Fallback fixture", 5, "2026-12-29", 990003, "Takeaway", 0, 0, "Test Street"],
    ]
    path = "" if council == "Liverpool" else "sefton/"
    other = "sefton/" if council == "Liverpool" else ""
    origin = "PR84BL" if council == "Liverpool" else "L18JQ"
    local_origin = "L18JQ" if council == "Liverpool" else "PR84BL"
    current = {
        "date": data(path + "facts")["city"]["foodDate"],
        "locationVersion": 1,
        "postcodeLocations": {local_origin: [2000, 0]},
        "locations": {"990001": [0, 0], "990005": [1000, 0], "990006": [1000, 0], "990003": [2000, 0, 1]},
        "places": rows,
    }
    foreign = {
        **current,
        "date": data(other + "facts")["city"]["foodDate"],
        "postcodeLocations": {origin: [0, 0]},
    }

    for prefix, payload in [(path, current), (other, foreign)]:
        page.route(
            f"**/data/{prefix}food.js",
            lambda route, _request, prefix=prefix, payload=payload: route.fulfill(
                content_type="application/javascript", body=f"OL.data({json.dumps(prefix + 'food')},{json.dumps(payload)});"
            ),
        )
    requests = []
    page.on("request", lambda request: requests.append((request.url, request.post_data)))
    page.evaluate("(path) => go(HOME + path + 'food')", path)
    page.get_by_role("combobox", name="Order").select_option("nearest")
    page.get_by_role("textbox", name="Full postcode").fill(origin)
    page.get_by_role("button", name="Find nearest").click()
    first = page.locator(".food tbody tr")
    expect(first.first).to_contain_text("Closest fixture")
    expect(first.last).to_contain_text("Unknown fixture")
    assert first.locator("th a").all_text_contents() == [
        "Closest fixture",
        "Tie A fixture",
        "Tie B fixture",
        "Fallback fixture",
        "Unknown fixture",
    ]
    expect(first.nth(0).locator(".food-distance")).to_have_text("Under 50 m")
    expect(first.nth(3).locator(".food-distance")).to_contain_text("postcode estimate")
    expect(first.nth(4).locator(".food-distance")).to_have_text("Distance unavailable")
    # Independent Haversine oracle for a horizontal offset in zoom-18 world pixels.
    size = 256 * 2**18
    latitude = math.atan(math.sinh(math.pi * (1 - 2 * core["origin"][1] / size)))
    expected = 2 * 6371000 * math.asin(math.cos(latitude) * math.sin(math.pi * 1000 / size))
    expect(first.nth(1).locator(".food-distance")).to_have_text(f"{round(expected / 50) * 50} m")
    assert origin.lower() not in page.url.lower()
    assert all(origin.lower() not in str(item).lower() for item in requests)
    assert origin.lower() not in page.evaluate("JSON.stringify([localStorage, sessionStorage, history.state])").lower()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.get_by_role("combobox", name="Rating").select_option("5")
    expect(first).to_have_count(3)
    expect(first.first).to_contain_text("Tie A fixture")
    page.get_by_role("textbox", name="Full postcode").fill(local_origin)
    page.get_by_role("button", name="Find nearest").click()
    expect(first.first).to_contain_text("Fallback fixture")
    # The second borough's data must match its own published extract before its postcode origin is used.
    page.evaluate("(prefix) => OL.store[prefix + 'food'].date = '2025-01-01'", other)
    page.get_by_role("textbox", name="Full postcode").fill(origin)
    page.get_by_role("button", name="Find nearest").click()
    expect(page.locator(".food-nearest .cap")).to_contain_text("Postcode locations unavailable")
    expect(page.locator(".food-distance")).to_have_count(0)
    page.get_by_role("textbox", name="Full postcode").fill("NOT A CODE")
    page.get_by_role("button", name="Find nearest").click()
    expect(page.locator(".food-nearest .cap")).to_contain_text("Enter a full Liverpool or Sefton postcode")
    expect(page.locator(".food-distance")).to_have_count(0)
    page.get_by_role("button", name="Clear filters").click()
    expect(page.locator(".food-nearest")).to_be_hidden()
    expect(page.get_by_role("combobox", name="Order")).to_have_value("new")
    expect(page.locator(".food-nearest input")).to_have_value("")


@pytest.mark.parametrize(
    "prefix,origin_prefix,postcode",
    [("", "", "L18JQ"), ("sefton/", "sefton/", "PR84BL"), ("", "sefton/", "PR84BL"), ("sefton/", "", "L18JQ")],
)
def test_real_food_nearest_matches_independent_haversine(visit, prefix, origin_prefix, postcode):
    import math

    directory = data(prefix + "food")
    if "locationVersion" not in directory:
        pytest.skip("run the food refresh first")
    world = 256 * 2**18
    ox, oy = data(prefix + "core")["origin"]

    def latlon(point):
        x, y = point[:2]
        return math.atan(math.sinh(math.pi * (1 - 2 * (y + oy) / world))), math.radians(360 * (x + ox) / world - 180)

    a, b = latlon(data(origin_prefix + "food")["postcodeLocations"][postcode])

    def metres(point):
        c, d = latlon(point)
        return (
            2
            * 6371000
            * math.asin(math.sqrt(math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2))
        )

    values = {int(k): metres(point) for k, point in directory["locations"].items()}
    expected = sorted(values.values())[:20]
    page = visit(f"#/{prefix}food")
    requests = []
    page.on("request", lambda request: requests.append((request.url, request.post_data)))
    if origin_prefix != prefix:
        for asset in ("core", "about"):
            page.route(f"**/data/{origin_prefix}{asset}.js", lambda route: route.abort())
    page.get_by_role("combobox", name="Order").select_option("nearest")
    page.get_by_role("textbox", name="Full postcode").fill(postcode)
    page.get_by_role("button", name="Find nearest").click()
    expect(page.locator(".food-nearest .cap")).to_contain_text("Straight-line distance")
    ids = [int(a.get_attribute("href").rsplit("/", 1)[1]) for a in page.locator(".food tbody th a").all()]
    assert len(ids) == 20
    assert [values[k] for k in ids] == pytest.approx(expected, abs=1e-5)
    assert postcode not in page.url
    assert all(postcode.lower() not in str(item).lower() for item in requests)
    assert postcode.lower() not in page.evaluate("JSON.stringify([localStorage, sessionStorage, history.state])").lower()
    if origin_prefix != prefix:
        assert not any(url.endswith(f"/data/{origin_prefix}{asset}.js") for url, _ in requests for asset in ("core", "about"))
        for asset in ("food", "facts"):
            assert any(url.endswith(f"/data/{origin_prefix}{asset}.js") for url, _ in requests)


def test_food_nearest_retries_a_required_extract(browser, server):
    # A network failure is intentional here; unlike visit(), the context does not reject the expected console error.
    with browser.new_context() as context:
        page = context.new_page()
        page.goto(server + "#/food")
        facts_route = "**/data/sefton/facts.js"
        page.route(facts_route, lambda route: route.abort())
        page.get_by_role("combobox", name="Order").select_option("nearest")
        page.get_by_role("textbox", name="Full postcode").fill("PR84BL")
        page.get_by_role("button", name="Find nearest").click()
        expect(page.locator(".food-nearest .cap")).to_contain_text("Postcode locations unavailable")
        expect(page.locator(".food-distance")).to_have_count(0)
        page.unroute(facts_route)
        page.get_by_role("button", name="Find nearest").click()
        expect(page.locator(".food-nearest .cap")).to_contain_text("Straight-line distance")
        expect(page.locator(".food-distance")).to_have_count(20)


def test_food_audited_source_snapshot():
    """Independent FSA recount digests from the 1 January 2027 extracts; no private raw files needed in CI."""
    import hashlib
    import json

    source = json.loads((ROOT / "tests/food-source-2027-01-01.json").read_text())

    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    for prefix in ("", "sefton/"):
        expected = source[prefix.rstrip("/") or "liverpool"]
        directory = data(prefix + "food")
        values = data(prefix + "facts")
        if directory["date"] != expected["date"]:
            pytest.skip("source audit is for 1 January 2027; record fresh evidence for a new extract")
        assert directory["locationVersion"] == 1
        assert len(directory["places"]) == expected["public"]
        assert len(directory["locations"]) == expected["coordinates"]
        assert len(directory["postcodeLocations"]) == expected["postcode_origins"]
        assert digest(sorted((row[:7] for row in directory["places"]), key=lambda r: r[3])) == expected["directory"]
        assert digest(directory["locations"]) == expected["locations"]
        assert digest(directory["postcodeLocations"]) == expected["postcodeLocations"]
        city = {key: values["city"][key] for key in expected["cityFields"]}
        city["unrated"] = dict(city["unrated"])
        assert digest(city) == expected["city"]
        assert digest([{key: row[key] for key in ("food", "take", "shops")} for row in values["areas"]]) == expected["areas"]
        assert digest([{key: row[key] for key in ("food", "take")} for row in values["wards"]]) == expected["wards"]
