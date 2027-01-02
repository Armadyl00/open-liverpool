import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_counts(prefix):
    facts = data(prefix + "facts")
    health_keys = ["healthVeryGood", "healthGood", "healthFair", "healthBad", "healthVeryBad"]
    for x in [facts["city"], *facts["areas"], *facts["wards"]]:
        d = x["census"]
        assert 0 <= d["loneKids"] <= min(d["children"], d["lone"]) <= d["households"]
        assert d["twoCars"] + d["noCar"] <= d["carsBase"]
        assert d["spare"] <= d["bedsBase"] and d["carers"] <= d["overFive"] and d["disabled"] <= d["people"]
        assert sum(d[k] for k in health_keys) == d["healthBase"]
    assert facts["city"]["census"]["olderAlone"] == (19873 if prefix else 25627)
    expected = {
        "": [231830, 150332, 65142, 29077, 9707],
        "sefton/": [129449, 90164, 40057, 14953, 4610],
    }
    assert [facts["city"]["census"][k] for k in health_keys] == expected[prefix]
    standardised = facts["city"]["healthStandardised"]
    expected_standardised = {
        "": [44.6, 31.3, 14.9, 6.9, 2.3],
        "sefton/": [48.4, 31.9, 13.3, 4.9, 1.5],
    }
    assert [standardised[k] for k in health_keys] == expected_standardised[prefix]
    assert sum(standardised.values()) == pytest.approx(100)
    assert [d["noCar"] for d in facts["history"]] == ([36218, 33592] if prefix else [90695, 95281])
    assert sum(facts["city"]["languages"].values()) == (271410 if prefix else 470439)


@pytest.mark.parametrize("width", [390, 1280])
def test_boroughs_and_wards(visit, width):
    page = visit(width=width)
    page.get_by_role("link", name="Compare council areas and wards").click()
    expect(page.get_by_role("heading", name="Compare council areas and wards")).to_be_visible()
    expect(page.get_by_label("First council area or ward")).to_be_visible()
    expect(page.get_by_label("Second council area or ward")).to_be_visible()
    expect(page.get_by_role("heading", name="How council areas changed, 2001–2021")).to_be_visible()
    expect(page.locator(".census-view")).to_contain_text("90,695 of 187,865")
    expect(page.locator(".census-view")).to_contain_text("231,830 of 486,088")
    page.get_by_text("Age-standardised general health by council area", exact=True).click()
    expect(page.locator(".census-view")).to_contain_text("44.6%")
    expect(page.locator(".census-view")).to_contain_text("48.4%")
    page.get_by_text("Main languages by council area, 2021").click()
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
@pytest.mark.parametrize("prefix, borough", [("", "Liverpool"), ("sefton/", "Sefton")])
def test_local_census(visit, kind, prefix, borough):
    code = data(prefix + "core")[kind + "s"][0]["c"]
    page = visit(f"#/{prefix}{kind}/{code}", width=390)
    page.get_by_role("tab", name="People").click()
    for label, word in [
        ("Families, spare bedrooms and cars", "Lone-parent"),
        ("General health", "Very good"),
        ("Disability and unpaid care", "Providing unpaid care"),
        ("Religion", "Sikh"),
    ]:
        page.locator("summary").get_by_text(label, exact=True).click()
        expect(page.locator(".charted")).to_contain_text(word)
    health = page.locator("details").filter(has=page.get_by_text("General health", exact=True))
    expect(health.get_by_role("table")).to_have_count(1)
    expect(health.get_by_role("columnheader", name=borough)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
