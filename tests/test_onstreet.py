"""The figures for a street itself, kept apart from the area around it."""

import csv
import statistics
from urllib.parse import quote

import pytest
from facts import street_sale_flags
from playwright.sync_api import expect
from test_data import ROOT, SALES, core, data, facts, postcodes, search
from test_site import look_up

pytest_plugins = ["test_site"]

STREETS = data("onstreet")


def sale(kind="F", number="5", postcode="L1 4BT"):
    return {"type": kind, "number": number, "postcode": postcode}


@pytest.mark.parametrize(
    "used, expected",
    [
        ([], (False, 0)),
        ([sale()], (True, 0)),
        ([sale()] * 4, (True, 0)),
        ([sale(number=n) for n in ["5", "X1"] * 2 + ["5"]], (True, 2)),
        ([sale()] * 5, (True, 1)),
        ([sale(number=str(n)) for n in range(5)], (True, 0)),
        ([sale()] * 4 + [sale(kind="T")], (False, 0)),
        ([sale(number="")] * 5, (True, 1)),
    ],
)
def test_flat_and_address_flags(used, expected):
    assert street_sale_flags(used) == expected


def street(name):
    found = [x for (n, _), x in zip(search["streets"], STREETS) if n == name]
    assert len(found) == 1
    return found[0]


def raw(name):
    path = ROOT / "raw" / name
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    with path.open(encoding="utf-8") as f:
        yield from (r for r in csv.DictReader(f) if r.get("council", "Liverpool") == "Liverpool")


def test_every_street_has_a_row():
    assert len(STREETS) == len(search["streets"])
    for sales, price, _, standard, flats, addresses in STREETS:
        assert 0 <= standard <= sales
        assert (price is None) == (sales == 0)  # any recorded sale gives a price
        assert price is None or price > 0
        assert isinstance(flats, bool)
        assert 0 <= addresses <= 2
        assert not addresses or (flats and (standard or sales) >= 5)


def test_bold_street_matches_the_food_directory():
    assert street("Bold Street")[2] == sum(p[7] == "Bold Street" for p in data("food")["places"])


def test_a_street_price_matches_the_source():
    name = "AIGBURTH ROAD"  # also the example in the README
    sales, price, _, base, *_ = street("Aigburth Road")
    matched = [r for r in raw("sales.csv") if r["street"] == name and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1]]
    standard = [int(r["price"]) for r in matched if r["category"] == "A"]
    assert (sales, price, base) == (len(matched), round(statistics.median(standard)), len(standard))


def test_matching_residential_transactions_include_both_categories():
    for name in ("Penny Lane", "Lark Lane"):
        sold = [
            (r["category"], int(r["price"]))
            for r in raw("sales.csv")
            if r["street"] == name.upper() and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1]
        ]
        standard = [p for category, p in sold if category == "A"]
        assert standard
        assert street(name)[:2] == [len(sold), round(statistics.median(standard))]
        assert street(name)[3] == len(standard)


def test_seel_street_flags_only_the_standard_flat_sales():
    row = street("Seel Street")
    matched = [
        r for r in raw("sales.csv") if r["street"] == "SEEL STREET" and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1]
    ]
    standard = [r for r in matched if r["category"] == "A"]
    assert row[0] == len(matched) == 26
    assert row[1] == round(statistics.median(int(r["price"]) for r in standard)) == 58000
    assert row[3] == len(standard) == 9
    assert {r["number"] or r["postcode"] for r in standard} == {"5", "X1 LIVERPOOL ONE"}
    assert sum(r["number"] == "5" for r in standard) == 5
    assert sum(r["number"] == "X1 LIVERPOOL ONE" for r in standard) == 4
    assert row[4:] == [True, 2]
    published = (ROOT / "site/data/onstreet.js").read_text(encoding="utf-8")
    assert "X1 LIVERPOOL ONE" not in published and "L1 4BT" not in published


# Each kind of street, by (sales, standard sales), with the words its page should use.
@pytest.mark.parametrize(
    "kind, words",
    [
        (lambda sales, standard: sales == standard == 1, "1 residential sale matched."),
        (lambda sales, standard: sales > 1 and standard == 1, "The price uses the only standard sale."),
        (lambda sales, standard: 2 <= standard < 10, "standard sales."),
        (lambda sales, standard: sales == 1 and standard == 0, "It was a repossession, or a buy-to-let or company purchase."),
        (lambda sales, standard: sales > 1 and standard == 0, "Each was a repossession, or a buy-to-let or company purchase."),
        (lambda sales, standard: sales == 0, "No sales independently matched"),
    ],
)
def test_every_recorded_sale_gives_a_street_price(visit, kind, words):
    names = [n for n, _ in search["streets"]]
    (name, places), (sales, price, _, standard, flats, _) = next(
        (s, x) for s, x in zip(search["streets"], STREETS) if kind(x[0], x[3]) and names.count(s[0]) == 1
    )
    page = visit(f"#/area/{core['areas'][places[0]]['c']}?street={quote(name)}", width=390)
    box = page.locator(".onstreet")
    expect(box).to_contain_text(words)
    expect(box).not_to_contain_text("Too few")
    if (standard or sales) == 1:
        expect(box).to_contain_text(f"{'Flat sold' if flats else 'Sold'} for £{price:,}")
    elif sales:
        label = "median flat price" if flats else "street median"
        expect(box).to_contain_text(f"£{int(price / 1000 + 0.5) * 1000:,} {label}")


