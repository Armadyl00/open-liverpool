"""Official aggregate valid-EPC data, exact geography and scope."""

import hashlib
import json

import pytest
from epc import area_geographies, build, integer_figure
from playwright.sync_api import expect
from test_data import ROOT, data
from test_site import base, server, visit  # noqa: F401, F811


def test_epc_source_receipt():
    report = data("epc")
    areas = area_geographies(ROOT / "site/data")
    assert len(report["areas"]) == len(areas) == 493
    assert report["areas"].keys() == areas.keys()
    assert report["boroughs"] == {"Liverpool": [71, 6303], "Sefton": [69, 5311], "England": [69, 5489]}
    assert report["areas"]["E01006581"] == [61, 1632]
    assert report["areas"]["E01034407"] == [82, 9726]
    assert report["areas"]["E01006960"] == [61, 1646]
    assert report["areas"]["E01007002"] == [84, 8829]
    assert all(score > 0 and 0 <= share <= 10000 for score, share in report["areas"].values())
    # Independent direct OpenDocument XML read, not the generator's table parser.
    canonical = {k: report[k] for k in ("areas", "boroughs")}
    digest = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert digest == "ade7ad1db35d2cfc9173d5130de65bb3d834332720c720a41bc239e4620ca480"
    source = report["source"]
    assert source["publicationDate"] == "2026-10-29"
    assert source["period"] == "April 2016 to March 2026"
    assert source["localSampleCountsPublished"] is False
    assert source["coverageEnglandPercent"] == 52
    assert source["workbooks"]["median"]["sha256"] == "18d3af9918f5e41eaf819fa9fd10d535b4c8c6a8d394b97f5fb1c0f7a2cbbd9c"
    assert source["workbooks"]["cPlus"]["sha256"] == "9ae2818834950813032ecb670b6d35ea320ab14c30147396da2ccd8db8e44e98"
    # The source-audit digest is the canonical manifest of both independently verified workbooks.
    manifest = {name: x["sha256"] for name, x in source["workbooks"].items()}
    assert hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == (
        "dfa1a871b0bccee6e8ce041b9cff5a5d5f9cc33afbb9f8833a2b053e597eb61a"
    )


def test_epc_raw_rebuild():
    paths = [ROOT / "raw" / f"epc-lt{i}.ods" for i in (1, 2)]
    if not all(path.exists() for path in paths):
        pytest.skip("download two official aggregate EPC workbooks as documented")
    assert build(ROOT / "site/data", *paths) == data("epc")


def test_epc_source_precision_and_zero():
    assert integer_figure("0", 100) == 0
    assert integer_figure("100.00", 100) == 10000
    assert integer_figure("63.03", 100) == 6303
    for invalid in ("-0.01", "100.01", "0.001", "NaN"):
        with pytest.raises(ValueError):
            integer_figure(invalid, 100)


@pytest.mark.parametrize(
    "prefix,code,area_name,score,share,borough_share",
    [
        ("", "E01006581", "Corbridge Road area", "61 (band D)", "16.32%", "63.03%"),
        ("", "E01034407", "Cornhill area", "82 (band B)", "97.26%", "63.03%"),
        ("sefton/", "E01006960", "Stuart Road North area", "61 (band D)", "16.46%", "53.11%"),
        ("sefton/", "E01007002", "Blowick Moss Lane area", "84 (band B)", "88.29%", "53.11%"),
    ],
)
@pytest.mark.parametrize("width", [320, 1280])
def test_epc_area_has_exact_values(visit, prefix, code, area_name, score, share, borough_share, width):  # noqa: F811
    page = visit(f"#/{prefix}area/{code}", width=width)
    expect(page.locator(".home-epc")).to_have_count(0)
    page.get_by_role("tab", name="Homes").click()
    section = page.locator(".home-epc")
    expect(section).to_contain_text("Dwellings with valid EPCs only · April 2016 to March 2026")
    row = section.get_by_role("row", name=area_name, exact=False)
    expect(row).to_contain_text(score)
    expect(row).to_contain_text(share)
    expect(section.get_by_role("row", name="Sefton" if prefix else "Liverpool", exact=False)).to_contain_text(borough_share)
    expect(section.get_by_role("row", name="England", exact=False)).to_contain_text("54.89%")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("tab", name="Local").click()
    expect(section).to_have_count(0)


@pytest.mark.parametrize("prefix,score,share", [("", "71 (band C)", "63.03%"), ("sefton/", "69 (band C)", "53.11%")])
def test_epc_borough_on_energy_topic_and_offline(visit, base, prefix, score, share):  # noqa: F811
    page = visit(f"#/{prefix}?show=electricity", base=base, width=390)
    section = page.locator(".home-epc")
    expect(section.get_by_role("row", name="Sefton" if prefix else "Liverpool", exact=False)).to_contain_text(score)
    expect(section).to_contain_text(share)
    expect(section.get_by_role("row")).to_have_count(3)  # header, borough, England
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_epc_band_thresholds_and_no_ward_estimate(visit):  # noqa: F811
    page = visit("#/sefton/ward/E05016345", width=375)
    page.get_by_role("tab", name="Homes").click()
    expect(page.locator(".home-epc")).to_have_count(0)
    assert page.evaluate("[101,92,91,81,80,69,68,55,54,39,38,21,20,1].map(epcBand).join('')") == "AABBCCDDEEFFGG"


def test_epc_zero_is_not_missing(visit):  # noqa: F811
    page = visit("#/area/E01006581", width=375)
    page.get_by_role("tab", name="Homes").click()
    section = page.locator(".home-epc")
    row = section.get_by_role("row", name="Corbridge Road area", exact=False)
    expect(row).to_contain_text("16.32%")
    for values, label in [([61, 0], "0.00%"), (None, "Not available")]:
        page.evaluate("(values) => { OL.store.epc.areas.E01006581 = values; }", values)
        page.get_by_role("tab", name="Local").click()
        page.get_by_role("tab", name="Homes").click()
        expect(row).to_contain_text(label)


@pytest.mark.parametrize("postcode,area,share", [("L16 0JN", "E01006581", "16.32%"), ("L20 9AB", "E01006960", "16.46%")])
def test_epc_postcode_opens_the_surrounding_lsoa(visit, postcode, area, share):  # noqa: F811
    page = visit(width=375)
    search = page.get_by_role("combobox", name="Street or postcode")
    search.fill(postcode)
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_role("tab", name="Homes")).to_be_visible()
    page.get_by_role("tab", name="Homes").click()
    expect(page.locator(".home-epc")).to_contain_text(share)
    assert area in page.url and postcode.replace(" ", "") not in page.url.replace("+", "")
