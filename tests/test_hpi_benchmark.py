"""Pinned monthly official HPI source evidence, independently recounted and displayed separately."""

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest
from hpi_benchmark_asset import generate, payload
from playwright.sync_api import expect
from snapshot import differences, optional_asset
from test_data import ROOT, data
from test_pages import web, web_dir  # noqa: F401

pytest_plugins = ["test_site"]
RECEIPT = json.loads((Path(__file__).parent / "hpi-source-oct26.json").read_text())


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_hpi_annual_publication_matches_independent_monthly_source():
    source = RECEIPT["source"]
    published = data("hpi-benchmark")
    assert published == {
        "source": source["url"],
        "release": source["release_page"],
        "sha256": source["sha256"],
        "through": source["through"],
        "publication": source["publication_date"],
        "base": source["base"],
        "annualIndex": published["annualIndex"],
    }
    expected_months = {f"{year}-{month:02d}-01" for year in range(2013, 2027) for month in range(1, 11 if year == 2026 else 13)}
    assert set(published["annualIndex"]) == set(RECEIPT["boroughs"]) == {"E08000012", "E08000014"}
    rows = []
    for code, borough in RECEIPT["boroughs"].items():
        monthly = borough["monthly"]
        assert len(monthly) == borough["monthly_count"] == 166
        assert set(monthly) == expected_months
        assert canonical_hash(monthly) == borough["canonical_monthly_sha256"]
        assert Decimal(monthly["2023-01-01"]) == 100
        assert monthly["2026-10-01"] == borough["latest_month"]
        expected = []
        for year in range(2013, 2027):
            values = [Decimal(v) for month, v in monthly.items() if month[:4] == str(year)]
            mean = (sum(values) / len(values)).quantize(Decimal("0.01"))
            expected.append([year, str(mean), len(values)])
        assert expected == borough["annual_mean_month_count"]
        assert published["annualIndex"][code] == [[year, float(mean), count] for year, mean, count in expected]
        rows.extend(
            {"Date": date, "Region_Name": borough["name"], "Area_Code": code, "Index": index} for date, index in monthly.items()
        )
    assert payload(rows) == published


def test_hpi_asset_digest_changes_with_any_month_or_year_value():
    current = data("hpi-benchmark")
    before = optional_asset(current, "hpi")
    current["annualIndex"]["E08000012"][-1][1] += 1
    assert differences(before, optional_asset(current, "hpi"))["hpi"]["changed"] == ["city"]
    assert differences(optional_asset(None, "hpi"), before)["hpi"]["added"] == ["city"]


def test_hpi_unverified_source_rejected(tmp_path):
    path = tmp_path / "wrong.csv"
    path.write_text("not the pinned file")
    with pytest.raises(ValueError, match="pinned"):
        generate(path, tmp_path / "hpi-benchmark.js")
    assert not (tmp_path / "hpi-benchmark.js").exists()


def test_hpi_exact_full_source_rebuild(tmp_path):
    raw = ROOT / "raw/Indices-2026-10.csv"
    if not raw.exists():
        pytest.skip("supply the pinned official October HPI CSV")
    output = tmp_path / "hpi-benchmark.js"
    generate(raw, output)
    assert output.read_bytes() == (ROOT / "site/data/hpi-benchmark.js").read_bytes()
    with raw.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            code = row["Area_Code"]
            if code in RECEIPT["boroughs"] and row["Date"] in RECEIPT["boroughs"][code]["monthly"]:
                assert row["Index"] == RECEIPT["boroughs"][code]["monthly"][row["Date"]]


