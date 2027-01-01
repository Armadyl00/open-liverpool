"""Like-for-like annual transaction medians and exact type counts."""

import re

import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]


def values(row):
    return row.locator("td").all_text_contents()


def year_row(chart, year):
    return chart.locator("tbody tr").filter(has_text=re.compile(rf"^{re.escape(year)}"))


@pytest.mark.parametrize("width", [390, 1280])
def test_park_drive_history_switches_both_area_and_borough(visit, width):
    page = visit("#/sefton/area/E01006936?show=price", width=width)
    history = page.locator(".price-history")
    picker = history.get_by_label("Property type for annual prices")
    chart = history.locator(".trend")
    expect(picker).to_have_value("all")
    expect(chart.locator("figcaption span").first).to_have_text("Typical sold price by year")
    chart.locator("details summary").click()
    for year, price, count in [("2022", "£212,000", "39"), ("2023", "£347,250", "26"), ("2024", "£190,000", "33")]:
        assert values(year_row(chart, year))[:2] == [price, count]
    chart.locator("figcaption select").select_option(label="2023")
    facts = data("sefton/facts")
    for key, expected in [
        ("D", [("2022", "£670,000", "11"), ("2023", "£562,500", "10"), ("2024", "£683,750", "6")]),
        ("F", [("2022", "£175,000", "26"), ("2023", "£165,000", "11"), ("2024", "£185,000", "25")]),
        ("S", [("2022", "£785,000", "1"), ("2023", "£445,000", "2"), ("2024", "£317,500", "2")]),
    ]:
        picker.select_option(key)
        expect(chart.locator("figcaption select option:checked")).to_have_text("2023")
        expect(chart.locator("details")).to_have_attribute("open", "")
        for year, price, count in expected:
            i = next(i for i, (y, _, _) in enumerate(facts["years"]) if str(y) == year)
            city_price, city_count = facts["yearTypes"][key][i]
            assert values(year_row(chart, year)) == [price, count, f"£{city_price:,}", f"{city_count:,}"]
    counts = history.locator(".sale-composition")
    counts.locator("summary").click()
    region = counts.get_by_role("region", name="Annual sale counts by property type")
    region.focus()
    expect(region).to_be_focused()
    assert values(year_row(counts, "2022")) == ["11", "1", "1", "26"]
    assert values(year_row(counts, "2023")) == ["10", "2", "3", "11"]
    assert values(year_row(counts, "2024")) == ["6", "2", "0", "25"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_hillside_drive_preserves_no_sales_and_real_pooled_median(visit):
    page = visit("#/area/E01006793?show=price", width=390)
    history = page.locator(".price-history")
    picker = history.get_by_label("Property type for annual prices")
    chart = history.locator(".trend")
    chart.locator("details summary").click()
    assert values(year_row(chart, "2024"))[:2] == ["£131,000", "21"]
    assert values(year_row(chart, "2025"))[:2] == ["£297,500", "22"]
    picker.select_option("T")
    assert values(year_row(chart, "2024"))[:2] == ["No sales", "0"]
    assert values(year_row(chart, "2025"))[:2] == ["£170,000", "3"]
    chart.locator("figcaption select").select_option(label="2024")
    expect(chart.locator(".reading:visible")).to_contain_text("No sales")
    expect(chart.locator(".reading:visible")).to_contain_text("0 standard sales")
    i = next(i for i, (year, _, _) in enumerate(data("facts")["years"]) if year == 2024)
    expect(chart.locator(f".primary .point[data-at='{i}']")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("borough", ["", "sefton/"])
def test_borough_history_uses_exact_counts_and_partial_year(visit, borough):
    page = visit(f"#/{borough}?show=price", width=390)
    history = page.locator(".price-history")
    picker = history.get_by_label("Property type for annual prices")
    chart = history.locator(".trend")
    picker.select_option("S")
    chart.locator("details summary").click()
    f = data(f"{borough}facts")
    price, count = f["yearTypes"]["S"][-1]
    assert values(year_row(chart, "Jan–Sep 2026")) == [f"£{price:,}", f"{count:,}"]
    expect(chart.locator(".cap")).to_contain_text("not a house price index")
    expect(chart.locator(".cap")).to_contain_text("January to September")
    expect(chart.locator("table thead th")).to_have_count(3)


@pytest.mark.parametrize("missing", ["area", "borough"])
def test_missing_annual_types_keeps_existing_pooled_history(visit, missing):
    page = visit("#/area/E01006793?show=price")
    expect(page.get_by_label("Property type for annual prices")).to_be_visible()
    page.evaluate(
        "delete core.areas.find(a => a.c === 'E01006793').x.yearTypes" if missing == "area" else "delete facts.yearTypes"
    )
    page.get_by_role("tab", name="Local").click()
    page.get_by_role("tab", name="Homes").click()
    page.locator("tr[data-key=price] button").click()
    chart = page.locator(".detail .trend")
    expect(chart).to_be_visible()
    expect(page.get_by_label("Property type for annual prices")).to_have_count(0)
    expect(chart.locator("table thead th")).to_have_count(4)
    assert values(year_row(chart, "2024"))[:2] == ["£131,000", "21"]
