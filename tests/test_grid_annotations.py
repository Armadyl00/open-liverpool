"""Numeric annotations remain distinct from the main value in ward comparison tables."""

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


def assert_annotation(cell, value, note):
    caption = cell.locator("small")
    expect(caption).to_be_visible()
    expect(caption).to_have_text(note)
    expect(caption).to_have_css("display", "block")
    # Copying / accessible text must not join two numbers without a separator.
    assert " ".join(cell.text_content().split()) == f"{value} {note}"
    lines = cell.inner_text().splitlines()
    assert lines[0].strip() == value
    assert " ".join(" ".join(lines[1:]).split()) == note
    assert cell.evaluate(
        """td => {
            const { left, right } = td.getBoundingClientRect();
            const note = td.querySelector("small").getBoundingClientRect();
            return note.left >= left - 1 && note.right <= right + 1;
        }"""
    )


@pytest.mark.parametrize(
    "prefix,ward,rate,population,city_rate,city_population",
    [
        ("sefton/", "E05016333", 88, 12608, 74, 287583),
        ("", "E05015279", 115, 13653, 122, 507915),
    ],
)
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_ward_crime_rate_and_denominator_are_separate(
    visit, prefix, ward, rate, population, city_rate, city_population, width
):
    page = visit(f"#/{prefix}ward/{ward}?show=crimes", width=width)
    row = page.locator(".figures .grid tr", has_text="Crimes per 1,000 residents in mid-2025")
    expect(row).to_be_visible()
    assert_annotation(row.locator("td").first, str(rate), f"{population:,} residents")
    assert_annotation(row.locator("td").last, str(city_rate), f"{city_population:,} residents")


@pytest.mark.parametrize("width", [320, 390, 1280])
def test_ward_fuel_estimate_and_range_are_separate(visit, width):
    page = visit("#/ward/E05015279?show=fuel", width=width)
    row = page.locator(".figures").get_by_role("row", name="Homes in fuel poverty")
    expect(row).to_be_visible()
    cell = row.locator("td").first
    note = cell.locator("small").text_content()
    assert note.startswith("Small-area range: ")
    assert_annotation(cell, "About 17%", note)
