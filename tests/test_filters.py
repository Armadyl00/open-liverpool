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
    page.locator(".finder").get_by_label(name).select_option(label=option)


def test_choices_narrow_the_map_and_list(visit, base):
    page = visit("#/?show=price", base)
    expect(page.locator(".matches")).to_have_count(0)
    page.get_by_text("Find areas").click()
    choose(page, "Typical home price", "Under £140,000")
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    expect(page.locator(".matches h2")).to_have_text(f"{len(CHEAP)} areas")
    page.get_by_role("button", name=f"Show all {len(CHEAP)}").click()
    expect(page.locator(".matches tbody tr")).to_have_count(len(CHEAP))
    choose(page, "Homes without a car", "Over 50%")
    both = int(status(page).inner_text().split()[0])
    assert 0 < both < len(CHEAP)
    expect(page).to_have_url(re.compile(r"show=price&only=price-0,nocar-2$"))
    page.get_by_role("button", name="Remove Typical home price: Under £140,000").click()
    page.get_by_role("button", name="Remove Homes without a car: Over 50%").click()
    expect(status(page)).to_have_text("")
    expect(page.locator(".matches")).to_have_count(0)
    expect(page).to_have_url(re.compile(r"show=price$"))


def test_map_key_filters_by_keyboard(visit):
    page = visit("#/?show=price")
    key = page.locator(".maplegend").get_by_role("button", name="Under £140,000")
    key.focus()
    key.press("Enter")
    expect(key).to_have_attribute("aria-pressed", "true")
    expect(key).to_be_focused()
    expect(status(page)).to_have_text(f"{len(CHEAP)} of 302 areas")
    key.press("Space")
    expect(key).to_have_attribute("aria-pressed", "false")
    expect(status(page)).to_have_text("")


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


@pytest.mark.parametrize("only", ["", "price-3", "tax-0", "__proto__-1", "price", "%22-1,-,"])
def test_unknown_filters_are_ignored(visit, only):
    page = visit(f"#/?show=price&only={only}")
    expect(page.locator(".finder")).to_be_visible()
    expect(status(page)).to_have_text("")


def test_no_area_fits(visit):
    page = visit("#/?show=price&only=price-2,nocar-2,old-0,btl-2,decile-0,take-2,fuel-2")
    expect(page.locator(".matches h2")).to_have_text("No areas fit all of these")
    expect(status(page)).to_have_text("0 of 302 areas")


@pytest.mark.parametrize("width", [320, 390, 900])
def test_fits_the_screen(visit, width):
    page = visit("#/?show=price&only=price-0,nocar-2,decile-2", width=width)
    page.get_by_text("Find areas").click()
    page.get_by_text("More", exact=True).click()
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