@pytest.mark.parametrize(
    "prefix,borough,latest,reference_annual",
    [
        ("", "Liverpool", "112.67", "99.52"),
        ("sefton/", "Sefton", "109.80", "99.20"),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_hpi_borough_chart_distinct_from_sale_medians(visit, prefix, borough, latest, reference_annual, width):
    page = visit(f"#/{prefix}?show=price", width=width)
    chart = page.locator(".hpi-benchmark")
    expect(chart.get_by_role("heading", name="Official UK House Price Index")).to_be_visible()
    expect(chart.locator("figcaption")).to_contain_text(borough + " · mix-adjusted price index")
    expect(chart.locator(".reading:visible")).to_have_text(latest + " · 10 months")
    expect(chart.locator("p.cap")).to_contain_text("January 2023 = 100")
    expect(chart.locator("p.cap")).to_contain_text("2026 includes January to Oct (10 months)")
    picker = chart.get_by_role("combobox")
    expect(picker.locator("option").last).to_have_text("Jan–Oct 2026")
    picker.select_option(label="2023")
    expect(chart.locator(".reading:visible")).to_have_text(reference_annual + " · 12 months")
    chart.locator("summary").click()
    expect(chart.locator("tbody tr").first).to_have_text("Jan–Oct 2026" + latest + "10")
    expect(chart.locator("tbody tr")).to_have_count(14)
    expect(page.locator(".price-history .reading:visible")).to_contain_text("£")
    page.locator("#year-price-type").select_option("F")
    expect(chart.locator(".reading:visible")).to_have_text(reference_annual + " · 12 months")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix,code,borough", [("", "E01006512", "Liverpool"), ("sefton/", "E01006920", "Sefton")])
def test_area_has_only_link_to_borough_index(visit, prefix, code, borough):
    page = visit(f"#/{prefix}area/{code}?show=price", width=390)
    expect(page.locator(".hpi-benchmark")).to_have_count(0)
    link = page.get_by_role("link", name=f"See the official UK House Price Index for {borough}")
    expect(link).to_have_attribute("href", f"#/{prefix}?show=price")
    assert not page.evaluate("performance.getEntriesByType('resource').some(r => r.name.endsWith('/hpi-benchmark.js'))")
    link.click()
    expect(page.locator(".hpi-benchmark figcaption")).to_contain_text(borough)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_hpi_asset_lazy_and_unavailable_preserves_prices(browser, server):
    context = browser.new_context()
    try:
        page = context.new_page()
        requests = []
        errors = []
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: errors.append(e))
        page.route("**/hpi-benchmark.js", lambda r: r.abort())
        page.goto(server + "#/")
        expect(page.locator("h1")).to_be_visible()
        assert not any(url.endswith("/hpi-benchmark.js") for url in requests)
        page.evaluate("location.hash = '#/?show=price'")
        expect(page.locator(".hpi-benchmark")).to_contain_text("Official borough index unavailable")
        expect(page.locator(".price-history-chart")).to_contain_text("Typical sold price by year")
        assert not errors
    finally:
        context.close()


@pytest.mark.parametrize("base", ["disk", "single file"], indirect=True)
def test_hpi_borough_chart_in_offline_modes(visit, base):
    page = visit("#/sefton/?show=price", base=base, width=390)
    expect(page.locator(".hpi-benchmark .reading:visible")).to_contain_text("109.80")


@pytest.mark.parametrize("failure", ["missing", "incomplete"])
def test_hosted_hpi_unavailable_keeps_sale_medians(browser, web, failure):  # noqa: F811
    context = browser.new_context(viewport={"width": 390, "height": 844})
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(e))
        route = "**/data/hpi-benchmark.js"
        if failure == "incomplete":
            invalid = data("hpi-benchmark")
            del invalid["annualIndex"]["E08000014"][-1]
            page.route(
                route,
                lambda r: r.fulfill(
                    content_type="application/javascript", body=f'OL.data("hpi-benchmark",{json.dumps(invalid)});'
                ),
            )
        else:
            page.route(route, lambda r: r.abort())
        page.goto(web + "sefton/?show=price")
        expect(page.locator(".hpi-benchmark")).to_contain_text("Official borough index unavailable")
        expect(page.locator(".price-history-chart")).to_contain_text("Typical sold price by year")
        page.unroute(route)
        page.reload()
        expect(page.locator(".hpi-benchmark .reading:visible")).to_contain_text("109.80")
        assert not errors
    finally:
        context.close()
