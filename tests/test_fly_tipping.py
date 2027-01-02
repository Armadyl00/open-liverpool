"""Borough-wide official Defra source, figures and useful mobile display."""

import hashlib
import json

import pytest
from fly_tipping import build
from playwright.sync_api import expect
from test_data import ROOT, data
from test_site import base, server, visit  # noqa: F401, F811

# Exact values read from the official LA_incidents sheet, including denominator and rate.
LIVERPOOL = [
    [20780, 498042, 417],
    [24326, 500474, 486],
    [18976, 485022, 391],
    [23404, 496770, 471],
    [20003, 503216, 398],
    [20300, 508961, 399],
]
SEFTON = [
    [3837, 276410, 139],
    [4046, 275899, 147],
    [3960, 279693, 142],
    [3903, 281027, 139],
    [3630, 283720, 128],
    [4110, 286281, 144],
]


def test_fly_tipping_source():
    got = data("fly-tipping")
    assert got["boroughs"] == {"Liverpool": LIVERPOOL, "Sefton": SEFTON}
    assert got["years"] == ["2019-20", "2020-21", "2021-22", "2022-23", "2023-24", "2024-25"]
    assert got["source"]["sha256"] == "f9d5eff2d132be2f193c957b23cbf5785b944495a666a0644018afe960270350"
    assert got["source"]["reportingBasis"] == "All incidents"
    assert got["source"]["publicationDate"] == "2026-02-25"
    assert got["source"]["period"] == "April 2019 to March 2025"
    # Independently decoded published numeric cell values, not parser self-recount.
    digest = hashlib.sha256(json.dumps(got["boroughs"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert digest == "c93be806a375b2766e676e73cf1915a789382a0e33d7f2a5d1b550750fd48a90"


def test_fly_tipping_raw():
    path = ROOT / "raw/fly-tipping.ods"
    if not path.exists():
        pytest.skip("Download official Defra workbook as documented")
    assert build(path) == data("fly-tipping")


@pytest.mark.parametrize("prefix,name,count,rate", [("", "Liverpool", "20,300", "39.9"), ("sefton/", "Sefton", "4,110", "14.4")])
@pytest.mark.parametrize("width", [320, 1280])
def test_borough_fly_tipping_history(visit, prefix, name, count, rate, width):  # noqa: F811
    page = visit(f"#/{prefix}", width=width)
    details = page.locator(".fly-tipping")
    expect(details).to_have_count(1)
    assert not page.evaluate('Object.hasOwn(OL.store, "fly-tipping")')
    details.locator("summary").click()
    expect(details).to_contain_text(f"All of {name}")
    row = details.get_by_role("row", name="2024/25", exact=False)
    expect(row).to_contain_text(count)
    expect(row).to_contain_text(rate)
    expect(details.get_by_role("row")).to_have_count(7)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix", ["", "sefton/"])
@pytest.mark.parametrize("width", [320, 390])
def test_fly_tipping_reflow_at_double_text_size(visit, prefix, width):  # noqa: F811
    page = visit(f"#/{prefix}", width=width)
    details = page.locator(".fly-tipping")
    details.locator("summary").click()
    expect(details.get_by_role("row", name="2024/25", exact=False)).to_be_visible()
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(details.get_by_role("row")).to_have_count(7)


@pytest.mark.parametrize("prefix,count", [("", "20,300"), ("sefton/", "4,110")])
def test_fly_tipping_offline_and_sources(visit, base, prefix, count):  # noqa: F811
    page = visit(f"#/{prefix}", base=base, width=390)
    details = page.locator(".fly-tipping")
    details.locator("summary").click()
    expect(details.get_by_role("row", name="2024/25", exact=False)).to_contain_text(count)
    details.get_by_role("link", name="Sources and definitions").click()
    definition = page.locator("details", has_text="Fly-tipping recorded by council")
    definition.locator("summary").click()
    expect(definition).to_contain_text("reporting basis covering staff and customer reports")
    expect(page.get_by_role("row", name="Fly-tipping recorded by council", exact=False)).to_contain_text(
        "April 2019 to March 2025"
    )
