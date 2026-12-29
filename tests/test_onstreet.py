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
    assert all((price is None) == (sales - others < 10) for sales, price, *_, others in STREETS)
    assert all(sum(n for _, n in top) <= crimes for _, _, crimes, top, *_ in STREETS)
    assert all(bool(top) == (crimes >= 10) for _, _, crimes, top, *_ in STREETS)


def test_bold_street_matches_a_plain_count_of_the_sources():
    _, _, crimes, _, food, _ = street("Bold Street")
    assert crimes == sum(r["street"] == "Bold Street" and r["type"] != "Anti-social behaviour" for r in raw("crime.csv"))
    assert food == sum(p[7] == "Bold Street" for p in data("food")["places"])


def test_a_street_price_matches_the_source():
    i, (sales, price, *_, others) = max(enumerate(STREETS), key=lambda x: x[1][0])
    name = search["streets"][i][0].upper()
    paid = [
        int(r["price"])
        for r in raw("sales.csv")
        if r["street"] == name and r["category"] == "A" and r["type"] in "DSTF" and "2023-10-01" <= r["date"] < "2026-10-01"
    ]
    assert (sales - others, price) == (len(paid), round(statistics.median(paid)))


def test_homes_sold_counts_every_sale(visit):
    """Leaving out landlords and companies made 243 streets say that nothing had sold."""
    sold = [
        r["category"]
        for r in raw("sales.csv")
        if r["street"] == "PENNY LANE" and r["type"] in "DSTF" and "2023-10-01" <= r["date"] < "2026-10-01"
    ]
    assert (street("Penny Lane")[0], street("Penny Lane")[5]) == (len(sold), sold.count("B"))
    page = visit()
    look_up(page, "Penny Lane")
    card = page.locator(".onstreet .cards > div").first
    expect(card.locator(".value")).to_have_text(str(len(sold)))
    expect(card).to_contain_text("1 bought by landlords or companies, or repossessed")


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
