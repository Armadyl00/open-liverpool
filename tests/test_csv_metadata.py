"""Verify the companion dictionary through the same download controls as the CSV files."""

import csv
import json
import re

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_site import base, server, visit  # noqa: F401, F811


@pytest.mark.parametrize("route,suffix,counts", [("#/sources", "", (302, 64)), ("#/sefton/sources", "-sefton", (191, 22))])
def test_download_csv_metadata(visit, base, route, suffix, counts):  # noqa: F811
    page = visit(route, base=base, width=375)
    button = page.get_by_role("button", name="Download the CSV data dictionary (JSON)")
    expect(button).to_be_visible()
    with page.expect_download() as got:
        button.press("Enter")
    assert got.value.suggested_filename == f"open-liverpool{suffix}-data-dictionary.json"
    text = got.value.path().read_text(encoding="utf-8")
    metadata = json.loads(text)
    assert metadata["schemaVersion"] == 1
    assert not re.search(r"\b(?:L|PR)\d{1,2}\s?\d[A-Z]{2}\b", text)
    sources = metadata["sources"]
    for selector, file, count in zip([".csv", ".csv-wards"], metadata["files"], counts, strict=True):
        with page.expect_download() as got:
            page.locator(selector).click()
        assert file["filename"] == got.value.suggested_filename
        rows = list(csv.DictReader(got.value.path().read_text(encoding="utf-8").splitlines()))
        assert len(rows) == file["rows"] == count
        columns = {column["name"]: column for column in file["columns"]}
        assert list(columns) == list(rows[0])
        assert all(column["definition"] and column["unit"] and column["missing"] for column in columns.values())
        assert all(set(column["sourceIds"]) <= sources.keys() and column["sourceIds"] for column in columns.values())
        post = columns["median_metres_to_post_office_straight_line_non_commercial_use_only"]
        assert any("non-commercial-government-licence" in (sources[s]["licence"] or "") for s in post["sourceIds"])
        assert columns[f"typical_sold_price_{for_site()['salesColumns']}"]["period"] == for_site()["sales"]
        assert (
            columns["addresses_medium_or_high_flood_risk_per_postcode"]["denominator"]
            == "Matching postcodes present in flood source"
        )
        assert columns["shared_or_student_homes_pct_2021"]["definition"].endswith("not a count of student homes or HMOs")
        assert columns["takeaways_2026"]["period"] is None
        assert sources["food"]["extractDate"] == page.evaluate("facts.city.foodDate")
    assert sources["flood"]["extractDate"] == page.evaluate("FLOOD_DATE")
    assert sources["bills"]["licence"] is None
