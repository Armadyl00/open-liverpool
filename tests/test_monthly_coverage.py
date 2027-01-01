"""A complete force or combined month does not guarantee both boroughs are present."""

import json

import periods
import pytest
import updates


def test_borough_sales(tmp_path):
    months = periods.year_to("2026-12")
    raw = tmp_path / "raw"
    raw.mkdir()
    sales = raw / "sales.csv"
    sales.write_text(
        "date,council\n"
        + "".join(f"{m}-01,Liverpool\n" * 600 + f"{m}-01,Sefton\n" * (0 if m == months[-1] else 300) for m in months)
    )
    assert updates.thin({m: 600 if m == months[-1] else 900 for m in months}, months) == []
    assert updates.missing_months(raw, "sales.csv", months) == ["sales.csv: no records for Sefton (E08000014) in 2026-12"]
    with sales.open("a") as f:
        f.write("2026-12-01,Sefton\n")
    assert updates.missing_months(raw, "sales.csv", months) == [
        "sales.csv: only 1 records for Sefton (E08000014) in 2026-12, against a usual 300"
    ]
    with sales.open("a") as f:
        f.write("2026-12-01,Sefton\n" * 299)
    assert updates.missing_months(raw, "sales.csv", months) == []


def test_history():
    months = updates.sales_months("2026-09")
    assert len(months) == 201
    assert months[:1] == ["2005-01"] and months[-1] == "2026-09"
    assert "2008-01" not in months and "2013-01" in months
    assert "2027-01" in updates.sales_months("2027-01")


def test_crime_and_stops(tmp_path):
    codes = ["E08000012", "E08000014"]
    features = []
    for i, (code, name) in enumerate(zip(codes, ["Liverpool", "Sefton"], strict=True)):
        features.append(
            dict(
                properties=dict(LSOA21CD=f"A{i}", LSOA21NM=name + " 001A", LAD26CD=code),
                geometry=dict(type="Polygon", coordinates=[[[i, 0], [i + 1, 0], [i + 1, 1], [i, 1], [i, 0]]]),
            )
        )
    for file in ("wards.json", "lsoa_wgs84.json"):
        (tmp_path / file).write_text(json.dumps(dict(features=features)))
    months = periods.police_months("2026-10")
    crime = tmp_path / "crime.csv"
    crime.write_text(
        "month,lsoa\n" + "".join(f"{m},A0\n{m},outside\n" for m in months) + "".join(f"{m},A1\n" for m in months[1:])
    )
    assert updates.missing_months(tmp_path, "crime.csv", months) == ["crime.csv: no records for Sefton (E08000014) in 2023-11"]
    stops = tmp_path / "stops.csv"
    stops.write_text("month,longitude,latitude\n2026-10,0.5,0.5\n2026-10,9,9\n2026-10,,\n")
    assert updates.missing_months(tmp_path, "stops.csv", months[-1:]) == [
        "stops.csv: no records for Sefton (E08000014) in 2026-10"
    ]
    with stops.open("a") as f:
        f.write("2026-10,1.5,0.5\n")
    assert not updates.missing_months(tmp_path, "stops.csv", months[-1:])


def test_no_inferred_zero(tmp_path):
    (tmp_path / "sales.csv").write_text("date,council\n2026-09-01,Liverpool\n")
    evidence = {("sales.csv", "E08000014", "2026-09"): "Confirmed zero in source return"}
    assert not updates.missing_months(tmp_path, "sales.csv", ["2026-09"], evidence)
    assert len(updates.missing_months(tmp_path, "sales.csv", ["2026-10"], evidence)) == 2
    (tmp_path / "sales.csv").write_text("date,council\n2026-09-01,\n")
    with pytest.raises(ValueError, match="council"):
        updates.missing_months(tmp_path, "sales.csv", ["2026-09"])


@pytest.mark.parametrize("missing,partial", [("2014-01", 0), ("2026-09", 0), ("2026-09", 1)])
def test_staged_refresh_stops_before_publish(tmp_path, monkeypatch, missing, partial):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "sales.csv").write_text(
        "date,council\n"
        + "".join(
            f"{m}-01,Liverpool\n" * 10 + f"{m}-01,Sefton\n" * (partial if m == missing else 10)
            for m in updates.sales_months("2026-09")
        )
    )
    check = updates.missing_months
    monkeypatch.setattr(
        updates, "missing_months", lambda raw, name, months: check(raw, name, months) if name == "sales.csv" else []
    )
    with pytest.raises(ValueError, match=f"Sefton .*{missing}"):
        updates.check_whole(dict(sales="2026-09", crimes="2026-10", stops="2026-10"), tmp_path)
