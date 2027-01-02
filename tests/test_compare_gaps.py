"""Comparison words should agree with the figures visitors actually see."""

import re

import pytest
from playwright.sync_api import expect
from test_supermarkets import compare_postcodes

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("width", [390, 1280])
def test_comparison_gap_matches_displayed_postcode_distances(visit, width):
    page = visit(width=width)
    compare_postcodes(page, "L4 4EJ", "PR8 3HR")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    pharmacy = page.locator(".diff tr", has_text="Nearest pharmacy")
    expect(pharmacy).to_contain_text("200 m")
    expect(pharmacy).to_contain_text("150 m")
    expect(pharmacy.locator("td").last).to_have_text("50 m further in L4 4EJ")
    secondary = page.locator(".diff tr", has_text="Nearest state secondary school")
    expect(secondary).to_contain_text("850 m")
    expect(secondary).to_contain_text("1.4 km")
    expect(secondary.locator("td").last).to_have_text("550 m further in PR8 3HR")


@pytest.mark.parametrize("width", [390, 1280])
def test_percentage_gap_matches_displayed_values(visit, width):
    page = visit(width=width)
    compare_postcodes(page, "L4 4EJ", "PR8 3HR")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    crowded = page.locator(".diff tr", has_text="Overcrowded homes")
    expect(crowded).to_contain_text("4.3%")
    expect(crowded).to_contain_text("2.4%")
    expect(crowded.locator("td").last).to_have_text("1.9 percentage points higher in Gwladys Street area")
    shared = page.locator(".diff tr", has_text="Other households without dependent children")
    expect(shared.locator("td").last).to_have_text("Same")


@pytest.mark.parametrize("first, second", [("L1 1JD", "Penny Lane"), ("Penny Lane", "L1 1JD")])
def test_mixed_comparison_names_the_area_not_the_postcode_for_aggregate_rows(visit, first, second):
    page = visit("#/compare/?show=market")
    for slot, query in zip(("First", "Second"), (first, second), strict=True):
        page.get_by_role("combobox", name=f"{slot} street or postcode").fill(query)
        page.get_by_role("option", name=re.compile(f"^{query}")).first.click()
    expect(page.locator(".charts")).to_contain_text("Nearest supermarket, from L1 1JD")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    for label, difference in (
        ("Crimes recorded", "5,023 more"),
        ("Crimes per 1,000 residents", "1,980 more per 1,000 residents"),
        ("Road injuries", "141 more"),
        ("Takeaways", "26 more"),
    ):
        row = page.get_by_role("row").filter(has=page.get_by_role("rowheader", name=label, exact=True))
        expect(row.locator("td").last).to_have_text(f"{difference} in Lord Nelson Street area")

    row = page.locator(".diff tr", has_text="Nearest supermarket")
    expect(row).to_contain_text("From L1 1JD, typical for the other area")
    expect(row.locator("td").last).to_have_text("250 m further in Penny Lane area")
    life = page.get_by_role("row").filter(has=page.get_by_role("rowheader", name="Male life expectancy", exact=True))
    expect(life.locator("td").last).to_have_text("6.3 years higher in Wavertree Penny Lane")

    page.locator("#show").select_option("price")
    postcode = page.locator(".charts > div").filter(has=page.get_by_role("heading", name="L1 1JD", exact=True))
    street = page.locator(".charts > div").filter(has=page.get_by_role("heading", name="Penny Lane area", exact=True))
    expect(postcode).to_contain_text("Surrounding area median")
    expect(postcode.locator(".street-price")).to_have_count(0)
    expect(street.locator(".street-price")).to_contain_text("Whole street")
    expect(street.locator(".street-price")).to_contain_text(re.compile(r"£\d"))


@pytest.mark.parametrize("codes", ["E01006630/E01006967", "E01006967/E01006630"])
def test_same_named_areas_across_boroughs_keep_a_borough_label(visit, codes):
    page = visit(f"#/compare/{codes}")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    row = page.get_by_role("row").filter(has=page.get_by_role("rowheader", name="Crimes recorded", exact=True))
    expect(row.locator("td").last).to_have_text("151 more in Park Street area, Sefton")
