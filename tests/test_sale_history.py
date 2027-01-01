"""Independent annual-sale cohort fixtures, including pooled median reversals."""

import csv
import json
from pathlib import Path

import pytest
from sale_history import add_types, digest, histories, staged


def sale(price, kind, year=2023, postcode="L10 1AA", category="A", month="01"):
    return {
        "price": str(price),
        "type": kind,
        "date": f"{year}-{month}-01",
        "postcode": postcode,
        "category": category,
        "council": "Liverpool",
    }


def test_annual_history_pooled_not_median_of_medians_and_types_partition():
    rows = [sale(100, "F"), sale(200, "F"), sale(300, "F"), sale(700, "D"), sale(800, "D"), sale(900, "D", postcode="")]
    rows += [sale(5000, "O"), sale(5000, "D", category="B"), sale(5000, "D", year=2024, month="10"), sale(5000, "D", year=2012)]
    rows += [sale(101, "T", year=2024, month="09"), sale(102, "T", year=2024, month="09")]
    city, areas, city_types, area_types = histories(rows, {"L101AA": 0}, 2, "2024-10-01", 2024)
    i = 2023 - 2013
    assert city[i] == [2023, 500, 6]
    assert areas[0][i] == [300, 5]
    assert city_types["D"][i] == [800, 3]
    assert area_types[0]["D"][i] == [750, 2]
    assert area_types[0]["F"][i] == [200, 3]
    assert area_types[0]["S"][i] == [None, 0]
    assert area_types[1]["F"][i] == [None, 0]
    assert area_types[0]["T"][i + 1] == [102, 2]  # same nearest-even rounding as existing headline
    for j, (_, _, count) in enumerate(city):
        assert sum(series[j][1] for series in city_types.values()) == count
    for j, (_, count) in enumerate(areas[0]):
        assert sum(series[j][1] for series in area_types[0].values()) == count


def test_type_augmentation_preserves_exact_headlines_and_rejects_drift():
    computed = histories([sale(100, "D")], {"L101AA": 0}, 1, "2024-01-01", 2023)
    city, areas, _, _ = computed
    original = {"years": city, "areas": [{"years": areas[0], "other": 9}], "other": 10}
    result = add_types(original, computed)
    assert result["years"] == original["years"] and result["other"] == 10
    assert result["areas"][0]["other"] == 9 and result["areas"][0]["years"] == areas[0]
    assert "yearTypes" not in original and "yearTypes" not in original["areas"][0]
    with pytest.raises(ValueError, match="differ"):
        add_types(original | {"years": [*city[:-1], [2023, 100, 2]]}, computed)
    with pytest.raises(ValueError, match="differ"):
        add_types(original | {"areas": [{"years": [*areas[0][:-1], [101, 1]]}]}, computed)


def test_staged_requires_provenance_and_both_boroughs_reconciliation(tmp_path, monkeypatch):
    import periods

    monkeypatch.setattr(periods, "SALES", ("2021-01-01", "2024-01-01"))
    monkeypatch.setattr(periods, "SALES_YEAR", 2023)
    raw, data, out = (tmp_path / p for p in ("raw", "data", "stage"))
    raw.mkdir()
    sales = raw / "sales.csv"
    row = sale(100, "D")
    with sales.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=row.keys())
        writer.writeheader()
        writer.writerow(row)
    sha = digest(sales)
    (raw / "manifest.json").write_text(
        json.dumps({"sales.csv": {"sha256": sha, "bytes": sales.stat().st_size, "fetched": "2026-12-01"}})
    )

    def write(path, name, value):
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(f'OL.data("{name}",{json.dumps(value)});\n')

    for borough, rows in ((Path(), [row]), (Path("sefton"), [])):
        city, areas, *_ = histories(rows, {"L101AA": 0}, 1, "2024-01-01", 2023)
        write(data / borough / "facts.js", "facts", {"years": city, "areas": [{"years": areas[0]}]})
        write(data / borough / "search.js", "search", {"postcodes": "L101AA:0"})
    with pytest.raises(ValueError, match="original released"):
        staged(raw, data, out, "0" * 64)
    assert not out.exists()
    path = data / "sefton/facts.js"
    original = path.read_bytes()
    path.write_text(path.read_text().replace("null, 0", "100, 1", 1))
    with pytest.raises(ValueError, match="differ"):
        staged(raw, data, out, sha)
    assert not out.exists()
    path.write_bytes(original)
    receipt = staged(raw, data, out, sha)
    assert receipt["source"]["sha256"] == sha and set(receipt["outputs"]) == {"facts.js", "sefton/facts.js"}
    assert "yearTypes" in (out / "facts.js").read_text()
    assert (out / "sefton/facts.js").read_text().startswith('OL.data("sefton/facts",')


