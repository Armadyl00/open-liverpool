"""Bank branches: the official yearly count, and the named branches on OpenStreetMap."""

import csv
import sys

import pytest
from playwright.sync_api import expect
from test_data import ROOT, data

pytest_plugins = ["test_site"]

PLACES = {"Liverpool": "", "Sefton": "sefton/"}
FACTS = {name: data(path + "facts") for name, path in PLACES.items()}
CORE = {name: data(path + "core") for name, path in PLACES.items()}


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("name", PLACES)
def test_yearly_counts_match_the_source(name):
    city = FACTS[name]["city"]
    for place, shown in ((name, city["banks"]), ("England", city["banksEngland"])):
        rows = [r for r in raw("banks.csv") if r["place"] == place]
        assert shown == [[int(r[k]) for k in ("year", "banks", "societies")] for r in rows]
        years = [y for y, *_ in shown]
        assert years == list(range(2012, years[-1] + 1)) and years[-1] >= 2026
        assert all(n % 5 == 0 for _, *counts in shown for n in counts)


def test_known_counts():
    ends = {name: (f["city"]["banks"][0], f["city"]["banks"][14]) for name, f in FACTS.items()}
    assert ends == {"Liverpool": ([2012, 85, 5], [2026, 35, 10]), "Sefton": ([2012, 50, 5], [2026, 15, 5])}


def test_every_mapped_branch_is_in_one_borough_at_most():
    names = [r["name"] for r in raw("branches.csv")]
    assert not any("credit union" in n.lower() for n in names)
    shown = [b["n"] for f in FACTS.values() for b in f["banks"]]
    assert 30 < len(shown) < len(names) and set(shown) <= set(names)
    for f in FACTS.values():
        spots = [(b["n"], b["x"], b["y"]) for b in f["banks"]]
        for i, (n, x, y) in enumerate(spots):  # the same bank mapped as a building and as a point
            assert not any(n == m and abs(x - v) + abs(y - w) < 40 for m, v, w in spots[i + 1 :]), n


def test_a_missing_year_or_place_stops_the_download(monkeypatch, tmp_path):
    sys.path.insert(0, str(ROOT / "pipeline"))
    fetch = pytest.importorskip("fetch")
    row = lambda year, place, code: {"DATE_NAME": year, "GEOGRAPHY_NAME": place, "INDUSTRY_CODE": code, "OBS_VALUE": "5"}
    rows = [row(y, p, c) for y in ("2012", "2013", "2014") for p in ("Liverpool", "Sefton", "England") for c in fetch.BANKS]
    path = tmp_path / "banks.csv"
    monkeypatch.setattr(fetch, "workplaces", lambda **_: rows)
    fetch.banks(path)
    assert len(path.read_text().splitlines()) == 10
    for short in (rows[:-2], [r for r in rows if r["DATE_NAME"] != "2013"]):
        path.unlink(missing_ok=True)
        monkeypatch.setattr(fetch, "workplaces", lambda short=short, **_: short)
        with pytest.raises(ValueError):
            fetch.banks(path)
        assert not path.exists()


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("name", PLACES)
def test_the_city_page(visit, name, width):
    facts, core = FACTS[name], CORE[name]
    page = visit(f"#/{PLACES[name]}?show=banks", width=width)
    (first, before, _), (last, now, _) = facts["city"]["banks"][0], facts["city"]["banks"][-1]
    expect(page.locator(".headline")).to_have_text(f"{name} had about {now} banks in {last}, down from about {before} in {first}")
    expect(page.locator(".home .map svg path[fill='#2b7393']")).to_have_count(len(facts["banks"]))
    expect(page.locator(".reading:visible")).to_contain_text(f"About {now}")
    more = page.get_by_role("button", name=f"Show all {len(facts['banks'])}")
    more.click()
    listed = page.locator(".chart > .grid tbody tr")
    expect(listed).to_have_count(len(facts["banks"]))
    b = facts["banks"][0]
    expect(listed.first).to_contain_text(b["n"])
    expect(listed.first).to_contain_text(core["areas"][b["i"]]["n"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
