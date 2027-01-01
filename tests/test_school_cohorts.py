"""DfE January 2026 school census, May 2025 SCAP, December 2026 GIAS and DfT 2023–25."""

from test_data import data


def test_school_meals():
    for prefix, count, meals, pupils in [("", 142, 24391, 71163), ("sefton/", 92, 10268, 38704)]:
        f = data(prefix + "facts")
        schools = f["schools"]
        assert len(schools) == count
        assert sum(s["eligible"] for s in schools) == meals
        assert sum(s["pupils"] for s in schools) == pupils
        assert f["city"]["fsm"] == 100 * meals / pupils
        assert all(s["fsm"] == 100 * s["eligible"] / s["pupils"] for s in schools)
    by_urn = {s["urn"]: s for s in data("facts")["schools"]}
    assert [(by_urn[u]["eligible"], by_urn[u]["pupils"]) for u in ("104557", "141330")] == [(141, 276), (161, 245)]


def test_capacity_roll():
    schools = {s["urn"]: s for p in ("", "sefton/") for s in data(p + "facts")["schools"]}
    assert sum(s["capacity"] is not None for s in schools.values()) == 230
    for urn, places, roll in [
        ("104688", 1200, 986),
        ("132796", 420, 420),
        ("150202", 270, 237),
        ("104881", 315, 314),
        ("140975", 630, 634),
    ]:
        assert schools[urn]["capacity"] == [places, roll]


def test_near_school_totals():
    for prefix, total, near in [("", 3262, 527), ("sefton/", 1236, 155)]:
        city = data(prefix + "facts")["city"]
        assert (city["hurt"], city["hurtNearSchool"]) == (total, near)


def test_school_register_coverage():
    f = data("facts")
    assert (f["city"]["censusSchools"], f["city"]["censusEligible"], f["city"]["censusPupils"]) == (150, 25776, 74579)
    assert [sum(s["performance"][i] for s in f["schools"]) for i in (0, 1)] == [23135, 64332]
    missing = {"152032", "152406", "152623", "152871"}
    assert missing <= {s["urn"] for s in f["otherSchools"]}
    assert not missing.intersection(s["urn"] for s in f["schools"])
    assert {s["n"] for s in f["schools"] if s["capacity"] is None} == {
        "King's Leadership Academy Wavertree",
        "Childwall Church of England Primary School",
        "Archbishop Blanch CofE High School",
        "Kirkdale St Lawrence CofE VA Primary School",
    }


def test_invalid_capacity_preserves_extract(tmp_path):
    import io

    import fetch
    import pytest

    path = tmp_path / "school_capacity.csv"
    path.write_text("previous")
    header = "time_period,new_la_code,school_urn,geographic_level,school_places,pupils_on_roll_count,unfilled_places_count\n"
    row = "202425,E08000012,104688,School,1200,986,214\n"
    for rows, error in [(row, "coverage"), (row + row, "duplicate"), (row.replace("214", "513"), "Inconsistent")]:
        with pytest.raises(ValueError, match=error):
            fetch.school_extract(path, io.StringIO(header + rows), True)
        assert path.read_text() == "previous"
