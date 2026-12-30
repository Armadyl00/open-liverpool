"""Councillors, MPs and mentions in Parliament on the ward pages."""

import csv
import re
import sys

import pytest
from playwright.sync_api import expect
from test_data import ROOT, data

pytest_plugins = ["test_site"]

PLACES = {"Liverpool": "", "Sefton": "sefton/"}
COUNCIL = {name: data(path + "council") for name, path in PLACES.items()}
CORE = {name: data(path + "core") for name, path in PLACES.items()}


def ward(place, name):
    return COUNCIL[place]["wards"][[w["n"] for w in CORE[place]["wards"]].index(name)]


def code(place, name):
    return next(w["c"] for w in CORE[place]["wards"] if w["n"] == name)


def mentions():
    with (ROOT / "pipeline" / "mentions.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_every_ward_has_its_councillors_and_an_mp():
    assert sum(len(w["people"]) for w in COUNCIL["Liverpool"]["wards"]) == 85
    assert [len(w["people"]) for w in COUNCIL["Sefton"]["wards"]] == [3] * 22
    for name, found in COUNCIL.items():
        assert len(found["wards"]) == len(CORE[name]["wards"])
        assert all(w["seats"] and w["people"] for w in found["wards"])
        assert all(mp and party for _, mp, party in found["seats"])


def test_split_wards_list_each_constituency():
    seats = lambda place, name: {COUNCIL[place]["seats"][i][0] for i in ward(place, name)["seats"]}
    assert seats("Liverpool", "Speke") == {"Liverpool Garston"}
    assert seats("Liverpool", "Anfield") == {"Liverpool Riverside", "Liverpool West Derby"}
    assert seats("Sefton", "Aintree & Maghull South") == {"Sefton Central", "Liverpool Walton"}


def test_mentions_name_the_place_and_are_not_titles_or_clubs():
    rows = mentions()
    assert len({(r["name"], r["id"]) for r in rows}) == len(rows)
    for r in rows:
        assert re.search(rf"(?<![\w-]){re.escape(r['name'])}(?![\w-])", r["quote"]), r
        assert re.fullmatch(r"20\d\d-\d\d-\d\d", r["date"]) and r["house"] in ("Commons", "Lords")
        assert not re.search(rf"(Lord|Baroness) \w+ of {r['name']}|{r['name']} (Football Club|FC)", r["quote"]), r


def test_a_speech_counts_once_in_a_ward():
    for found in COUNCIL.values():
        for w in found["wards"]:
            links = [found["speeches"][i][4] for i in w.get("said", [])]
            assert len(set(links)) == len(links)
            dates = [found["speeches"][i][0] for i in w.get("said", [])]
            assert dates == sorted(dates, reverse=True)
    assert len(ward("Liverpool", "Toxteth")["said"]) == 28
    assert ward("Liverpool", "Dingle")["said"] == []
    assert "said" not in ward("Sefton", "Bootle East")


def test_every_mention_is_used():
    sys.path.insert(0, str(ROOT / "pipeline"))
    names = {r["name"] for r in mentions()}
    shown = {n for found in COUNCIL.values() for w in found["wards"] for n in w.get("names", [])}
    assert names <= shown


@pytest.mark.parametrize("width", [390, 1280])
def test_council_on_a_ward_page(visit, width):
    page = visit(f"#/ward/{code('Liverpool', 'Toxteth')}", width=width)
    box = page.locator(".council")
    expect(box.get_by_role("heading", name="Mentioned in Parliament")).to_be_visible()
    expect(box).to_contain_text("We found Toxteth mentioned 28 times in debates since 2016.")
    expect(box.locator(".speeches li")).to_have_count(5)
    box.get_by_role("button", name="Show all 28").click()
    expect(box.locator(".speeches li")).to_have_count(28)
    expect(box.locator(".speeches li").nth(5).locator("a")).to_be_focused()
    assert box.locator(".speeches a").first.get_attribute("href").startswith("https://hansard.parliament.uk/")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_council_without_a_count(visit):
    page = visit(f"#/sefton/ward/{code('Sefton', 'Bootle East')}")
    expect(page.locator(".council")).to_contain_text("Peter Dowd")
    expect(page.locator(".council")).not_to_contain_text("Mentioned in Parliament")
