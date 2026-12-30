"""Distances to supermarkets, measured again from the downloaded files."""

import csv
import io
import math
import statistics
import zipfile

import pytest
from playwright.sync_api import expect
from test_data import ROOT, core, data, facts, postcodes
from test_site import pick

pytest_plugins = ["test_site"]
SHOPS = facts["markets"]
CODES = list(postcodes)
POINTS = data("points")


def distances(code):
    """From a postcode to every shop on the site, using only the site's own data."""
    at = CODES.index(code) * 6
    e, n = (int(POINTS[at + k : at + k + 3], 36) for k in (0, 3))
    return [math.hypot(s["e"] - e, s["s"] - n) for s in SHOPS]


def said(metres):
    near = math.floor(metres / 50 + 0.5) * 50
    return "Under 50 m" if near < 50 else f"{near} m" if near < 1000 else f"{metres / 1000:.1f} km"


def test_every_postcode_has_the_right_place():
    source = ROOT / "raw/codepo.zip"
    if not source.exists():
        pytest.skip("run pipeline/fetch.py first")
    with zipfile.ZipFile(source) as z:
        rows = {r[0].replace(" ", ""): r for r in csv.reader(io.TextIOWrapper(z.open("Data/CSV/l.csv"), "utf-8"))}
    assert len(POINTS) == 6 * len(CODES)
    corner = [min(int(rows[c][k]) for c in CODES) for k in (2, 3)]
    for i, c in enumerate(CODES):
        for k in (0, 1):
            assert int(POINTS[6 * i + 3 * k : 6 * i + 3 * k + 3], 36) == int(rows[c][2 + k]) - corner[k], c


def test_figures_are_the_middle_postcode():
    away = [min(distances(c)) for c in CODES]
    assert facts["city"]["market"] == pytest.approx(statistics.median(away), abs=1)
    assert facts["city"]["marketFar"] == round(100 * sum(d > 1000 for d in away) / len(away))
    each, wards = [[] for _ in core["areas"]], [[] for _ in core["wards"]]
    for c, d in zip(CODES, away):
        area, *ward = postcodes[c]
        each[area].append(d)
        wards[ward[0] if ward else core["areas"][area]["w"]].append(d)
    for x, found in zip([*facts["areas"], *facts["wards"]], [*each, *wards], strict=True):
        assert x["market"] == pytest.approx(statistics.median(found), abs=1)
        assert x["discount"] >= x["market"]


def test_which_shops_count():
    path = ROOT / "raw/shops.csv"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    here = lambda r: r["postcode"].replace(" ", "") in postcodes
    left_out = ("Costco", "Makro", "Asda Living", "Marks and Spencer Outlet")
    big = [r for r in rows if here(r) and not r["size_band"].startswith("< 3,013") and r["fascia"] not in left_out]
    # A straight line must not cross the Mersey to Birkenhead or Ellesmere Port.
    with zipfile.ZipFile(ROOT / "raw/codepo.zip") as z:
        places = [
            r for r in csv.reader(io.TextIOWrapper(z.open("Data/CSV/l.csv"), "utf-8")) if r[0].replace(" ", "") in postcodes
        ]
    e, n = (min(int(r[k]) for r in places) for k in (2, 3))
    inside = unlisted = 0
    for s in SHOPS:
        found = [r for r in rows if math.hypot(float(r["bng_e"]) - e - s["e"], float(r["bng_n"]) - n - s["s"]) < 2]
        assert len(found) == 1 and not found[0]["postcode"].startswith("CH"), s
        # A new postcode can be missing from the Ordnance Survey list, so the city's outline decides.
        inside += s["in"]
        unlisted += s["in"] and not here(found[0])
    assert inside == len(big) + unlisted and unlisted <= 1
    assert not any(any(ch.isdigit() for ch in s["at"]) for s in SHOPS)
    names = [(s["n"], s["at"]) for s in SHOPS]
    assert len(set(names)) == len(names)


def test_the_city_map(visit):
    page = visit("#/?show=price")
    pick(page, "market")
    expect(page.locator(".headline")).to_have_text(
        f"{100 - facts['city']['marketFar']}% of Liverpool postcodes are within 1 km of a supermarket, in a straight line"
    )
    dots = page.locator(".home .map svg path[fill='#23303a']")
    expect(dots).to_have_count(sum(s["in"] for s in SHOPS))
    expect(page.locator(".maplegend")).to_contain_text("Dots are supermarkets")
    furthest = max(range(302), key=lambda i: facts["areas"][i]["market"])
    expect(page.locator(".lists section").first).to_contain_text(core["areas"][furthest]["n"])
    pick(page, "price")
    expect(dots).to_have_count(0)


@pytest.mark.parametrize("width", [390, 1280])
def test_a_postcode_gets_its_own_distances(visit, width):
    code = max(CODES[::50], key=lambda c: min(distances(c)))
    page = visit(width=width)
    page.get_by_role("combobox").fill(f"{code[:-3]} {code[-3:]}")
    page.keyboard.press("Enter")
    page.get_by_role("tab", name="Local").click()
    away = distances(code)
    first = min(range(len(SHOPS)), key=away.__getitem__)
    title = f"{said(away[first])} from {code[:-3]} {code[-3:]} to {SHOPS[first]['n']}, {SHOPS[first]['at']}"
    expect(page.locator(".detail h2")).to_have_text(title)
    listed = page.locator(".detail .grid tbody th").all_inner_texts()
    order = [f"{SHOPS[j]['n']}, {SHOPS[j]['at']}" for j in sorted(range(len(SHOPS)), key=away.__getitem__)]
    assert listed[:5] == order[:5] and any(name.startswith(("Aldi", "Lidl")) for name in listed)
    assert code not in page.url
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_an_area_and_a_ward(visit):
    i = 40
    a, x = core["areas"][i], facts["areas"][i]
    page = visit(f"#/area/{a['c']}?show=market")
    expect(page.locator(".detail h2")).to_have_text(f"{said(x['market'])} to the nearest supermarket")
    expect(page.locator(".detail .grid tbody tr")).to_have_count(5)
    w = core["wards"][a["w"]]
    page = visit(f"#/ward/{w['c']}?show=market")
    expect(page.locator(".sentence")).to_contain_text(said(facts["wards"][a["w"]]["market"]))
    expect(page.locator(".sentence")).to_contain_text("straight line")
    expect(page.locator(".legend")).not_to_contain_text("Dots")  # only the city map has them
