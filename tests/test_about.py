"""Checks on the summaries written by pipeline/about.py."""

import sys

from test_data import ROOT, core, data, facts

sys.path.insert(0, str(ROOT / "pipeline"))
import about as step  # noqa: E402

about = data("about")
wards = core["wards"]


def test_summaries_match_the_figures():
    """Fails when facts.js or core.js was rebuilt without running about.py again."""
    assert about["wards"] == [step.about(w, more, core, facts) for w, more in zip(wards, facts["wards"])]


def test_crime_rate_is_worked_out_from_residents():
    toxteth = next(i for i, w in enumerate(wards) if w["n"] == "Toxteth")
    assert about["wards"][toxteth]["rate"] == int(1000 * facts["wards"][toxteth]["crimes"] / wards[toxteth]["v"][0] + 0.5)
    assert about["city"] == int(1000 * facts["city"]["crimes"] / 486088 + 0.5)
    assert "visitors" in about["wards"][11]["say"][-1] and wards[11]["n"] == "City Centre North"


def test_every_ward_that_carries_a_split_name_is_included():
    for name in (x for x in about["names"] if "wards" in x):
        carry = {i for i, w in enumerate(wards) if name["n"].removeprefix("Liverpool ").lower() in w["n"].lower()}
        assert carry == set(name["wards"]), name["n"]


def test_no_summary_gives_a_verdict():
    said = " ".join(line for x in about["wards"] + about["names"] for line in x["say"]).lower()
    assert not any(word in said for word in ("rough", "safe", "dangerous", "nice"))
