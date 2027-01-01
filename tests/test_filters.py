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
    expected = sum(30 <= a["v"][2] <= 50 for a in CHEAP)
    expect(status(page)).to_have_text(f"{expected} of 302 areas")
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


def limit_data(prefix):
    from test_data import data

    prefix = prefix + "/" if prefix else ""
    return list(zip(data(prefix + "core")["areas"], data(prefix + "facts")["areas"], strict=True))


def criteria(prefix):
    return [
        (a, x)
        for a, x in limit_data(prefix)
        if a["sold"][0] <= 200000 and x["market"] <= 800 and x["rail"] <= 1000 and x["giga"] >= 90.1
    ]


def apply_limits(page, values):
    for key, value in values.items():
        page.locator(f'.limits-finder input[name="{key}"]').fill(str(value))
    page.get_by_role("button", name="Apply limits").click()


def check_results(page, prefix):
    matching = criteria(prefix)
    expect(status(page)).to_have_text(f"{len(matching)} of {len(limit_data(prefix))} areas")
    page.get_by_role("button", name=f"Show all {len(matching)}").click()
    expect(page.locator(".matches tbody tr")).to_have_count(len(matching))
    expect(page.locator(".matches thead th")).to_have_text(
        ["Area", "Median sold price", "Typical supermarket distance", "Typical train station distance", "Gigabit coverage"]
    )
    actual = {
        row.locator("th a").inner_text(): row.locator("td").all_inner_texts() for row in page.locator(".matches tbody tr").all()
    }
    # The result list contains real area names, exact source figures and standard sale counts.
    for a, x in matching:
        cells = actual[a["n"] + " area"]
        assert cells[0].splitlines() == [f"£{a['sold'][0]:,}", f"{a['sold'][1]:,} standard sales"]
        assert cells[1:] == [f"{x['market']:,} m", f"{x['rail']:,} m", f"{x['giga']:g}%"]


@pytest.mark.parametrize("width", [320, 1280])
def test_custom_limits_real_results_both_boroughs(visit, width):
    page = visit("#/?show=price", width=width)
    page.get_by_text("Filter the map").click()
    assert page.locator(".limit-fields input").count() == 4
    assert page.locator(".limit-fields input").evaluate_all("(items) => items.every((input) => input.value === '')")
    apply_limits(page, {"maxprice": 200000, "maxmarket": 800, "maxrail": 1000, "mingiga": 90.1})
    expect(page).to_have_url(re.compile(r"show=price&only=maxprice-200000,maxmarket-800,maxrail-1000,mingiga-90\.1$"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if width == 320:
        page.get_by_role("button", name="See the map").click()
        expect(page.locator(".chips button")).to_have_count(4)
    check_results(page, "")
    page.locator(".boroughs").get_by_role("link", name="Sefton").click()
    expect(page).to_have_url(re.compile(r"show=price&only=maxprice-200000,maxmarket-800,maxrail-1000,mingiga-90\.1$"))
    check_results(page, "sefton")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_custom_limits_restore_remove_clear_and_intersect_bands(visit, base):
    page = visit("#/?show=price&only=maxprice-200000,maxmarket-800,maxrail-1000,mingiga-90.1", base)
    expect(status(page)).to_have_text(f"{len(criteria(''))} of 302 areas")
    page.reload()
    expect(status(page)).to_have_text(f"{len(criteria(''))} of 302 areas")
    page.get_by_text("Filter the map").click()
    expect(page.locator("input[name=maxprice]")).to_have_value("200000")
    expect(page.locator("input[name=mingiga]")).to_have_value("90.1")
    choose(page, "Typical home price", "Under £140,000")
    expect(status(page)).to_have_text(f"{sum(a['sold'][0] < 140000 for a, _ in criteria(''))} of 302 areas")
    expect(page.locator(".matches thead th").get_by_text("Median sold price")).to_have_count(1)
    page.get_by_text("Filter the map").click()
    page.get_by_role("button", name="Remove Gigabit coverage: at least 90.1%").click()
    expect(page.locator("[data-remove=mingiga]")).to_have_count(0)
    pick(page, "old")
    expect(page).to_have_url(re.compile(r"show=old&only=maxprice-200000,maxmarket-800,maxrail-1000,price-0$"))
    page.locator(".matches a").first.click()
    page.go_back()
    expect(page.locator(".matches")).to_be_visible()
    page.get_by_role("button", name="Clear", exact=True).click()
    expect(status(page)).to_have_text("")
    expect(page).to_have_url(re.compile(r"show=old$"))
    page.get_by_text("Filter the map").click()
    assert page.locator(".limit-fields input").evaluate_all("(items) => items.every((input) => input.value === '')")


def test_custom_limits_inclusive_and_missing_values(visit):
    page = visit("#/?show=price")
    assert page.evaluate(
        """() => {
          const only = readFilters('maxprice-200000,maxmarket-800,maxrail-1000,mingiga-90.1');
          const a = {sold:[200000,4], x:{market:800,rail:1000,giga:90.1}};
          const replace = (k,v) => ({...a, x:{...a.x,[k]:v}});
          return fits(only,a) &&
                 !fits(only,{...a,sold:[200001,4]}) &&
                 !fits(only,{...a,sold:[null,0]}) &&
                 !fits(only,replace('market',801)) &&
                 !fits(only,replace('rail',1001)) &&
                 !fits(only,replace('giga',90)) &&
                 !fits(only,replace('giga',undefined)) &&
                 !fits(only,replace('market',null)) &&
                 fits(readFilters('maxmarket-0'),replace('market',0)) &&
                 !fits(readFilters('mingiga-0'),replace('giga',null));
        }"""
    )
    assert (
        page.evaluate("readFilters('maxprice-1e5,maxrail-4.5,maxmarket-9007199254740992,mingiga-100.1,mingiga--1,price-4').size")
        == 0
    )
    page.get_by_text("Filter the map").click()
    apply_limits(page, {"maxprice": 0})
    expect(status(page)).to_have_text("0 of 302 areas")
    expect(page.locator(".matches h2")).to_have_text("No areas fit all of these")
    page.locator("input[name=maxprice]").fill("")
    page.get_by_role("button", name="Apply limits").click()
    expect(status(page)).to_have_text("")


def test_school_and_crime_limits(visit):
    page = visit("#/?show=price&find=1")
    apply_limits(page, {"maxprimary": 750, "maxsecondary": 1500, "maxcrime": 100})
    count = int(status(page).inner_text().split()[0])
    assert 0 < count < len(core["areas"])
    page.reload()
    expect(status(page)).to_have_text(f"{count} of 302 areas")
