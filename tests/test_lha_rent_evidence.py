"""Independently recounted weekly rent evidence; the monthly UC table stays primary."""

import json

import pytest
from lha_rent_evidence import build, rent_samples
from playwright.sync_api import expect
from test_data import ROOT, data
from test_site import look_up

pytest_plugins = ["test_site"]

# Independent CSV recount and published VOA workbook (Tables 2 and 4).
# (weekly HB LHA pence, 30th-percentile net rent pence, all rents, rents <= limit)
EXPECTED = {
    "23": [
        (7925, 9075, 417, 43),
        (11507, 14384, 1066, 136),
        (13693, 16685, 2752, 268),
        (14959, 18411, 2296, 262),
        (20137, 23014, 238, 42),
    ],
    "21": [
        (8500, 11653, 57, 3),
        (10932, 12082, 202, 12),
        (13808, 16685, 526, 33),
        (17836, 20712, 303, 29),
        (21288, 28767, 62, 5),
    ],
}
FIELDS = ["weeklyHousingBenefitPence", "p30WeeklyRentPence", "sampleCount", "atOrBelow"]
MARKETS = {"23": "Greater Liverpool", "21": "Southport"}


def test_weekly_rent_source_receipt():
    evidence = data("lha-rents")
    lha = data("lha")
    assert evidence["rentPeriod"] == "1 October 2024 to 30 September 2025"
    assert evidence["ratePeriod"] == lha["period"] == "April 2026 to March 2027"
    assert set(evidence["markets"]) == set(MARKETS) == set(lha["rates"])
    assert {key: value["sha256"] for key, value in evidence["source"].items()} == {
        "workbook": "ea8664cc0d4e3c94c5e8ba3ab0373192531bf1099922a779fb24942c5ae59f6c",
        "rents": "4ed4e12b2307a339545271dea3f4d5805cf25cdcb6f757d2f9dfa3c3fe22edbc",
    }
    assert sum(row[2] for rows in EXPECTED.values() for row in rows) == 7919
    for code, expected in EXPECTED.items():
        market = evidence["markets"][code]
        assert market["name"] == MARKETS[code] == lha["rates"][code]["name"]
        assert [tuple(band[f] for f in FIELDS) for band in market["bands"]] == expected
        assert len(market["bands"]) == 5
        assert all(0 <= covered <= count and rent > lha for lha, rent, count, covered in expected)
    # Monthly UC rates are a different series and are preserved exactly.
    assert lha["rates"]["23"]["monthlyPence"] == [34436, 50000, 59500, 65000, 87500]
    assert lha["rates"]["21"]["monthlyPence"] == [36935, 47500, 60000, 77500, 92500]


def test_raw_rent_evidence_recount():
    workbook = ROOT / "raw/lha-hb-tables.xlsx"
    rents = ROOT / "raw/lha-shadow-rents.csv"
    if not (workbook.exists() and rents.exists()):
        pytest.skip("download matching weekly LHA tables and Shadow List of Rents first")
    assert build(ROOT / "site/data", workbook.read_bytes(), rents.read_bytes()) == data("lha-rents")


@pytest.mark.parametrize(
    "row,reason",
    [
        ("100,Month,Greater Liverpool,Cat A", "period or category"),
        ("100,Week,Greater Liverpool,Cat F", "period or category"),
        ("100,Week,Greater Liverpool,Cat A", "Missing rent sample"),
    ],
)
def test_unexpected_source_category_or_missing_sample_rejected(row, reason):
    blob = f"NET_RENT,PERIOD,BRMA,LHA_TYPE\n{row}\n".encode()
    with pytest.raises(ValueError, match=reason):
        rent_samples(blob, {"Greater Liverpool"})


def open_evidence(page):
    detail = page.locator(".lha-rent-evidence")
    expect(detail).not_to_have_attribute("open", "")
    detail.get_by_text("How rent limits compare with local rents", exact=True).click()
    expect(detail.locator(".lha-rent-tables")).to_contain_text("30th-percentile net rent")
    return detail