@pytest.mark.parametrize("full_schema", [False, True])
def test_hpi_independent_borough_index_partial_and_missing_month(full_schema):
    from hpi_benchmark import benchmark

    rows = (
        [
            {"Area_Code": code, "Date": f"2013-{month:02d}-01", "Index": str(90 + month)}
            for code in ("E08000012", "E08000014")
            for month in range(1, 13)
        ]
        + [
            {"Area_Code": code, "Date": f"2014-{month:02d}-01", "Index": str(100 + month)}
            for code in ("E08000012", "E08000014")
            for month in range(1, 4)
        ]
        + [{"Area_Code": code, "Date": "2023-01-01", "Index": "100"} for code in ("E08000012", "E08000014")]
    )
    if full_schema:
        # The full official HPI file uses DD/MM/YYYY and AreaCode.
        rows = [
            {"AreaCode": row["Area_Code"], "Date": "/".join(reversed(row["Date"].split("-"))), "Index": row["Index"]}
            for row in rows
        ]
    assert benchmark(rows, "2014-02") == {code: [[2013, 96.5, 12], [2014, 101.5, 2]] for code in ("E08000012", "E08000014")}
    with pytest.raises(ValueError, match="Duplicate"):
        benchmark([*rows, rows[0]], "2014-02")
    with pytest.raises(ValueError, match="Incomplete"):
        benchmark(rows[1:], "2014-02")


@pytest.mark.parametrize("through", ["2012-06", "2013-00", "2013-13", "2013-1", "2013-01-01", "2013-01 ", ""])
def test_hpi_rejects_invalid_reporting_month(through):
    from hpi_benchmark import benchmark

    with pytest.raises(ValueError, match="YYYY-MM"):
        benchmark([], through)


def test_hpi_includes_first_valid_month():
    from hpi_benchmark import benchmark

    rows = [
        {"Area_Code": code, "Date": date, "Index": "100"}
        for code in ("E08000012", "E08000014")
        for date in ("2013-01-01", "2023-01-01")
    ]
    assert benchmark(rows, "2013-01") == {code: [[2013, 100.0, 1]] for code in ("E08000012", "E08000014")}


def test_hpi_requires_verified_january_2023_base_even_before_cutoff():
    from hpi_benchmark import benchmark

    rows = [
        {"Area_Code": code, "Date": date, "Index": "100"}
        for code in ("E08000012", "E08000014")
        for date in ("2013-01-01", "2023-01-01")
    ]
    with pytest.raises(ValueError, match="Missing January 2023 HPI"):
        benchmark(rows[:-1], "2013-01")
    with pytest.raises(ValueError, match="Invalid or duplicate January 2023 HPI"):
        benchmark([*rows[:-1], rows[-1] | {"Index": "99.9"}], "2013-01")
    with pytest.raises(ValueError, match="Invalid or duplicate January 2023 HPI"):
        benchmark([*rows, rows[-1]], "2013-01")
    with pytest.raises(ValueError, match="Invalid HPI monthly date"):
        benchmark([rows[0] | {"Date": "2013-01-02"}, *rows[1:]], "2013-01")
