"""Verify the companion dictionary through the same download controls as the CSV files."""

import csv
import json
import re

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_data import data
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
        prefix = "sefton/" if suffix else ""
        extract = data(prefix + "food")["date"]
        assert "takeaways_2026" not in columns
        assert columns["takeaways"]["period"] == sources["food"]["extractDate"] == extract
        assert columns["food_extract_date"]["sourceIds"] == ["food"]
        assert {row["food_extract_date"] for row in rows} == {extract}
        geography = "areas" if selector == ".csv" else "wards"
        assert [int(row["takeaways"]) for row in rows] == [x["take"] for x in data(prefix + "facts")[geography]]
        if selector == ".csv":
            # CTSOP 4.1, 31 March 2026, band All; count [c] source cells in each of the five periods.
            code, expected = ("E01006920", "0|0|1|0|6") if suffix else ("E01006514", "0|1|0|0|2")
            row = next(r for r in rows if r["area_code"] == code)
            assert row["built_suppressed_cells_by_period"] == expected
            column = columns["built_suppressed_cells_by_period"]
            assert column["unit"] == "suppressed source cell count list"
            assert column["definition"] == (
                "Pipe-delimited counts of suppressed source cells for the five construction periods "
                "in chronological order; counts may exceed 1"
            )
            assert column["period"] == "March 2026"
        assert sources["food"]["extractDate"] == page.evaluate("facts.city.foodDate")
    assert sources["flood"]["extractDate"] == page.evaluate("FLOOD_DATE")
    assert sources["bills"]["licence"] is None
    assert sources["sales"].get("publicationDate") == page.evaluate("facts.salesPublication ?? null")


@pytest.mark.parametrize("route", ["#/sources", "#/sefton/sources"])
def test_download_csv_metadata_sales_publication(visit, route):  # noqa: F811
    page = visit(route)
    button = page.get_by_role("button", name="Download the CSV data dictionary (JSON)")
    # Simulate old assets and a validated new source date without changing any real CSV data.
    for publication, expected in [(None, None), ("2026-12-30", "2026-12-30"), ("2026-02-31", None), ("invalid", None)]:
        page.evaluate(
            "(publication) => { if (publication === null) delete facts.salesPublication;"
            " else facts.salesPublication = publication; }",
            publication,
        )
        with page.expect_download() as got:
            button.click()
        metadata = json.loads(got.value.path().read_text(encoding="utf-8"))
        sales = metadata["sources"]["sales"]
        if expected is None:
            assert "publicationDate" not in sales
        else:
            assert sales["publicationDate"] == expected
        assert sales["extractDate"] is None
        for file in metadata["files"]:
            price = next(
                column for column in file["columns"] if column["name"] == f"typical_sold_price_{for_site()['salesColumns']}"
            )
            assert price["period"] == for_site()["sales"]


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_repeat_real_csv_and_dictionary_use_same_verified_values(visit, prefix):  # noqa: F811
    page = visit(f"#/{prefix}sources")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download the CSV data dictionary (JSON)").click()
    metadata = json.loads(downloaded.value.path().read_text(encoding="utf-8"))
    assert "D7BT" in metadata["sources"]["cpi"]["dataset"]
    assert metadata["sources"]["cpi"].get("publicationDate") == data(prefix + "facts").get("repeatCpiPublication")
    columns = {column["name"]: column for column in metadata["files"][1]["columns"]}
    with page.expect_download() as downloaded:
        page.locator(".csv-wards").click()
    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
    facts = data(prefix + "facts")
    for row, ward in zip(rows, facts["wards"], strict=True):
        for span, period in for_site()["resales"].items():
            name = f"repeat_sales_real_price_change_pct_{period['columns']}"
            denominator = f"repeat_sales_real_sample_homes_{period['columns']}"
            values = ward["twice"][span].get("all") or []
            assert columns[name]["denominator"] == denominator
            assert "cpi" in columns[name]["sourceIds"] and "cpi" in columns[denominator]["sourceIds"]
            assert row[name] == (str(values[3]) if len(values) == 4 else "")
            assert row[denominator] == (str(values[1]) if len(values) == 4 else "0")
    page.evaluate("delete facts.repeatCpiPublication; sources()")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download the CSV data dictionary (JSON)").click()
    fallback = json.loads(downloaded.value.path().read_text(encoding="utf-8"))
    assert "publicationDate" not in fallback["sources"]["cpi"]
    panel = page.locator("details", has=page.locator("summary", has_text="Home prices"))
    panel.locator("summary").click()
    expect(panel.locator(".cap", has_text="ONS monthly CPI release published")).to_have_count(0)


@pytest.mark.parametrize("route", ["#/sources", "#/sefton/sources"])
def test_station_labels_follow_latest_usage_year(visit, route):  # noqa: F811
    page = visit(route)
    page.evaluate("""() => {
        facts.city.stationYears.push(["2026/27", 100]);
        sources();
    }""")
    assert "2026/27" in page.evaluate("MEASURES.rail.source")
    period = "April 2026 to March 2027"
    assert period in page.evaluate("MEASURES.stations.source")
    expect(page.locator("main")).to_contain_text("recorded entries or exits in 2026/27")
    expect(page.locator("tr").filter(has_text="Estimates of station usage")).to_contain_text(period)
    with page.expect_download() as got:
        page.locator(".csv-metadata").click()
    files = json.loads(got.value.path().read_text(encoding="utf-8"))["files"]
    for file in files:
        column = next(c for c in file["columns"] if c["name"] == "median_metres_to_train_station_straight_line")
        assert column["period"] == period
