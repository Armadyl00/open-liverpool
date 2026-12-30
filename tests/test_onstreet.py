"""The figures for a street itself, kept apart from the area around it."""

import csv
import statistics

import pytest
from playwright.sync_api import expect
from test_data import ROOT, SALES, data, search
from test_site import look_up

pytest_plugins = ["test_site"]

STREETS = data("onstreet")


def street(name):
    found = [x for (n, _), x in zip(search["streets"], STREETS) if n == name]
    assert len(found) == 1
    return found[0]


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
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
        if r["street"] == name and r["category"] == "A" and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1]
    ]
    assert (sales - others, price) == (len(paid), round(statistics.median(paid)))


def test_homes_sold_counts_every_sale(visit):
    """Leaving out landlords and companies made 243 streets say that nothing had sold."""
    sold = [
        r["category"]
        for r in raw("sales.csv")
        if r["street"] == "PENNY LANE" and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1]
    ]
    assert (street("Penny Lane")[0], street("Penny Lane")[5]) == (len(sold), sold.count("B"))
    page = visit()
    look_up(page, "Penny Lane")
    card = page.locator(".onstreet .cards > div").first
    expect(card.locator(".value")).to_have_text(str(len(sold)))
    expect(card).to_contain_text("1 bought by landlords or companies, or repossessed")


def test_streets_spelt_differently_in_the_records_still_match():
    """The map says Saint Mary's Road, and the records say ST MARYS ROAD."""
    sold = sum(
        r["street"] == "ST MARYS ROAD" and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1] for r in raw("sales.csv")
    )
    sales, _, _, _, food, _ = street("Saint Mary's Road")
    assert sales == sold > 0 and food > 30
    assert street("Van Dyke Street")[0] > 0  # VANDYKE STREET
    both = [x for (n, _), x in zip(search["streets"], STREETS) if n in ("St Oswalds Street", "Saint Oswalds Street")]
    assert len(both) == 3 and both[0] == both[1] == both[2]


def test_no_listed_crimes_is_not_shown_as_none(visit):
    """Police have no map point named after Seel Street, though it is full of bars."""
    assert street("Seel Street")[2] == 0
    page = visit()
    look_up(page, "Seel Street")
    card = page.locator(".onstreet .cards > div").nth(1)
    expect(card.locator(".value")).to_have_text("No figure")
    expect(card).to_contain_text("Police list none under this street’s name")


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