@pytest.mark.parametrize(
    "route,codes",
    [
        ("area/E01006609", ["23"]),
        ("sefton/area/E01006920", ["21"]),
        ("sefton/area/E01007022", ["23", "21"]),
        ("sefton/ward/E05016345", ["23", "21"]),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_optional_weekly_comparison_scope_and_values(visit, route, codes, width):
    page = visit(f"#/{route}", width=width)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.get_by_role("tab", name="Homes").click()
    primary = page.locator(".lha-rates > .grid")
    expect(primary.get_by_role("rowheader", name="4 bedrooms or more")).to_be_visible()
    detail = page.locator(".lha-rent-evidence")
    expect(detail.get_by_role("table")).to_have_count(0)
    assert not any(url.endswith("/lha-rents.js") for url in requests)
    detail = open_evidence(page)
    expect(detail.get_by_role("heading")).to_have_text([MARKETS[code] for code in codes])
    expect(detail).to_contain_text("1 October 2024 to 30 September 2025")
    expect(detail).to_contain_text("weekly Housing Benefit LHA")
    expect(detail).to_contain_text("not currently available listings")
    expect(detail).to_contain_text("four-bedroom sample covers four-bedroom homes")
    tables = detail.get_by_role("table")
    expect(tables).to_have_count(len(codes))
    labels = ["Shared accommodation", "1 bedroom", "2 bedrooms", "3 bedrooms", "4 bedrooms"]
    for i, code in enumerate(codes):
        for label, (lha, rent, count, within) in zip(labels, EXPECTED[code], strict=True):
            row = tables.nth(i).get_by_role("row", name=label, exact=False)
            expect(row).to_contain_text(f"£{rent / 100:.2f} rent")
            expect(row).to_contain_text(f"£{lha / 100:.2f} LHA")
            expect(row).to_contain_text(f"£{(rent - lha) / 100:.2f} above limit")
            expect(row).to_contain_text(f"{within:,} of {count:,} rents")
            expect(row).to_contain_text(f"{100 * within / count:.1f}%")
    assert any(url.endswith("/lha-rents.js") for url in requests)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(primary.get_by_role("rowheader", name="4 bedrooms or more")).to_be_visible()


@pytest.mark.parametrize("base_mode", ["http", "disk", "single file"])
@pytest.mark.parametrize("postcode,market,share", [("L23 2SJ", "Greater Liverpool", "12.8%"), ("L38 3RA", "Southport", "5.9%")])
def test_exact_postcode_rent_evidence(visit, server, base_mode, postcode, market, share):
    bundle = ROOT / "dist/Open-Liverpool.html"
    if base_mode == "single file" and not bundle.exists():
        pytest.skip("run pipeline/bundle.py first")
    url = {"http": server, "disk": (ROOT / "site/index.html").as_uri(), "single file": bundle.as_uri()}[base_mode]
    page = visit(base=url, width=320)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    look_up(page, postcode)
    page.get_by_role("tab", name="Homes").click()
    detail = open_evidence(page)
    expect(detail.get_by_role("heading")).to_have_text([market])
    expect(detail.get_by_role("row", name="1 bedroom", exact=False)).to_contain_text(share)
    assert postcode.replace(" ", "").lower() not in page.url.replace(" ", "").lower()
    assert not any(postcode.replace(" ", "").lower() in url.replace("%20", "").lower() for url in requests)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_missing_sample_is_unavailable_but_zero_comparison_is_real(visit):
    page = visit("#/area/E01006609")
    altered = data("lha-rents")
    altered["markets"]["23"]["bands"][0]["sampleCount"] = 0
    altered["markets"]["23"]["bands"][1]["atOrBelow"] = 0
    page.route(
        "**/lha-rents.js",
        lambda route: route.fulfill(body=f'OL.data("lha-rents",{json.dumps(altered)});', content_type="text/javascript"),
    )
    page.get_by_role("tab", name="Homes").click()
    detail = open_evidence(page)
    missing = detail.get_by_role("row", name="Shared accommodation", exact=False)
    expect(missing).to_contain_text("Unavailable")
    expect(missing).not_to_contain_text("0.0%")
    zero = detail.get_by_role("row", name="1 bedroom", exact=False)
    expect(zero).to_contain_text("0.0%")
    expect(zero).to_contain_text("0 of 1,066 rents")
