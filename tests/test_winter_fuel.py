"""Official seasonal benefit receipt: direct published borough figures, no derived claimant counts."""

import hashlib
import json
import re

import pytest
from playwright.sync_api import expect
from test_data import ROOT, data
from test_pages import web, web_dir  # noqa: F401
from winter_fuel import SOURCES as PINNED_SOURCES
from winter_fuel import build, read, read_receipt

pytest_plugins = ["test_site"]

RECEIPT_SHA = "7a1d1891fb6d78506b2c79692a9635d1cbc3381e9327e2367de1a4449b1bd5e6"
EXPECTED = {
    "Liverpool": {
        "code": "E08000012",
        "recipients": [70774, 17264, 73285],
        "beneficiaries": [None, 19196, 75136],
        "latestPaymentCounts": [23222, 3826, 33388, 12839],
    },
    "Sefton": {
        "code": "E08000014",
        "recipients": [61134, 8365, 62714],
        "beneficiaries": [None, 9211, 63512],
        "latestPaymentCounts": [22871, 5739, 22965, 11139],
    },
}
SOURCES = [
    "104339e751046d943be5cb3f99407d23daacd11a54bcb080d2e1dfaf338c1503",
    "edd22f8e76616c4883390faf77d9bb42c5d6aca384ec3ec01d0ea47a6993be8b",
    "d9ac5f8fa1dd9f392546477076375c394ecf7ec668ce0942be467d82180e4b0a",
]


def independent_receipt():
    p = ROOT / "tests/winter-fuel-source-audit.json"
    assert hashlib.sha256(p.read_bytes()).hexdigest() == RECEIPT_SHA
    return json.loads(p.read_text())


def test_winter_fuel_source():
    got = data("winter-fuel")
    assert got["boroughs"] == EXPECTED
    assert got["winters"] == ["2023-24", "2024-25", "2025-26"]
    assert got["latestWinter"] == "2025-26"
    assert got["amounts"] == [100, 150, 200, 300]
    assert [s["sha256"] for s in got["sources"]] == SOURCES
    assert [s["publication"] for s in got["sources"]] == ["2024-09-24", "2025-09-16", "2026-09-15"]
    # Independent exact published totals are not recomputed using disclosed amount bands.
    liver, sefton = got["boroughs"]["Liverpool"], got["boroughs"]["Sefton"]
    assert liver["recipients"][-1] - sum(liver["latestPaymentCounts"]) == 10
    assert sefton["recipients"][-1] - sum(sefton["latestPaymentCounts"]) == 0
    assert build(independent_receipt()) == got


def test_winter_fuel_invalid_source_refused(tmp_path):
    wrong = tmp_path / "source.ods"
    wrong.write_bytes(b"not the checked workbook")
    with pytest.raises(ValueError, match="checksum"):
        read(wrong, PINNED_SOURCES["2025-26"])
    receipt = independent_receipt()
    receipt["sources"]["2025-26"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="source or geography"):
        build(receipt)
    receipt = independent_receipt()
    receipt["data"]["2025-26"]["2_Local_Authority"]["rows"]["Liverpool"]["Total beneficiaries"] = 0
    with pytest.raises(ValueError, match="fewer than recipients"):
        build(receipt)


def test_winter_fuel_raw():
    raw = ROOT / "raw"
    if not all((raw / f"wfp-{winter}.ods").is_file() for winter in ("2023-24", "2024-25", "2025-26")):
        pytest.skip("Use the three exact official workbooks documented for the optional raw rebuild.")
    assert read_receipt(raw) == independent_receipt()
    assert build(read_receipt(raw)) == data("winter-fuel")


