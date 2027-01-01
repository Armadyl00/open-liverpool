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
    city = SimpleNamespace(
        patterns={"Example Street": None},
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