def test_streets_spelt_differently_in_the_records_still_match():
    """The map says Saint Mary's Road, and the records say ST MARYS ROAD."""
    sold = sum(
        r["street"] == "ST MARYS ROAD" and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1] for r in raw("sales.csv")
    )
    sales, _, food, *_ = street("Saint Mary's Road")
    assert sales == sold > 0 and food > 30
    assert street("Van Dyke Street")[0] > 0  # VANDYKE STREET
    both = [x for (n, _), x in zip(search["streets"], STREETS) if n in ("St Oswalds Street", "Saint Oswalds Street")]
    assert len(both) == 3
    assert street("St Oswalds Street")[0] > 0
    assert sum(row[0] > 0 for row in both) == 1
    assert [row[2] for row in both].count(None) == 2  # no food link for a shared name


@pytest.mark.parametrize("name", ["Penny Lane", "Seel Street", "Lark Lane", "Aigburth Road"])
def test_crime_is_only_given_for_the_area(visit, name):
    page = visit(width=390)
    look_up(page, name)
    box = page.locator(".onstreet")
    expect(box).to_contain_text(f"{street(name)[0]} residential sales matched")
    standard = street(name)[3]
    expect(box).to_contain_text("the only standard sale" if standard == 1 else f"{standard} standard sales")
    expect(box).not_to_contain_text("crimes")
    expect(box).not_to_contain_text("landlords")
    expect(page.locator(".around")).to_contain_text("outline on the map")
    page.get_by_role("tab", name="Crime").click()
    expect(page.locator(".charted")).to_contain_text("Crimes recorded in this area")
    expect(page.locator(".charted")).to_contain_text("Merseyside Police")
    i = next(i for i, a in enumerate(core["areas"]) if a["c"] in page.url)
    expect(page.locator(".figure b")).to_have_text(f"{facts['areas'][i]['crimes']:,}")


def test_postcode_uses_the_right_ward_in_the_details_too(visit):
    code, (area, ward) = next((k, v) for k, v in postcodes.items() if len(v) == 2 and facts["wards"][v[1]]["stopCount"] >= 50)
    assert core["areas"][area]["w"] != ward
    expected = core["wards"][ward]["n"]
    page = visit()
    look_up(page, code)
    expect(page.locator(".title .mute")).to_contain_text(f"{expected} ward")
    page.get_by_role("tab", name="Crime").click()
    page.locator("tr[data-key=stops] button").click()
    expect(page.locator(".detail h2")).to_have_text(f"{facts['wards'][ward]['stopCount']:,} stop and searches in {expected}")
    assert code not in page.url.upper().replace("%20", "")
    expect(page.locator(".parts")).to_be_hidden()


@pytest.mark.parametrize("link", ["#/area/E01006512?street=Penny+Lane", "#/compare/E01006512/E01006611?a=Smithdown+Road"])
def test_a_link_cannot_label_an_unrelated_area_as_a_different_street(visit, link):
    page = visit(link)
    expect(page.locator("h1")).to_have_text("We can’t find that page")
    expect(page.locator(".btn.shot")).to_have_count(0)


def test_page_separates_the_street_from_its_area(visit):
    page = visit()
    look_up(page, "Bold Street, Liverpool")
    box = page.locator(".onstreet")
    expect(box.locator("h2")).to_have_text("On Bold Street")
    expect(box).to_contain_text(f"{street('Bold Street')[2]:,} food businesses")
    expect(page.locator(".around")).to_contain_text("58 streets")
    box.get_by_role("link", name="See their hygiene ratings").click()
    expect(page.locator(".matches")).to_contain_text(f"of {street('Bold Street')[2]} businesses")


def test_postcode_pages_only_describe_the_area(visit):
    page = visit()
    look_up(page, "L1 4DN")
    expect(page.locator(".around")).to_contain_text("streets")
    expect(page.locator(".onstreet")).to_be_hidden()


def test_overlapping_street_groups_do_not_inherit_sales():
    rows = [row for (name, _), row in zip(search["streets"], STREETS) if name == "Higher Lane"]
    assert sorted(row[0] for row in rows) == [0, 0, 4]
