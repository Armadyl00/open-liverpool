"""Compact Ofsted lists keep the original school facts accessible without flooding the page."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]

AUDIT = json.loads(Path(__file__).with_name("ofsted-provider-url-audit.json").read_text())


def school_entry(page, urn):
    return page.locator(".ofsted li").filter(has=page.locator(f'a[href$="/{urn}"]'))


@pytest.mark.parametrize("width", [320, 390, 1280])
@pytest.mark.parametrize(
    "route,urn,name,headline,result,attainment,absence,persistent",
    [
        (
            "sefton/ward/E05016325",
            "150557",
            "Ainsdale St John's Church of England Primary School",
            "Graded areas: 3 strong standard · 3 expected standard · 1 needs attention",
            "Needs attention: achievement",
            "Year 6 meeting the expected standard in reading, writing and maths, 2025/26: 71%",
            "Sessions missed, autumn and spring 2025/26: 3.5%",
            "DfE persistent absence: 4.7% (8 of 169 enrolments)",
        ),
        (
            "ward/E05015337",
            "104521",
            "Blackmoor Park Junior School",
            "Graded areas: 1 expected standard · 5 needs attention",
            "Expected standard: personal development and wellbeing",
            "Year 6 meeting the expected standard in reading, writing and maths, 2025/26: 36%",
            "Sessions missed, autumn and spring 2025/26: 7%",
            "DfE persistent absence: 24.4% (86 of 353 enrolments)",
        ),
    ],
)
def test_compact_ofsted_rows_expand_all_existing_details(
    visit, width, route, urn, name, headline, result, attainment, absence, persistent
):
    page = visit(f"#/{route}?show=schools", width=width)
    expect(page.get_by_role("tab", name="Local")).to_have_attribute("aria-selected", "true")
    entry = school_entry(page, urn)
    borough = "Sefton" if route.startswith("sefton/") else "Liverpool"
    expect(entry.get_by_role("link", name=name, exact=True)).to_have_attribute("href", AUDIT["boroughs"][borough][urn])
    expect(entry.locator(".ofsted-result")).to_have_text(headline)
    expect(entry.get_by_text("Primary, inspected", exact=False)).to_be_visible()
    disclosure = entry.locator("details.school-details")
    summary = entry.get_by_text("More details", exact=True)
    expect(disclosure).not_to_have_attribute("open", "")
    for detail in (result, attainment, absence, persistent):
        expect(disclosure.get_by_text(detail, exact=True)).to_be_hidden()
    collapsed_height = entry.evaluate("(el) => el.getBoundingClientRect().height")
    summary.press("Enter")
    expect(summary).to_be_focused()
    expect(disclosure).to_have_attribute("open", "")
    for detail in (result, attainment, absence, persistent):
        expect(disclosure.get_by_text(detail, exact=True)).to_be_visible()
    expanded_height = entry.evaluate("(el) => el.getBoundingClientRect().height")
    assert collapsed_height < expanded_height
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    summary.press("Space")
    expect(disclosure).not_to_have_attribute("open", "")
    expect(disclosure.get_by_text(attainment, exact=True)).to_be_hidden()


@pytest.mark.parametrize(
    "route,urn,headline,warning",
    [
        ("ward/E05015304", "104516", "Remains good", None),
        ("ward/E05015286", "152033", "Good overall", "From before the school became an academy or changed trust"),
        (
            "ward/E05015292",
            "152871",
            "Graded areas: 5 needs attention · 2 urgent improvement",
            "Requires significant improvement",
        ),
        ("ward/E05015295", "150244", "No result listed", None),
        ("sefton/ward/E05016338", "104853", "Graded areas: 2 needs attention · 5 urgent improvement", "In special measures"),
        ("sefton/ward/E05016340", "137533", "Graded areas: 3 good · 2 requires improvement", None),
    ],
)
def test_summary_is_not_an_invented_overall_grade_and_retains_warnings(visit, route, urn, headline, warning):
    page = visit(f"#/{route}?show=schools", width=390)
    expect(page.get_by_role("tab", name="Local")).to_have_attribute("aria-selected", "true")
    entry = school_entry(page, urn)
    expect(entry.locator(".ofsted-result")).to_have_text(headline)
    if warning:
        expect(entry.get_by_text(warning, exact=True)).to_be_visible()
    if urn == "104516":
        expect(entry.get_by_text("Primary, short visit", exact=False)).to_be_visible()
    if urn == "152871":
        expect(entry.get_by_text("From before the school became an academy or changed trust", exact=True)).to_be_visible()
    if urn == "137533":
        entry.get_by_text("More details", exact=True).click()
        expect(entry.get_by_text("Average Attainment 8 score, 2025/26 (provisional): 44.1", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_ofsted_filters_keep_details_collapsed_and_report_links(visit, prefix):
    page = visit(f"#/{prefix}?show=ofsted", width=390)
    borough = "Sefton" if prefix else "Liverpool"
    list_items = page.locator(".ofsted li")
    expect(list_items).to_have_count(len(AUDIT["boroughs"][borough]))
    expect(page.locator(".ofsted .school-details[open]")).to_have_count(0)
    assert set(page.locator(".ofsted h3 a").evaluate_all("(links) => links.map((a) => a.href)")) == set(
        AUDIT["boroughs"][borough].values()
    )
    page.get_by_role("button", name="Primary", exact=True).click()
    expect(page.locator(".ofsted .school-details[open]")).to_have_count(0)
    assert 0 < list_items.count() < len(AUDIT["boroughs"][borough])
    page.get_by_role("button", name="All", exact=True).click()
    expect(list_items).to_have_count(len(AUDIT["boroughs"][borough]))
    expect(page.locator(".ofsted .school-details[open]")).to_have_count(0)
