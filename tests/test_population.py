"""Mid-2025 Nomis NM_2014_1 on the ONS May 2026 ward geography."""

import csv
from types import SimpleNamespace

import fetch
import pytest
from test_data import data


@pytest.mark.parametrize("fault", [None, "absent", "wrong code", "duplicate", "total", "year"])
def test_ward_group_requires_complete_matching_estimates(tmp_path, monkeypatch, fault):
    place = SimpleNamespace(name="Sefton", code="E08000014", wards=2, areas=1)
    monkeypatch.setattr(fetch, "PLACES", {"sefton": place})
    shapes = {
        "wards.json": [{"LAD26CD": place.code, "WD26CD": code} for code in ("A", "B")],
        "lsoa_wgs84.json": [{"LSOA21NM": "Sefton 001A", "LSOA21CD": "L"}],
    }
    monkeypatch.setattr(fetch, "shapes", shapes.__getitem__)
    group = {
        None: "A,2025,7\nB,2025,5",
        "absent": "",
        "wrong code": "A,2025,7\nC,2025,5",
        "duplicate": "A,2025,7\nA,2025,7\nB,2025,5",
        "total": "A,2025,6\nB,2025,5",
        "year": "A,2024,7\nB,2025,5",
    }[fault]

    def response(url, params):
        rows = {place.code: "E08000014,2025,12", "L": "L,2025,12", "E08000014TYPE183": group, "A,B": ""}
        return SimpleNamespace(text="GEOGRAPHY_CODE,DATE_NAME,OBS_VALUE\n" + rows[params["geography"]])

    monkeypatch.setattr(fetch, "get", response)
    path = tmp_path / "population.csv"
    path.write_text("prior")
    if fault:
        with pytest.raises(ValueError):
            fetch.population(path)
        assert path.read_text() == "prior"
    else:
        fetch.population(path)
        with path.open() as source:
            assert {r["code"]: int(r["people"]) for r in csv.DictReader(source)} == {place.code: 12, "A": 7, "B": 5, "L": 12}


def test_ward_estimates_match_output_area_totals():
    # Independent sums of Nomis all-age counts joined through OA21_WD26_LAD26_EW_LU.
    expected = {
        "E05015277": 5593,
        "E05015278": 5364,
        "E05015279": 13653,
        "E05015280": 6221,
        "E05015281": 13608,
        "E05015282": 5992,
        "E05015283": 10860,
        "E05015284": 5021,
        "E05015285": 10779,
        "E05015286": 12022,
        "E05015287": 6813,
        "E05015288": 10986,
        "E05015289": 10806,
        "E05015290": 6538,
        "E05015291": 5926,
        "E05015292": 12151,
        "E05015293": 6839,
        "E05015294": 6305,
        "E05015295": 12465,
        "E05015296": 7039,
        "E05015297": 7324,
        "E05015298": 6820,
        "E05015299": 5466,
        "E05015300": 5982,
        "E05015301": 5450,
        "E05015302": 6751,
        "E05015303": 3574,
        "E05015304": 11686,
        "E05015305": 5888,
        "E05015306": 5819,
        "E05015307": 6033,
        "E05015308": 22257,
        "E05015309": 4771,
        "E05015310": 7202,
        "E05015311": 6005,
        "E05015312": 5624,
        "E05015313": 12458,
        "E05015314": 17577,
        "E05015315": 5589,
        "E05015316": 7695,
        "E05015317": 5501,
        "E05015318": 6194,
        "E05015319": 8501,
        "E05015320": 7035,
        "E05015321": 5312,
        "E05015322": 14311,
        "E05015323": 14575,
        "E05015324": 6024,
        "E05015325": 5567,
        "E05015326": 5581,
        "E05015327": 8227,
        "E05015328": 6680,
        "E05015329": 7780,
        "E05015330": 8832,
        "E05015331": 12435,
        "E05015332": 943,
        "E05015333": 3735,
        "E05015334": 5473,
        "E05015335": 5955,
        "E05015336": 5843,
        "E05015337": 6312,
        "E05015338": 5452,
        "E05015339": 5201,
        "E05015340": 11494,
        "E05016325": 12900,
        "E05016326": 12761,
        "E05016327": 14126,
        "E05016328": 12107,
        "E05016329": 14044,
        "E05016330": 15199,
        "E05016331": 12623,
        "E05016332": 14680,
        "E05016333": 12608,
        "E05016334": 12966,
        "E05016335": 11469,
        "E05016336": 11991,
        "E05016337": 13830,
        "E05016338": 13020,
        "E05016339": 13214,
        "E05016340": 12547,
        "E05016341": 12122,
        "E05016342": 12383,
        "E05016343": 12686,
        "E05016344": 14749,
        "E05016345": 12906,
        "E05016346": 12652,
    }
    for prefix, total in [("", 507915), ("sefton/", 287583)]:
        core, facts, about = (data(prefix + key) for key in ("core", "facts", "about"))
        assert facts["city"]["residentsYear"] == 2025
        assert sum(a["residents"] for a in facts["areas"]) == facts["city"]["residents"] == total
        for item, ward, summary in zip(core["wards"], facts["wards"], about["wards"], strict=True):
            count = expected.pop(item["c"])
            assert ward["residents"] == count
            assert summary["rate"] == int(1000 * ward["crimes"] / count + 0.5)
    assert not expected
