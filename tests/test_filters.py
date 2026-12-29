"""Narrowing the topic map to the areas that fit every choice."""

import re

import pytest
from playwright.sync_api import expect
from test_data import core
from test_site import pick

pytest_plugins = ["test_site"]

CHEAP = [a for a in core["areas"] if a["sold"][0] is not None and a["sold"][0] < 140000]


def status(page):
    return page.locator(".finder [role=status]")


def choose(page, name, option):
    page.locator(".choices").get_by_role("group", name=name).get_by_role("button", name=option, exact=True).click()


def test_choices_narrow_the_map_and_list(visit, base):
    page = visit("#/?show=price", base)
    expect(page.locator(".matches")).to_have_count(0)
    page.get_by_text("Filter the map").click()
    choose(page, "Typical home price", "Under £140,000")
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    expect(page.locator(".matches h2")).to_have_text(f"{len(CHEAP)} areas")
    page.get_by_role("button", name=f"Show all {len(CHEAP)}").click()
    expect(page.locator(".matches tbody tr")).to_have_count(len(CHEAP))
    choose(page, "Homes without a car", "Over 50%")
    both = int(status(page).inner_text().split()[0])
    assert 0 < both < len(CHEAP)
    expect(page).to_have_url(re.compile(r"show=price&only=price-0,nocar-2$"))
    page.get_by_text("Filter the map").click()  # closed again, each choice is still listed
    page.get_by_role("button", name="Remove Typical home price: Under £140,000").click()
    page.get_by_role("button", name="Remove Homes without a car: Over 50%").click()
    expect(status(page)).to_have_text("")
    expect(page.locator(".matches")).to_have_count(0)
    expect(page).to_have_url(re.compile(r"show=price$"))


def test_works_from_the_keyboard(visit):
    page = visit("#/?show=price")
    summary = page.get_by_text("Filter the map")
    summary.focus()
    page.keyboard.press("Enter")
    price = page.locator("[data-filter=price]").first
    page.keyboard.press("Tab")
    expect(price).to_be_focused()
    page.keyboard.press("Enter")
    expect(price).to_be_focused()
    expect(price).to_have_attribute("aria-pressed", "true")
    choose(page, "Homes without a car", "30% to 50%")
    expect(status(page)).to_have_text("40 of 302 areas")
    summary.press("Enter")
    first = page.locator("[data-remove]").first
    first.press("Enter")
    expect(page.locator("[data-remove]")).to_have_count(1)
    expect(page.locator("[data-remove]")).to_be_focused()
    page.get_by_role("button", name="Clear", exact=True).press("Enter")
    expect(status(page)).to_have_text("")
    expect(page.get_by_role("button", name="Clear", exact=True)).to_be_hidden()
    expect(page.locator(".finder summary").first).to_be_focused()


def test_selecting_a_choice_again_removes_it(visit):
    page = visit("#/?show=price")
    page.get_by_text("Filter the map").click()
    choose(page, "Homes in fuel poverty", "Over 14%")
    expect(status(page)).to_contain_text("of 302 areas")
    choose(page, "Homes in fuel poverty", "Over 14%")
    expect(status(page)).to_have_text("")


def test_phone_keeps_the_count_in_view_and_goes_to_the_map(visit):
    page = visit("#/?show=price", width=390)
    page.get_by_text("Filter the map").click()
    choose(page, "Typical home price", "Under £140,000")
    expect(status(page)).to_be_in_viewport()
    page.get_by_role("button", name="See the map").click()
    expect(page.locator(".home .map")).to_be_in_viewport(ratio=0.9)
    expect(page.locator(".chips button")).to_be_visible()


def test_matches_replace_the_city_lists(visit):
    page = visit("#/?show=price")
    expect(page.locator(".facts .lists")).to_be_visible()
    page = visit("#/?show=price&only=price-0")
    expect(page.locator(".facts .lists")).to_have_count(0)
    pick(page, "take")
    expect(page.locator(".facts .ratings")).to_have_count(1)
    expect(page.locator(".facts .lists")).to_have_count(0)


def test_filters_survive_reload_topic_and_back(visit):
    page = visit("#/?show=price&only=price-0")
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    page.reload()
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    pick(page, "old")
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    page.locator(".matches a").first.click()
    expect(page.locator(".sheet")).to_be_visible()
    page.go_back()
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    expect(page).to_have_url(re.compile(r"show=old&only=price-0$"))


def test_only_on_maps_of_small_areas(visit):
    page = visit("#/?show=price&only=price-0")
    for topic in ("schools", "stops", "stations"):
        pick(page, topic)
        expect(page.locator(".finder")).to_be_hidden()
        expect(page.locator(".matches")).to_have_count(0)
        expect(page).to_have_url(re.compile(rf"show={topic}$"))
    pick(page, "price")
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")


@pytest.mark.parametrize("only", ["", "price-3", "tax-0", "crime-1", "take-2", "__proto__-1", "price", "%22-1,-,"])
def test_unknown_filters_are_ignored(visit, only):
    page = visit(f"#/?show=price&only={only}")
    expect(page.locator(".finder")).to_be_visible()
    expect(status(page)).to_have_text("")


def test_no_area_fits(visit):
    page = visit("#/?show=price&only=price-2,nocar-2,old-0,decile-0,fuel-2")
    expect(page.locator(".matches h2")).to_have_text("No areas fit all of these")
    expect(status(page)).to_have_text("0 of 302 areas")


@pytest.mark.parametrize("width", [320, 390, 760, 900, 1000, 1280])
def test_fits_the_screen(visit, width):
    page = visit("#/?show=price&only=price-0,nocar-2,decile-2", width=width)
    page.get_by_text("Filter the map").click()
    expect(page.locator(".bands button")).to_have_count(18)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_back_returns_to_the_same_place(visit, base):
    page = visit("#/?show=price&only=price-0", base, width=390)
    link = page.locator(".matches a").nth(8)
    link.scroll_into_view_if_needed()
    page.wait_for_function("history.state && history.state.y === Math.round(scrollY) && scrollY > 200")
    y = page.evaluate("scrollY")
    link.click()
    expect(page.locator(".sheet")).to_be_visible()
    assert page.evaluate("scrollY") == 0
    page.go_back()
    expect(page.locator(".matches")).to_be_visible()
    page.wait_for_function("y => Math.abs(scrollY - y) < 3", arg=y)
