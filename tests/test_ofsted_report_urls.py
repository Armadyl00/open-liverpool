"""Each state school links to its actual Ofsted provider category."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]

AUDIT = json.loads(Path(__file__).with_name("ofsted-provider-url-audit.json").read_text())


@pytest.mark.parametrize(
    ("prefix", "borough", "register_count", "non_primary_count"),
    [("", "Liverpool", 169, 55), ("sefton/", "Sefton", 103, 29)],
)
def test_ofsted_report_urls_match_the_official_registry(visit, prefix, borough, register_count, non_primary_count):
    expected = AUDIT["boroughs"][borough]
    local = data(prefix + "facts")
    schools = local["schools"] + local["otherSchools"]
    assert len(expected) == register_count
    assert set(expected) == {s["urn"] for s in schools}
    assert sum("/provider/21/" not in url for url in expected.values()) == non_primary_count
    page = visit(f"#/{prefix}?show=ofsted")
    links = page.locator("ul.ofsted li h3 a")
    expect(links).to_have_count(register_count)
    urls = links.evaluate_all("(links) => links.map((a) => a.href)")
    assert set(urls) == set(expected.values())


def test_unknown_school_phase_uses_official_urn_search(visit):
    page = visit("#/?show=ofsted")
    urls = page.evaluate(
        """() => [
        ofstedReportUrl({urn: "104516", k: "Unknown"}),
        ofstedReportUrl({urn: "104516", k: "__proto__"}),
        ofstedReportUrl({urn: '" onmouseover="bad', k: "Primary"})
        ]"""
    )
    assert urls == [
        "https://reports.ofsted.gov.uk/search?q=104516",
        "https://reports.ofsted.gov.uk/search?q=104516",
        "https://reports.ofsted.gov.uk/",
    ]
