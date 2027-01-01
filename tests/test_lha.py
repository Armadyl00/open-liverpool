"""Verified DWP monthly UC rates and independently decoded postcode/BRMA assignments."""

import hashlib
import json
from collections import Counter, defaultdict

import pytest
from lha import build, site_links
from playwright.sync_api import expect
from test_data import ROOT, data
from test_pages import web, web_dir  # noqa: F401
from test_site import look_up

pytest_plugins = ["test_site"]


def test_published_source_receipt():
    """The values and digest are from an independent National Grid ray-casting join."""
    lha = data("lha")
    assert lha["period"] == "April 2026 to March 2027"
    assert lha["rates"] == {
        "23": {"name": "Greater Liverpool", "monthlyPence": [34436, 50000, 59500, 65000, 87500]},
        "21": {"name": "Southport", "monthlyPence": [36935, 47500, 60000, 77500, 92500]},
    }
    assert {key: value["sha256"] for key, value in lha["source"].items()} == {
        "rates": "3b33d922342719b1970ff51b55f60dc4ea306d00bae63132c99b8977e89b0815",
        "boundaries": "51f72870007749e638f47ffe4eba410730e6c2fa94fffc3c4a0c8f760a522d2e",
        "postcodes": "2b1718d5f63d4eabb44c61c7b801586908f0cc7cf820844affa97ed2ce4c439a",
    }
    assert lha["source"]["rates"]["period"] == lha["period"]
    assert lha["source"]["boundaries"]["effective"] == "2026-04-01"
    assert lha["source"]["postcodes"]["datasetVersion"] == "2021.4.0"
    assert lha["source"]["postcodes"]["copyrightDate"] == "20261019"
    assert lha["source"]["postcodes"]["royalMailUpdateDate"] == "20261016"
    # Reconstruct all postcode assignments, not just the small number stored
    # explicitly. Compare the exact sorted mapping with the independent result.
    links = site_links(ROOT / "site/data")
    pairs, by_area, by_ward, totals = [], defaultdict(set), defaultdict(set), Counter()
    mixed = set()
    for postcode, (district, area, ward) in sorted(links.items()):
        ids = lha["areas"][area]
        if len(ids) == 1:
            rate_id = ids[0]
        else:
            mixed.add(postcode)
            rate_id = lha["mixedPostcodes"][postcode]
        assert rate_id in ids and str(rate_id) in lha["rates"]
        pairs.append([postcode, rate_id])
        totals[district, rate_id] += 1
        by_area[area].add(rate_id)
        by_ward[ward].add(rate_id)
    assert len(pairs) == 17331
    assert totals == {("E08000012", 23): 10618, ("E08000014", 23): 3936, ("E08000014", 21): 2777}
    assert set(lha["mixedPostcodes"]) == mixed and len(mixed) == 30
    assert lha["mixedPostcodes"]["L232SJ"] == 23 and lha["mixedPostcodes"]["L383RA"] == 21
    assert [code for code, ids in lha["areas"].items() if len(ids) > 1] == ["E01007022"]
    assert [code for code, ids in lha["wards"].items() if len(ids) > 1] == ["E05016345"]
    assert len(by_area) == 493 and len(by_ward) == 86
    assert {k: set(v) for k, v in lha["areas"].items()} == by_area
    assert {k: set(v) for k, v in lha["wards"].items()} == by_ward
    digest = hashlib.sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest()
    assert digest == "7681837021d3816eebefdd135c02ead39c44c57b5ffeba141ac78e0b1d90d7d4"


def test_raw_lha_rebuild():
    files = [ROOT / "raw" / name for name in ("lha-uc.csv", "lha-brma.zip", "codepo.zip")]
    if not all(file.exists() for file in files):
        pytest.skip("download the three matching LHA sources as documented")
    assert build(ROOT / "site/data", *(file.read_bytes() for file in files)) == data("lha")


