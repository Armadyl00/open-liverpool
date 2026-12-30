import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_counts(prefix):
    facts = data(prefix + "facts")
    for x in [facts["city"], *facts["areas"], *facts["wards"]]:
        d = x["census"]
        assert 0 <= d["loneKids"] <= min(d["children"], d["lone"]) <= d["households"]
        assert d["twoCars"] + d["noCar"] <= d["carsBase"]
        assert d["spare"] <= d["bedsBase"] and d["carers"] <= d["overFive"] and d["disabled"] <= d["people"]
    assert [d["noCar"] for d in facts["history"]] == ([36218, 33592] if prefix else [90695, 95281])
    assert sum(facts["city"]["languages"].values()) == (271410 if prefix else 470439)


@pytest.mark.parametrize("width", [320, 1280])
def test_boroughs_and_wards(visit, width):
    page = visit(width=width)
    page.get_by_role("link", name="Compare boroughs and wards").click()
    expect(page.locator(".census-view h1")).to_be_visible()
    expect(page.locator(".census-view")).to_contain_text("90,695 of 187,865")
    page.get_by_text("Main languages in both boroughs, 2021").click()
    expect(page.locator(".census-view")).to_contain_text("British Sign Language")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    ward = data("sefton/core")["wards"][0]
    page.locator("select").first.select_option(ward["c"])
    page.wait_for_url("**/*left=" + ward["c"] + "*")
    page.reload()
    expect(page.locator("select").first).to_have_value(ward["c"])
    expect(page.locator(".census-table").first).to_contain_text(ward["n"])
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


@pytest.mark.parametrize("kind", ["area", "ward"])
def test_local_census(visit, kind):
    code = data("core")[kind + "s"][0]["c"]
    page = visit(f"#/{kind}/{code}", width=360)
    for label, word in [
        ("Families, spare bedrooms and cars", "Lone-parent"),
        ("Disability and unpaid care", "Providing unpaid care"),
        ("All responses to the religion question", "Sikh"),
    ]:
        page.get_by_text(label, exact=True).click()
        expect(page.locator(".charted")).to_contain_text(word)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
