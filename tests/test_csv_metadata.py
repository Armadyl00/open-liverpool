"""Verify the companion dictionary through the same download controls as the CSV files."""

import csv
import json
import re

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_data import data
from test_pages import web, web_dir  # noqa: F401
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
    assert metadata["schemaVersion"] == 2
    assert metadata["runtimeRelease"] is None  # raw HTTP, disk and single-file source builds
    assert metadata["renamedColumns"] == {
        "shared_or_student_homes_pct_2021": "other_households_without_dependent_children_pct_2021",
        "takeaways_2026": "takeaways",
    }
    assert not re.search(r"\b(?:L|PR)\d{1,2}\s?\d[A-Z]{2}\b", text)
    sources = metadata["sources"]
    for selector, file, count in zip([".csv", ".csv-wards"], metadata["files"], counts, strict=True):
        with page.expect_download() as got:
            page.locator(selector).click()
        assert file["filename"] == got.value.suggested_filename
        payload = got.value.path().read_bytes()
        assert b"\r\n" in payload and payload.endswith(b"\r\n")
        assert payload.count(b"\n") == payload.count(b"\r\n")
        rows = list(csv.DictReader(payload.decode("utf-8").splitlines()))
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
        assert "shared_or_student_homes_pct_2021" not in columns
        assert "takeaways_2026" not in columns
        assert columns["other_households_without_dependent_children_pct_2021"]["definition"].endswith(
            "not a count of student homes or HMOs"
        )
        assert columns["takeaways"]["period"] is None
        assert columns["takeaways_extract_date"]["sourceIds"] == ["food"]
        assert columns["takeaways_extract_date"]["unit"] == "date (ISO 8601)"
        assert columns["census_private_landlord_or_agency_2021"]["denominator"] == "census_tenure_households_2021"
        assert columns["census_no_car_2021"]["denominator"] == "census_cars_base_2021"
        prefix = "sefton/" if suffix else ""
        level = "areas" if selector == ".csv" else "wards"
        published = data(prefix + "facts")
        source_rows = published[level]
        for row, actual in zip(rows, source_rows, strict=True):
            assert row["takeaways"] == str(actual["take"])
            assert row["takeaways_extract_date"] == published["city"]["foodDate"]
            assert row["other_households_without_dependent_children_pct_2021"] == str(actual["living"][2])
            for name, key in {
                "census_no_car_2021": "noCar",
                "census_owned_2021": "owned",
                "census_social_2021": "social",
                "census_private_landlord_or_agency_2021": "landlord",
            }.items():
                assert row[name] == str(actual["census"][key])
            if selector == ".csv":
                for sex in ("male", "female"):
                    values = actual["life"][sex]
                    flag = row[f"life_expectancy_{sex}_imputed_age_groups_2019_2023"]
                    status = row[f"life_expectancy_{sex}_status_2019_2023"]
                    assert flag == (str(values[3]) if values and len(values) > 3 else "")
                    assert status == ("Available" if values else "Unavailable")
            else:
                coverage = actual["ageCoverage"]
                value = row["estimated_built_before_1900_pct_2026"]
                if actual["old"] is None:
                    assert value == ("Suppressed" if coverage["pre1900Suppressed"] else "")
                else:
                    assert float(value) == pytest.approx(actual["old"])
                assert float(row["estimated_built_known_age_homes_2026"]) == pytest.approx(coverage["known"])
                unknown = row["estimated_built_unknown_age_homes_2026"]
                if coverage["unknownSuppressed"] and not coverage["unknown"]:
                    assert unknown == "Suppressed"
                else:
                    assert float(unknown) == pytest.approx(coverage["unknown"])
                for name, key in {
                    "estimated_built_age_suppression_2026": "suppressed",
                    "estimated_built_before_1900_suppression_2026": "pre1900Suppressed",
                    "estimated_built_unknown_age_suppression_2026": "unknownSuppressed",
                }.items():
                    assert row[name] == str(coverage[key]).lower()
        if selector == ".csv":
            assert not any(name.startswith("estimated_built_") for name in columns)
        else:
            assert not any(name.startswith("life_expectancy_") for name in columns)
            assert columns["estimated_built_before_1900_pct_2026"]["denominator"] == "estimated_built_known_age_homes_2026"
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
def test_takeaway_date_follows_snapshot_without_renaming_header(visit, route):  # noqa: F811
    page = visit(route)
    for day in ("2027-01-01", "2027-02-03"):
        page.evaluate("(day) => {facts.city.foodDate = day}", day)
        with page.expect_download() as got:
            page.locator(".csv").click()
        rows = list(csv.DictReader(got.value.path().read_text(encoding="utf-8").splitlines()))
        assert "takeaways" in rows[0] and "takeaways_2026" not in rows[0]
        assert {row["takeaways_extract_date"] for row in rows} == {day}
        with page.expect_download() as got:
            page.locator(".csv-metadata").click()
        metadata = json.loads(got.value.path().read_text(encoding="utf-8"))
        assert metadata["sources"]["food"]["extractDate"] == day


def test_life_missingness_not_zero_and_export_scope(visit):  # noqa: F811
    page = visit("#/sources")
    page.evaluate("""() => {
        facts.areas[0].life.male = null;
        facts.areas[0].life.female = facts.areas[0].life.female.slice(0, 3);
    }""")
    with page.expect_download() as got:
        page.locator(".csv").click()
    first = next(csv.DictReader(got.value.path().read_text(encoding="utf-8").splitlines()))
    assert first["life_expectancy_male_years_2019_2023"] == ""
    assert first["life_expectancy_male_imputed_age_groups_2019_2023"] == ""
    assert first["life_expectancy_male_status_2019_2023"] == "Unavailable"
    assert first["life_expectancy_female_years_2019_2023"] != ""
    assert first["life_expectancy_female_imputed_age_groups_2019_2023"] == ""
    assert first["life_expectancy_female_status_2019_2023"] == "Available"


def test_hosted_dictionary_reports_runtime_release_only_when_known(web, web_dir, browser):  # noqa: F811
    page = browser.new_page(accept_downloads=True)
    try:
        page.goto(web + "sources/")
        release = page.evaluate("document.documentElement.dataset.release ?? null")
        if (web_dir / "releases").is_dir():
            (actual,) = (web_dir / "releases").iterdir()
            assert release == actual.name
        else:
            assert release is None
        for stamp, expected in [(release, release), ("a" * 64, "a" * 64), ("invalid", None)]:
            if stamp is not None:
                page.evaluate("(stamp) => document.documentElement.dataset.release = stamp", stamp)
            with page.expect_download() as got:
                page.locator(".csv-metadata").click()
            metadata = json.loads(got.value.path().read_text(encoding="utf-8"))
            assert metadata["runtimeRelease"] == expected
            assert metadata["schemaVersion"] == 2
            assert metadata["sources"]["food"]["extractDate"] == "2027-01-01"
    finally:
        page.close()
