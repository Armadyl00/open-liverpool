import pytest
from snapshot import differences, metrics


def sample():
    core = {"areas": [{"c": "A"}, {"c": "B"}], "wards": [{"c": "W"}]}
    facts = {"areas": [{"n": None}, {"n": 0}], "wards": [{"ages": {"old": 10}}], "city": {"count": 1}}
    return core, facts


def test_align_by_code():
    core, facts = sample()
    old = metrics(core, facts)
    core["areas"].reverse()
    facts["areas"].reverse()
    assert differences(old, metrics(core, facts))["position.areas"]["changed"] == ["A", "B"]
    old = metrics(core, facts)
    facts["areas"][1].pop("n")
    facts["wards"][0]["ages"] = {}
    facts["city"]["count"] = 0
    changes = differences(old, metrics(core, facts))
    assert set(changes) == {"facts.areas.n", "facts.wards.ages", "facts.city.count"}
    assert changes["facts.areas.n"]["removed"] == ["A"]
    facts["areas"][1]["n"] = 0
    assert differences(old, metrics(core, facts))["facts.areas.n"]["changed"] == ["A"]


def test_incomplete_or_duplicate_geography():
    core, facts = sample()
    core["areas"][1]["c"] = "A"
    with pytest.raises(ValueError, match="Duplicate"):
        metrics(core, facts)
    facts["areas"].pop()
    with pytest.raises(ValueError):
        metrics(core, facts)


def test_audit_rejects_unreviewed_values_and_missing_evidence():
    from snapshot import verify

    core, facts = sample()
    old = metrics(core, facts)
    facts["city"]["count"] = 2
    approved = differences(old, metrics(core, facts))
    facts["city"]["count"] = 3
    with pytest.raises(ValueError, match="Unexpected"):
        verify({"changes": approved}, differences(old, metrics(core, facts)))
    with pytest.raises(ValueError, match="source"):
        verify({"changes": approved}, approved)


def test_audit_rejects_skipped_tests(monkeypatch):
    import snapshot

    def skip(args, check):
        report = next(arg.split("=", 1)[1] for arg in args if arg.startswith("--junitxml="))
        snapshot.Path(report).write_text("<testsuite><testcase><skipped/></testcase></testsuite>")

    monkeypatch.setattr(snapshot.subprocess, "run", skip)
    evidence = {"changes": {}, "source": "ONS", "vintage": "2021", "sha256": "a" * 64, "tests": ["tests/test_data.py::test_x"]}
    with pytest.raises(ValueError, match="no skips"):
        snapshot.verify(evidence, {})


@pytest.mark.parametrize("level", ["areas", "wards"])
def test_positional_references(level):
    from snapshot import references

    core, facts = sample()
    core["wards"].append({"c": "X"})
    facts["wards"].append({})
    for i, row in enumerate(core["areas"]):
        row["w"] = i
    search = {"postcodes": "P:0 Q:1:0", "streets": [["Road", [0, 1]]]}
    before = references(core, search)
    old = metrics(core, facts)
    core[level].reverse()
    facts[level].reverse()
    assert f"position.{level}" in differences(old, metrics(core, facts))
    assert references(core, search) != before
    if level == "areas":
        search = {"postcodes": "P:1 Q:0:0", "streets": [["Road", [1, 0]]]}
    else:
        for row in core["areas"]:
            row["w"] = 1 - row["w"]
        search["postcodes"] = "P:0 Q:1:1"
    assert references(core, search) == before


def test_boolean_is_not_a_numeric_count():
    key = ("facts.areas.count", "A")
    assert differences({key: [0]}, {key: [False]})


def test_school_snapshot_by_urn():
    core, facts = sample()
    facts["schools"] = [{"urn": "A", "eligible": 0}, {"urn": "B", "eligible": 5}]
    old = metrics(core, facts)
    facts["schools"].reverse()
    assert differences(old, metrics(core, facts)) == {}
    facts["schools"][1].pop("eligible")
    assert differences(old, metrics(core, facts))["facts.schools"]["changed"] == ["A"]
    facts["schools"].append({"urn": "A"})
    with pytest.raises(ValueError, match="Duplicate school"):
        metrics(core, facts)


def test_food_snapshot_binds_visible_ids_and_postcode_locations():
    from snapshot import food_metrics

    source = {
        "date": "2027-01-01",
        "locationVersion": 1,
        "places": [["A", 5, "", 1], ["B", 3, "", 2]],
        "locations": {"1": [1, 2]},
        "postcodeLocations": {"L11AA": [3, 4]},
    }
    old = food_metrics(source, [[1, 100000, 2, 1]])
    source["places"].reverse()
    assert not differences(old, food_metrics(source, [[1, 100000, 2, 1]]))
    source["places"][0][1] = 4
    source["locations"]["1"][0] = 9
    source["postcodeLocations"]["L11AA"][0] = 0
    changed = differences(old, food_metrics(source, [[1, 100000, 3, 1]]))
    assert set(changed) == {"food.places", "food.locations", "food.postcodeLocations", "onstreet.food"}
    assert changed["food.places"]["changed"] == ["2"]
    source["locations"]["10"] = [0, 1]
    with pytest.raises(ValueError, match="without public food record"):
        food_metrics(source, [])


def test_gp_appointments_asset_binds_added_changed_removed():
    from snapshot import gp_asset_metrics

    missing, old, new = map(gp_asset_metrics, (None, b"old", b"new"))
    assert differences(missing, old)["gpappointments.asset"]["added"] == ["city"]
    assert differences(old, new)["gpappointments.asset"]["changed"] == ["city"]
    assert differences(old, missing)["gpappointments.asset"]["removed"] == ["city"]
    assert differences(old, old) == {}
