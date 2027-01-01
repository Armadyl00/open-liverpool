"""A population-normalised ranking is distinct from a recorded count."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize(
    "prefix,borough,total,pop,rate,first,second,counts,people,rates",
    [
        ("", "Liverpool", "61,941", "507,915", "122", "Earle Road", "Sleepers Hill", [415, 253], [4154, 1355], [100, 187]),
        ("sefton/", "Sefton", "21,313", "287,583", "74", "Canal Street", "West Street", [807, 563], [2170, 1181], [372, 477]),
    ],
)
@pytest.mark.parametrize("width", [390, 1280])
def test_count_and_rate_topics_and_complete_rankings(
    visit, prefix, borough, total, pop, rate, first, second, counts, people, rates, width
):
    page = visit(f"#/{prefix}?show=crimes", width=width)
    expect(page.locator(".headline")).to_contain_text(total)
    expect(page.locator(".explain")).to_contain_text(f"{rate} crimes per 1,000 residents")
    expect(page.locator(".explain")).to_contain_text(pop)
    page.get_by_role("button", name="Show all 302 areas" if not prefix else "Show all 191 areas").click()
    count_box = page.locator(".crime-rankings")
    assert count_box.locator("select").input_value() == "count-desc"
    names = count_box.locator("tbody tr th a").all_inner_texts()
    assert names.index(f"{first} area") < names.index(f"{second} area")
    topic = page.get_by_role("button", name="Crimes per 1,000 residents", exact=True)
    topic.click()
    expect(topic).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".headline")).to_contain_text(f"{rate} recorded crimes per 1,000 residents in {borough}")
    expect(page.locator(".explain")).to_contain_text(total)
    expect(page.locator(".explain")).to_contain_text(pop)
    expect(page.locator(".mapkey")).to_contain_text("Crimes per 1,000 residents")
    expect(page.locator(".mapkey")).to_contain_text("50 to 150")
    expect(page.locator(".chart")).to_contain_text(f"Crimes in {borough} each month")
    page.get_by_role("button", name="Show all 302 areas" if not prefix else "Show all 191 areas").click()
    box = page.locator(".crime-rankings")
    rows = box.locator("tbody tr")
    expect(rows).to_have_count(302 if not prefix else 191)
    assert box.locator("select").input_value() == "rate-desc"
    hrefs = rows.locator("th a").evaluate_all("(links) => links.map(a => a.getAttribute('href'))")
    codes = [link.split("/area/")[1].split("?")[0] for link in hrefs]
    assert codes == page.evaluate(
        "[...core.areas].sort((a,b)=> 1000*b.x.crimes/b.x.residents - 1000*a.x.crimes/a.x.residents "
        "|| a.n.localeCompare(b.n) || a.c.localeCompare(b.c)).map(a=>a.c)"
    )

    def positions():
        names = rows.locator("th a").all_inner_texts()
        return names.index(f"{first} area"), names.index(f"{second} area")

    a, b = positions()
    assert b < a
    for name, count, residents, per_1000 in zip([first, second], counts, people, rates, strict=True):
        cells = box.locator("tbody tr", has=page.get_by_role("link", name=f"{name} area", exact=True)).locator("td")
        assert cells.all_inner_texts() == [f"{count:,}", f"{residents:,}", str(per_1000)]
    box.locator("select").select_option("count-desc")
    a, b = positions()
    assert a < b
    expect(topic).to_have_attribute("aria-pressed", "true")
    assert "show=crimeRate" in page.url
    box.locator("select").select_option("rate-asc")
    a, b = positions()
    assert a < b
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_rate_ranking_uses_unrounded_values_and_missing_zero_population(visit):
    page = visit("#/?show=crimeRate")
    page.get_by_role("button", name="Show all 302 areas").click()
    rows = page.locator(".crime-rankings tbody tr")
    hrefs = rows.locator("th a").evaluate_all("(links) => links.map(a => a.getAttribute('href'))")
    codes = [link.split("/area/")[1].split("?")[0] for link in hrefs]
    assert codes == page.evaluate(
        "[...core.areas].sort((a,b)=> 1000*b.x.crimes/b.x.residents - 1000*a.x.crimes/a.x.residents "
        "|| a.n.localeCompare(b.n) || a.c.localeCompare(b.c)).map(a=>a.c)"
    )
    page.evaluate("core.areas.find(a => a.c === 'E01034401').x.residents = 0; home(new URLSearchParams('show=crimeRate'))")
    expect(page.locator(".mapkey")).to_contain_text("Unavailable")
    page.get_by_role("button", name="Show all 302 areas").click()
    box = page.locator(".crime-rankings")
    row = box.locator("tbody tr", has=page.get_by_role("link", name="Earle Road area", exact=True))
    assert row.locator("td").all_inner_texts() == ["415", "Unavailable", "Unavailable"]
    expect(box.locator("tbody tr").last).to_contain_text("Earle Road")
    box.locator("select").select_option("rate-asc")
    expect(box.locator("tbody tr").last).to_contain_text("Earle Road")


def test_rate_route_survives_borough_switch_filter_and_area_link(visit):
    page = visit("#/?show=crimeRate&only=price-0")
    expect(page.locator(".headline")).to_contain_text("122 recorded crimes")
    expect(page.locator(".matches")).to_contain_text("Crimes per 1,000 residents")
    expect(page.locator(".matches")).to_contain_text("Crimes recorded")
    expect(page.locator(".matches")).to_contain_text("Residents")
    page.locator(".boroughs").get_by_role("link", name="Sefton").click()
    expect(page.locator(".headline")).to_contain_text("74 recorded crimes")
    assert "show=crimeRate" in page.url and "only=price-0" in page.url
    first = page.locator(".matches tbody tr a").first
    expect(first).to_have_attribute("href", re.compile("show=crimeRate"))
    first.click()
    expect(page.get_by_role("tab", name="Crime")).to_have_attribute("aria-selected", "true")
    assert "show=crimeRate" in page.url
    expect(page.locator(".with")).to_have_attribute("href", re.compile("show=crimeRate"))


@pytest.mark.parametrize(
    "prefix,code,count,pop,rate", [("", "E05015279", "1,573", "13,653", 115), ("sefton/", "E05016344", "752", "14,749", 51)]
)
def test_ward_rate_topic_preserves_mapped_count(visit, prefix, code, count, pop, rate):
    page = visit(f"#/{prefix}ward/{code}?show=crimeRate")
    expect(page.locator("#show")).to_have_value("crimeRate")
    expect(page.locator(".sentence")).to_contain_text(f"{rate} crimes per 1,000 residents")
    expect(page.locator(".sentence")).to_contain_text(count)
    expect(page.locator(".sentence")).to_contain_text(pop)
    expect(page.locator(".sentence")).to_contain_text("mapped")
