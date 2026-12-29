"""The figures for a street itself, kept apart from the area around it."""

import csv
import statistics

from playwright.sync_api import expect
from test_data import ROOT, data, search
from test_site import look_up

pytest_plugins = ["test_site"]

STREETS = data("onstreet")


def street(name):
    found = [x for (n, _), x in zip(search["streets"], STREETS) if n == name]
    assert len(found) == 1
    return found[0]


def raw(name):
    with (ROOT / "raw" / name).open(encoding="utf-8") as f:
        yield from csv.DictReader(f)


def test_every_street_has_a_row():
    assert len(STREETS) == len(search["streets"])
    assert all((price is None) == (sales < 10) for sales, price, *_ in STREETS)
    assert all(sum(n for _, n in top) <= crimes for _, _, crimes, top, _ in STREETS)
    assert all(bool(top) == (crimes >= 10) for _, _, crimes, top, _ in STREETS)


def test_bold_street_matches_a_plain_count_of_the_sources():
    _, _, crimes, _, food = street("Bold Street")
    assert crimes == sum(r["street"] == "Bold Street" and r["type"] != "Anti-social behaviour" for r in raw("crime.csv"))
    assert food == sum(p[7] == "Bold Street" for p in data("food")["places"])


def test_a_street_price_matches_the_source():
    i, (sales, price, *_) = max(enumerate(STREETS), key=lambda x: x[1][0])
    name = search["streets"][i][0].upper()
    paid = [
        int(r["price"])
        for r in raw("sales.csv")
        if r["street"] == name and r["category"] == "A" and r["type"] in "DSTF" and "2023-10-01" <= r["date"] < "2026-10-01"
    ]
    assert (sales, price) == (len(paid), round(statistics.median(paid)))


def test_page_separates_the_street_from_its_area(visit):
    page = visit()
    look_up(page, "Bold Street")
    box = page.locator(".onstreet")
    expect(box.locator("h2")).to_have_text("On Bold Street")
    expect(box).to_contain_text(f"{street('Bold Street')[2]:,}")
    expect(page.locator(".around")).to_contain_text("58 streets")
    box.get_by_role("link", name="See their hygiene ratings").click()
    expect(page.locator(".matches")).to_contain_text(f"of {street('Bold Street')[4]} businesses")


def test_postcode_pages_only_describe_the_area(visit):
    page = visit()
    look_up(page, "L1 4DN")
    expect(page.locator(".around")).to_contain_text("streets")
    expect(page.locator(".onstreet")).to_be_hidden()
