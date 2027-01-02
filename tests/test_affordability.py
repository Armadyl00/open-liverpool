"""Verify all local ONS figures against an independent source receipt and visible scope."""

import hashlib
import json

import pytest
from affordability import INCOME_SHEETS, build, wider_areas
from playwright.sync_api import expect
from test_data import ROOT, data

pytest_plugins = ["test_site"]


def test_affordability_source_receipt():
    report = data("affordability")
    assert report["boroughs"] == {
        "Liverpool": {"purchaseHundredths": 473, "rentTenthsPercent": 233},
        "Sefton": {"purchaseHundredths": 689, "rentTenthsPercent": 277},
    }
    assert {key: value["sha256"] for key, value in report["source"].items()} == {
        "purchase": "3abc6f99e7a72af80ccfce79c975d48727e4fd6d8a17568a4931cfa05e5c687b",
        "rental": "e6a1e358ba7a035272969f90d47369645650a7a566726a78ef112564d358a938",
        "income": "9f17da5c218d2edd336106e1f219e0f7f25e82373afa8be5d0dc7622e18c7ab7",
    }
    expected = wider_areas(ROOT / "site/data")
    assert len(expected) == len(report["income"]) == 99
    assert {code: (r["name"], r["district"]) for code, r in report["income"].items()} == expected
    assert all(len(row["measures"]) == 4 for row in report["income"].values())
    assert all(0 < l <= n <= u for row in report["income"].values() for n, l, u in row["measures"])
    # Canonical digest independently generated with openpyxl from all four official worksheets.
    canonical = {
        title: {code: row["measures"][i] for code, row in report["income"].items()} for i, title in enumerate(INCOME_SHEETS)
    }
    assert hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == (
        "cad405f7d354faa76a0a73712bd69df92d91833351fb7ff84a3a11b544bfccf0"
    )
    assert report["source"]["purchase"]["period"] == report["source"]["rental"]["period"] == "2024/25"
    assert report["source"]["income"]["period"] == "2022/23"


def test_raw_affordability_rebuild():
    paths = [ROOT / "raw" / f"affordability-{kind}.xlsx" for kind in ("purchase", "rental", "income")]
    if not all(p.exists() for p in paths):
        pytest.skip("download the three dated ONS workbooks as documented")
    assert build(ROOT / "site/data", *paths) == data("affordability")


@pytest.mark.parametrize(
    "route,area,amount,interval,purchase,rent",
    [
        ("area/E01006552", "Toxteth Park", "£20,188", "£17,475–£23,323", "4.73×", "23.3%"),
        ("area/E01006539", "Calderstones", "£41,070", "£35,868–£47,025", "4.73×", "23.3%"),
        ("area/E01006609", "Walton Hall", "£23,159", "£20,217–£26,529", "4.73×", "23.3%"),
        ("sefton/area/E01006967", "Bootle South", "£21,242", "£18,443–£24,465", "6.89×", "27.7%"),
        ("sefton/area/E01006991", "Formby South West", "£39,456", "£34,595–£45,000", "6.89×", "27.7%"),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_wider_income_and_borough_ratios(visit, route, area, amount, interval, purchase, rent, width):
    page = visit(f"#/{route}", width=width)
    page.get_by_role("tab", name="Homes").click()
    section = page.locator(".housing-affordability")
    expect(section.get_by_role("heading", name=f"Wider neighbourhood: {area}", exact=True)).to_be_visible()
    expect(section.get_by_text("Mean annual disposable household income after housing costs", exact=False)).to_contain_text(
        amount
    )
    expect(section.get_by_text(purchase, exact=True)).to_be_visible()
    expect(section.get_by_text(rent, exact=True)).to_be_visible()
    expect(section.get_by_text("2022/23", exact=True)).to_be_visible()
    expect(section.get_by_text("2024/25 · Borough-wide estimates")).to_be_visible()
    section.get_by_text("All household income estimates and confidence intervals").click()
    expect(section.get_by_text(interval, exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("tab", name="Local").click()
    expect(section).to_have_count(0)


@pytest.mark.parametrize(
    "route,purchase,rent",
    [("?show=price", "4.73×", "23.3%"), ("sefton/?show=price", "6.89×", "27.7%"), ("sefton/ward/E05016345", "6.89×", "27.7%")],
)
def test_borough_only_affordability(visit, base, route, purchase, rent):
    page = visit(f"#/{route}", base=base, width=390)
    if "ward" in route:
        page.get_by_role("tab", name="Homes").click()
    section = page.locator(".housing-affordability")
    expect(section.get_by_text(purchase, exact=True)).to_be_visible()
    expect(section.get_by_text(rent, exact=True)).to_be_visible()
    expect(section.get_by_text("2024/25 · Borough-wide estimates")).to_be_visible()
    expect(section.get_by_text("Wider neighbourhood", exact=False)).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