@pytest.mark.parametrize(
    "prefix,name,recipients,beneficiaries,previous,first,band",
    [
        ("", "Liverpool", "73,285", "75,136", "17,264", "70,774", "23,222"),
        ("sefton/", "Sefton", "62,714", "63,512", "8,365", "61,134", "22,871"),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_winter_fuel_borough_lazy(visit, prefix, name, recipients, beneficiaries, previous, first, band, width):
    page = visit(f"#/{prefix}", width=width)
    details = page.locator(".winter-fuel")
    expect(details).to_have_count(1)
    assert not page.evaluate('Object.hasOwn(OL.store, "winter-fuel")')
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    details.locator(":scope > summary").click()
    expect(details).to_contain_text(f"All of {name}")
    expect(details).to_contain_text(recipients + " people received a payment")
    expect(details).to_contain_text(beneficiaries + " beneficiaries, including recipients and their eligible partners")
    expect(details.get_by_role("row", name="2023/24", exact=False)).to_contain_text(first)
    expect(details.get_by_role("row", name="2024/25", exact=False)).to_contain_text(previous)
    expect(details.get_by_role("row", name="2025/26", exact=False)).to_contain_text(recipients)
    expect(details).to_contain_text("Eligibility narrowed in 2024/25 and widened in 2025/26")
    expect(details).to_contain_text("before any tax recovery")
    details.get_by_text("Payments by amount, 2025/26", exact=True).click()
    expect(details.get_by_role("row", name="£100", exact=False)).to_contain_text(band)
    expect(details).to_contain_text("Published amount categories may not add to the published total")
    expect(details.get_by_role("link", name="Check Winter Fuel Payment eligibility")).to_have_attribute(
        "href", "https://www.gov.uk/winter-fuel-payment"
    )
    assert len([url for url in requests if url.endswith("/winter-fuel.js")]) == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix", ["", "sefton/"])
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_front_disclosures_collapse_without_reserved_space(visit, prefix, width):
    page = visit(f"#/{prefix}", width=width)
    page.evaluate("() => document.fonts.ready.then(() => true)")
    index = page.locator(".index")
    # A one-column layout does not need a multicolumn fragmentation context.
    assert index.evaluate("(node) => getComputedStyle(node).columnCount") == ("auto" if width <= 760 else "3")

    def layout():
        return index.evaluate(
            """node => ({
                height: node.getBoundingClientRect().height,
                heading: node.nextElementSibling.getBoundingClientRect().top + window.scrollY
            })"""
        )

    before = layout()
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    for name, selector, asset in (
        ("Winter Fuel Payments", ".winter-fuel", "winter-fuel"),
        ("Fly-tipping recorded by council", ".fly-tipping", "fly-tipping"),
    ):
        details = page.locator(selector)
        summary = details.locator(":scope > summary")
        expect(summary).to_have_text(name)
        # Load the actual figures, and leave the nested payment amounts disclosure open.
        summary.click()
        expect(details.locator(".wide table").first).to_be_visible()
        if asset == "winter-fuel":
            details.get_by_text("Payments by amount, 2025/26", exact=True).click()
            expect(details.get_by_role("row", name="£100", exact=False)).to_be_visible()

        for _ in range(2):
            assert layout()["height"] > before["height"]
            summary.click()
            assert details.evaluate("(node) => !node.open")
            # Chromium's native closed details can still retain descendant layout boxes.
            # Explicit removal also prevents stale column fragmentation when a disclosure closes.
            assert details.evaluate(
                """node => Array.from(node.children).filter(child => child.tagName !== "SUMMARY")
                    .every(child => child.getClientRects().length === 0)"""
            )
            after = layout()
            assert abs(after["height"] - before["height"]) <= 1
            assert abs(after["heading"] - before["heading"]) <= 1
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            summary.click()
            expect(details.locator(".wide table").first).to_be_visible()

        summary.click()
        assert len([url for url in requests if url.endswith(f"/{asset}.js")]) == 1
        assert abs(layout()["height"] - before["height"]) <= 1


@pytest.mark.parametrize("prefix,count", [("", "73,285"), ("sefton/", "62,714")])
def test_winter_fuel_offline_and_sources(visit, base, prefix, count):
    page = visit(f"#/{prefix}", base=base, width=390)
    details = page.locator(".winter-fuel")
    details.locator(":scope > summary").click()
    expect(details.get_by_role("row", name="2025/26", exact=False)).to_contain_text(count)
    details.get_by_role("link", name="Sources and definitions").click()
    definition = page.locator("details").filter(has=page.get_by_text("Winter Fuel Payments", exact=True))
    definition.locator("summary").click()
    expect(definition).to_contain_text("do not include any HMRC recovery")
    expect(definition).to_contain_text("No ward or street estimates")
    expect(page.get_by_role("row", name="Winter Fuel Payments", exact=False)).to_contain_text(
        re.compile(r"15 Sep(?:t(?:ember)?)? 2026")
    )


def test_winter_fuel_not_on_street_or_ward(visit):
    for url in ("#/area/E01006609", "#/sefton/ward/E05016345"):
        page = visit(url, width=320)
        page.get_by_role("tab", name="People").click()
        expect(page.locator(".winter-fuel")).to_have_count(0)
        assert not page.evaluate('Object.hasOwn(OL.store, "winter-fuel")')


@pytest.mark.parametrize("failure", ["missing", "wrong-release"])
def test_hosted_winter_fuel_missing_asset_recovers(browser, web, web_dir, failure):  # noqa: F811
    # The generated runtime may be version-addressed; verify its actual asset and registration.
    releases = web_dir / "releases"
    if releases.is_dir():
        (release,) = releases.iterdir()
        assert f'data-release="{release.name}"' in (web_dir / "sefton/index.html").read_text(encoding="utf-8")
        asset = release / "data/winter-fuel.js"
        route = f"**/releases/{release.name}/data/winter-fuel.js"
        body = asset.read_text(encoding="utf-8")
        assert body.rstrip().endswith(f',"{release.name}");')
    else:
        asset = web_dir / "data/winter-fuel.js"
        route = "**/data/winter-fuel.js"
        if failure == "wrong-release":
            pytest.skip("Wrong-release registration is only relevant to versioned runtime builds")
        body = asset.read_text(encoding="utf-8")
    assert body.startswith('OL.data("winter-fuel",')
    context = browser.new_context(viewport={"width": 320, "height": 844})
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(e))
        if failure == "wrong-release":
            wrong_release = "0" * 64 if release.name != "0" * 64 else "1" * 64
            wrong = body.replace(f',"{release.name}");', f',"{wrong_release}");')
            assert wrong != body
            page.route(route, lambda r: r.fulfill(content_type="application/javascript", body=wrong))
        else:
            page.route(route, lambda r: r.abort())
        page.goto(web + "sefton/")
        details = page.locator(".winter-fuel")
        details.locator(":scope > summary").click()
        expect(details).to_contain_text("Figures unavailable")
        expect(details).not_to_contain_text("62,714")
        assert not page.evaluate("Object.hasOwn(OL.store, 'winter-fuel')")
        page.unroute(route)
        details.locator(":scope > summary").click()
        details.locator(":scope > summary").click()
        expect(details.get_by_role("row", name="2025/26", exact=False)).to_contain_text("62,714")
        expect(details).to_contain_text("63,512 beneficiaries")
        assert page.evaluate("Object.hasOwn(OL.store, 'winter-fuel')")
        assert not errors
    finally:
        context.close()
