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
    assert differences(old, metrics(core, facts)) == {}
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
