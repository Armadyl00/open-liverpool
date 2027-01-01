"""Changes in GIAS should be detected even in the same school census year."""

import csv

import pytest
import updates
from test_data import data


def sample():
    return [
        {
            "URN": str(100000 + i),
            "council": council,
            "register_date": "2026-12-30",
            "CensusDate": "15-01-2026",
            "EstablishmentName": "Example",
            "Postcode": "L1 1AA",
            "Easting": "336101",
            "Northing": "394875",
            "PhaseOfEducation (name)": "Secondary",
            "EstablishmentTypeGroup (name)": "Academies",
            "SchoolCapacity": "600",
            "NumberOfPupils": "510",
            "PercentageFSM": "30",
            "LSOA (code)": "E01006608",
            "ReligiousCharacter (name)": "None",
            "OfficialSixthForm (name)": "No sixth form",
        }
        for i, council in enumerate(
            ("Liverpool", "Liverpool", "Sefton", "Knowsley", "Lancashire", "Halton", "St. Helens", "Wigan")
        )
    ]


def write(path, rows):
    with path.open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=rows[0])
        out.writeheader()
        out.writerows(rows)


def test_detect_roster_changes(monkeypatch):
    import school_register

    records = sample()
    digest = school_register.signature(records)
    monkeypatch.setattr(updates, "load", lambda name: {"city": {"schoolRegister": digest, "schoolDate": "2026-12-30"}})
    monkeypatch.setattr(updates.fetch, "schools", lambda path: write(path, records))

    def changed():
        before, after = updates.schools()
        return before != after

    records.reverse()
    for record in records:
        record["register_date"] = "2026-12-31"
    assert not changed()
    for record in records:
        record["register_date"] = "2026-12-29"
    with pytest.raises(ValueError, match="older"):
        changed()
    for record in records:
        record["register_date"] = "2026-12-30"
    for key, value in [
        ("Postcode", "L2 2BB"),
        ("Easting", "336102"),
        ("SchoolCapacity", "601"),
        ("PhaseOfEducation (name)", "Primary"),
        ("EstablishmentTypeGroup (name)", "Free Schools"),
        ("CensusDate", "15-01-2027"),
    ]:
        old = records[0][key]
        records[0][key] = value
        assert changed(), key
        records[0][key] = old
    records.append(records[0] | {"URN": "999999"})
    assert changed()
    records.pop()
    records.pop()
    assert changed()


def test_invalid_register():
    import school_register

    rows = sample()
    for bad in (
        [],
        rows[:-1],
        rows + [rows[0]],
        rows + [rows[0] | {"URN": ""}],
        rows + [rows[0] | {"URN": "900000", "register_date": "2026-12-31"}],
    ):
        with pytest.raises(ValueError):
            school_register.signature(bad)


def test_published_register():
    # Independently keyed all 743 open GIAS rows in the seven districts on 30 December 2026.
    for prefix in ("", "sefton/"):
        city = data(prefix + "facts")["city"]
        assert city["schoolDate"] == "2026-12-30"
        assert city["schoolRegister"] == "134582cf2f970c3e369f351588e85d791154a4bba5be71b5e56aa7faae9caf88"


@pytest.mark.parametrize("fail", [False, True])
def test_apply_rebuilds_schools(monkeypatch, tmp_path, fail):
    import json
    from pathlib import Path

    for directory in ("raw", "pipeline", "site/data", "site/js"):
        (tmp_path / directory).mkdir(parents=True)
    dates = tmp_path / "pipeline/periods.json"
    dates.write_text(json.dumps(updates.periods.NOW))
    (tmp_path / "site/js/dates.js").write_text("old")
    register = tmp_path / "raw/schools.csv"
    write(register, sample())
    before = register.read_bytes()
    steps = []

    def run(command, cwd, **kwargs):
        if command[0] == "git":
            return type("Done", (), {"stdout": b""})
        step = Path(command[1]).name
        path = cwd / "raw/schools.csv"
        if step == "fetch.py" and len(command) == 2:
            assert not path.exists()
            records = sample()
            records[0]["Postcode"] = "L2 2BB"
            write(path, records)
        if step in ("build.py", "facts.py"):
            assert "L2 2BB" in path.read_text()
            steps.append(step)
            if fail and step == "facts.py":
                raise RuntimeError("build failed")

    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(updates.periods, "FILE", dates)
    monkeypatch.setattr(updates.subprocess, "run", run)
    monkeypatch.setattr(updates, "check_whole", lambda *args: None)
    monkeypatch.setattr(updates, "latest_sales", lambda: updates.periods.NOW["sales"])
    # This school-only fixture has no sales cache; the separate revision tests cover its preflight.
    monkeypatch.setattr(updates.source_revisions, "sales_refresh_tags", lambda raw: None)
    monkeypatch.setattr(updates, "latest_claims", lambda: updates.periods.NOW["claims"])
    monkeypatch.setattr(updates, "latest_police", lambda stops=False: updates.periods.NOW["stops" if stops else "crimes"])
    monkeypatch.setattr(updates, "inflation", lambda sales: updates.periods.NOW["prices"])
    if fail:
        with pytest.raises(RuntimeError, match="build failed"):
            updates.apply()
        assert register.read_bytes() == before
    else:
        updates.apply()
        assert "L2 2BB" in register.read_text()
    assert steps == ["build.py", "facts.py"]


@pytest.mark.parametrize("has_census", [False, True])
def test_register_replaces_school_before_ofsted(monkeypatch, has_census):
    """A new URN at an existing site cannot inherit the predecessor's result."""
    from types import SimpleNamespace

    import facts

    old, current = sample()[:2]
    new = current | {"URN": "999999"}
    census = [{"urn": current["URN"], "eligible": "20", "pupils": "100", "pt_eligible": "20", "pt_pupils": "90"}]
    if has_census:
        census.append(census[0] | {"urn": new["URN"]})
    tables = {
        "school_census.csv": census,
        "school_capacity.csv": [],
        "schools.csv": [current, new],
        "ofsted.csv": [r | {"Ofsted phase": "Secondary"} for r in (old, current)],
    }
    monkeypatch.setattr(facts, "rows", lambda name: tables[name])
    monkeypatch.setattr(facts, "inspections", lambda city: {old["URN"]: {"d": "2023-01-01"}, current["URN"]: {"d": "2024-01-01"}})
    city = SimpleNamespace(out={"city": {}}, find=lambda code: (0, 0), index={}, to_map=lambda points: points)
    facts.schools(city)
    shown = {s["urn"]: s["ofsted"] for s in city.out["schools"] + city.out["otherSchools"]}
    assert shown == {current["URN"]: {"d": "2024-01-01"}, new["URN"]: None}
    assert city.out["city"]["schoolPupils"] == (200 if has_census else 100)
