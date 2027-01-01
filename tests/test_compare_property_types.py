"""Property type changes only the surrounding-area median and its sample."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("width", [320, 375, 1280])
def test_compare_property_types_reverses_mixed_prices(visit, width):
    page = visit("#/compare/E01006681/E01006684?show=price", width=width)
    picker = page.get_by_role("combobox", name="Property type")
    expect(picker).to_have_value("all")
    expect(picker.locator("option")).to_have_text(["All", "Terraced", "Semi-detached", "Detached", "Flats"])
    charts = page.locator(".charts > div")
    expect(charts.first).to_contain_text("£320,000")
    expect(charts.last).to_contain_text("£182,000")
    expect(charts.first).to_contain_text("51 standard sales")
    expect(charts.last).to_contain_text("116 standard sales")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for kind, first, second, n1, n2, gap in [
        ("T", "£268,500", "£280,000", 8, 13, "£11,500"),
        ("S", "£360,000", "£400,000", 31, 29, "£40,000"),
        ("D", "£475,000", "£515,000", 6, 15, "£40,000"),
        ("F", "£120,750", "£157,000", 6, 59, "£36,250"),
    ]:
        picker.select_option(kind)
        expect(charts.first).to_contain_text(first)
        expect(charts.last).to_contain_text(second)
        expect(charts.first).to_contain_text(f"{n1} standard sales")
        expect(charts.last).to_contain_text(f"{n2} standard sales")
        row = page.locator(".diff tr", has_text="Typical home price")
        expect(row).to_contain_text("Surrounding areas")
        expect(row).to_contain_text(first)
        expect(row).to_contain_text(second)
        expect(row).to_contain_text(f"{n1} standard sales")
        expect(row).to_contain_text(f"{n2} standard sales")
        expect(row.locator("td").last).to_contain_text(f"{gap} higher in Riversdale Road area")
        assert f"type={kind}" in page.url
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    expect(picker).to_have_value("F")
    expect(charts.first).to_contain_text("£120,750")
    page.locator("#show").select_option("nocar")
    expect(picker).not_to_be_visible()
    assert "type=" not in page.url
    page.locator("#show").select_option("price")
    expect(picker).to_have_value("all")


def test_compare_property_types_no_sales_or_small_sample(visit):
    page = visit("#/compare/E01006512/E01006681?show=price&type=D", width=320)
    cards = page.locator(".charts > div")
    expect(cards.first).to_contain_text("No sales")
    expect(cards.first).to_contain_text("0 standard sales")
    expect(cards.last).to_contain_text("£475,000")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    row = page.locator(".diff tr", has_text="Typical home price")
    expect(row).to_contain_text("No comparison")
    expect(row).to_contain_text("No sales")
    expect(row).not_to_contain_text("£0")
    page.get_by_role("combobox", name="Property type").select_option("S")
    expect(cards.first).to_contain_text("£255,000")
    expect(cards.first).to_contain_text("2 standard sales")


def test_compare_property_type_sefton_street_keeps_all_type_summary(visit):
    page = visit("#/sefton/compare/E01007040/E01006939?a=Chapel+Lane&b=Alexandra+Road&show=price&type=T", width=375)
    cards = page.locator(".charts > div")
    expect(cards.first.locator(".bar")).to_contain_text("£224,995")
    expect(cards.last.locator(".bar")).to_contain_text("£215,000")
    expect(cards.first).to_contain_text("16 standard sales")
    expect(cards.last).to_contain_text("25 standard sales")
    expect(cards.first.locator(".street-price")).to_contain_text("£364,995")
    expect(cards.last.locator(".street-price")).to_contain_text("£267,000")
    expect(cards.first.locator(".street-price")).to_contain_text("all types")
    page.get_by_role("combobox", name="Property type").select_option("F")
    expect(cards.first.locator(".bar")).to_contain_text("£128,000")
    expect(cards.first.locator(".street-price")).to_contain_text("£364,995")


def test_compare_property_type_url_and_postcode_privacy(visit):
    page = visit("#/compare/E01006681/E01006684?show=price&type=invalid")
    selector = page.get_by_role("combobox", name="Property type")
    expect(selector).to_have_value("all")
    assert "type=" not in page.url
    page = visit("#/compare/E01006681/E01006684?show=crimeRate&type=D")
    expect(page.get_by_role("combobox", name="Property type")).not_to_be_visible()
    assert "type=" not in page.url
    page = visit("#/compare/E01006681/E01006684?show=price&type=T")
    page.get_by_role("combobox", name="Second street or postcode").fill("L4 4EJ")
    page.get_by_role("listbox", name="Results").get_by_role("option").first.click()
    expect(page.get_by_role("combobox", name="Property type")).to_have_value("T")
    assert "type=T" in page.url and "L4+4EJ" not in page.url and "L44EJ" not in page.url
    page.reload()
    expect(page.get_by_role("combobox", name="Property type")).to_have_value("T")


def test_compare_property_type_cross_borough_exact_gap(visit):
    page = visit("#/compare/E01006681/E01007040?show=price&type=S", width=375)
    cards = page.locator(".charts > div")
    expect(cards.first).to_contain_text("£360,000")
    expect(cards.first).to_contain_text("31 standard sales")
    expect(cards.last).to_contain_text("£224,995")
    expect(cards.last).to_contain_text("47 standard sales")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    row = page.locator(".diff tr", has_text="Typical home price")
    expect(row.locator("td").last).to_contain_text("£135,005 higher in Melbreck Road area")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
