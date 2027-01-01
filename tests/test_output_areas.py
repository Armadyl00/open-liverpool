"""A missing Ofcom row cannot change Census or housing geography."""

import csv
import io
import zipfile
from types import SimpleNamespace

import build
import facts
import fetch
import pytest


@pytest.fixture
def lookup(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "oa_wards.csv").write_text("oa,ward\n1,W1\n2,W2\n3,W1\n4,W2\n")
    (tmp_path / "oa_lsoa.csv").write_text("oa,lsoa,lad\n1,A,L\n2,A,L\n3,B,L\n4,B,L\n")
    return tmp_path


@pytest.mark.parametrize("fault", ["missing", "duplicate"])
def test_independent_geography(lookup, monkeypatch, fault):
    households = {str(i): {"Total: All households": n} for i, n in enumerate([60, 40, 100, 100], 1)}
    monkeypatch.setattr(build, "census", lambda *_: households)
    periods = [k for era in build.ERAS for k in era] + ["bp_2000_2008", *(f"bp_{y}" for y in range(2009, 2027))]
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=["ecode", "band", *periods, "bp_unkw", "all_properties"], restval=0)
    writer.writeheader()
    writer.writerow(dict(ecode="A", band="All", bp_pre_1900=100, all_properties=100))
    writer.writerow(dict(ecode="B", band="All", bp_2000_2008=200, all_properties=200))
    writer.writerow(dict(ecode=build.CITY, band="All", bp_pre_1900=100, bp_2000_2008=200, all_properties=300))
    with zipfile.ZipFile(lookup / "built.zip", "w") as z:
        z.writestr("CTSOP4_1_2026_03_31.csv", table.getvalue())
    city = SimpleNamespace(index={"A": 0, "B": 1}, wards=[{"c": "W1"}, {"c": "W2"}], out={"wards": [{}, {}], "city": {}})
    rows = ["1,A,60,60,0,0", "2,A,40,10,0,0", "3,B,100,0,0,0", "4,B,100,0,0,0"]
    rows = rows[1:] if fault == "missing" else rows + [rows[1]]
    (lookup / "broadband.csv").write_text(
        "output_area,lsoa,homes,gigabit,under_30,under_10\nEngland,,300,70,,\n" + "\n".join(rows)
    )
    assert build.main_wards() == {"A": "W1", "B": "W1"}
    facts.ward_areas(city)
    facts.ward_house_ages(city)
    assert [w["areas"] for w in city.out["wards"]] == [[[0, 1], [1, 1]]] * 2
    assert [round(w["old"]) for w in city.out["wards"]] == [38, 29]
    with pytest.raises(ValueError, match="Ofcom"):
        facts.broadband(city)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "invalid", "total", None])
def test_ofcom_archive(lookup, monkeypatch, fault):
    monkeypatch.setattr(fetch, "CODES", ["L"])
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(
            "fixed_coverage_UK_and_nations_r1.csv",
            "Location,Premise type,Rurality,Speed,Premises\n"
            "England,Residential,Total,Premise Base,300\n"
            "England,Residential,Total,Gigabit capable,70\n",
        )
        head = (
            "All Premises,Number of premises with Gigabit availability,"
            "Number of premises unable to receive 30Mbit/s,Number of premises unable to receive 10Mbit/s\n"
        )
        rows = ["1,60,60,0,0", "2,40,10,2,1", "3,100,0,0,0", "4,0,0,0,0"]
        if fault == "missing":
            rows.pop()
        if fault == "duplicate":
            rows.append(rows[1])
        if fault == "invalid":
            rows[1] = "2,40,10,2,3"
        z.writestr("fixed_oa_res_coverage_r1.csv", "output_area," + head + "\n".join(rows))
        z.writestr("fixed_laua_res_coverage_r1.csv", "laua," + head + ("L,201,70,2,1" if fault == "total" else "L,200,70,2,1"))
    monkeypatch.setattr(fetch, "get", lambda *_: SimpleNamespace(content=stream.getvalue()))
    path = lookup / "broadband.csv"
    path.write_text("prior data")
    if fault:
        with pytest.raises(ValueError, match="Ofcom"):
            fetch.broadband(path)
        assert path.read_text() == "prior data"
    else:
        fetch.broadband(path)
        with path.open() as f:
            assert list(csv.DictReader(f))[-1]["homes"] == "0"


@pytest.mark.parametrize("bad", ["1,A,L", "5,B,L", "4,,L"])
def test_invalid_ons_lookup(lookup, bad):
    import output_areas

    path = lookup / "oa_lsoa.csv"
    path.write_text(path.read_text().replace("4,B,L", bad))
    with pytest.raises(ValueError, match="ONS"):
        output_areas.geography(lookup)


def test_ons_page_overlap(monkeypatch):
    feature = {"attributes": {"OA21CD": "oa1", "LSOA21CD": "A"}}
    monkeypatch.setattr(fetch, "get", lambda *args, **kwargs: SimpleNamespace(json=lambda: {"features": [feature, feature]}))
    with pytest.raises(ValueError, match="Duplicate"):
        fetch.output_areas()


def test_borough_residential_totals():
    """Ofcom July 2026 fixed_laua_res_coverage_r1, residential only."""
    from test_data import data

    for prefix, (homes, giga, slow, very_slow) in {
        "": (219647, 203163, 5429, 208),
        "sefton/": (133249, 117616, 470, 39),
    }.items():
        facts = data(prefix + "facts")
        assert facts["city"]["giga"] == round(100 * giga / homes, 1)
        assert facts["city"]["online"] == [homes, slow, very_slow]
        for key in ("areas", "wards"):
            assert [sum(row["online"][i] for row in facts[key]) for i in range(3)] == [homes, slow, very_slow]