@pytest.mark.parametrize(
    "route,markets,amounts",
    [
        ("area/E01006609", ["Greater Liverpool"], ["£344.36", "£500.00"]),
        ("sefton/area/E01006920", ["Southport"], ["£369.35", "£475.00"]),
        ("sefton/area/E01007022", ["Greater Liverpool", "Southport"], ["£344.36", "£369.35"]),
        ("sefton/ward/E05016345", ["Greater Liverpool", "Southport"], ["£344.36", "£369.35"]),
    ],
)
@pytest.mark.parametrize("width", [390, 1280])
def test_home_lha_scope(visit, route, markets, amounts, width):
    page = visit(f"#/{route}", width=width)
    page.get_by_role("tab", name="Homes").click()
    section = page.locator(".lha-rates")
    expect(section.get_by_role("heading", name="Local Housing Allowance")).to_be_visible()
    expect(section.get_by_role("columnheader")).to_have_count(1 + len(markets))
    for market in markets:
        expect(section.get_by_role("columnheader", name=market, exact=True)).to_be_visible()
    for amount in amounts:
        expect(section.get_by_text(amount, exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("tab", name="Local").click()
    expect(section).to_have_count(0)
    page.get_by_role("tab", name="Homes").click()
    expect(section.get_by_role("columnheader")).to_have_count(1 + len(markets))


@pytest.mark.parametrize("base_mode", ["http", "disk", "single file"])
@pytest.mark.parametrize(
    "postcode,market,amount", [("L23 2SJ", "Greater Liverpool", "£344.36"), ("L38 3RA", "Southport", "£369.35")]
)
def test_mixed_area_lookup_uses_exact_postcode(visit, server, base_mode, postcode, market, amount):
    bundle = ROOT / "dist/Open-Liverpool.html"
    if base_mode == "single file" and not bundle.exists():
        pytest.skip("run pipeline/bundle.py first")
    url = {"http": server, "disk": (ROOT / "site/index.html").as_uri(), "single file": bundle.as_uri()}[base_mode]
    page = visit(base=url, width=390)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    look_up(page, postcode)
    page.get_by_role("tab", name="Homes").click()
    section = page.locator(".lha-rates")
    expect(section.get_by_role("columnheader", name=market, exact=True)).to_be_visible()
    expect(section.get_by_role("columnheader")).to_have_count(2)
    expect(section.get_by_text(amount, exact=True)).to_be_visible()
    assert postcode.replace(" ", "").lower() not in page.url.replace(" ", "").lower()
    assert not any(postcode.replace(" ", "").lower() in url.replace("%20", "").lower() for url in requests)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [320, 1280])
def test_generated_web_mixed_area_postcode_and_reload(visit, web, width):  # noqa: F811
    page = visit("sefton/area/back-lane/", base=web, width=width)
    page.get_by_role("tab", name="Homes").click()
    section = page.locator(".lha-rates")
    expect(section.get_by_role("columnheader")).to_have_count(3)
    expect(section.get_by_text("Search a full postcode to see its rental market area.", exact=False)).to_be_visible()
    expect(section.get_by_role("rowheader", name="4 bedrooms or more")).to_be_visible()
    # Both searches resolve to the same area but opposite rental markets.
    for postcode, market, amount in [("L38 3RA", "Southport", "£369.35"), ("L23 2SJ", "Greater Liverpool", "£344.36")]:
        look_up(page, postcode)
        page.get_by_role("tab", name="Homes").click()
        expect(section.get_by_role("columnheader", name=market, exact=True)).to_be_visible()
        expect(section.get_by_role("columnheader")).to_have_count(2)
        expect(section.get_by_text(amount, exact=True)).to_be_visible()
        assert postcode.replace(" ", "") not in page.url.upper()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    expect(section.get_by_role("columnheader")).to_have_count(3)
    expect(section.get_by_text("Search a full postcode to see its rental market area.", exact=False)).to_be_visible()
