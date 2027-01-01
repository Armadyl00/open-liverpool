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
    expect(crowded.locator("td").last).to_have_text("1.9 percentage points higher in L4 4EJ")
    shared = page.locator(".diff tr", has_text="Other households without dependent children")
    expect(shared.locator("td").last).to_have_text("Same")
