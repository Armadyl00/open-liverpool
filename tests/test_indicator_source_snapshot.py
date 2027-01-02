"""Independent DfE school attainment recount from the pinned official 2025/26 releases."""

import json

import pytest
from test_data import ROOT, data


@pytest.mark.parametrize(
    ("prefix", "borough", "code", "ks2_count", "ks4_count"),
    [("", "Liverpool", "E08000012", 112, 33), ("sefton/", "Sefton", "E08000014", 73, 22)],
)
def test_attainment_source_snapshot(prefix, borough, code, ks2_count, ks4_count):
    receipt = json.loads((ROOT / "tests/indicators-attainment-source-audit.json").read_text())
    manifest = json.loads((ROOT / "pipeline/indicator-sources.json").read_text())
    for measure, filename, field, denominator in (
        ("ks2", "ks2.zip", "PTRWM_EXP", "TELIG"),
        ("ks4", "ks4.csv.gz", "attainment8_average", "pupil_count"),
    ):
        source = receipt["source"][measure]
        assert source["period"] == "2025/26"
        assert source["sha256"] == manifest[filename]["sha256"]
        assert source["url"] == manifest[filename]["url"]
        assert source["measure"] == field
        assert source["denominator"] == denominator

    indicators = data(prefix + "indicators")["schools"]
    facts = data(prefix + "facts")
    register = {s["urn"] for s in facts["schools"] + facts["otherSchools"]}
    assert set(indicators) == register
    for measure, count, denominator in (("ks2", ks2_count, "eligible"), ("ks4", ks4_count, "pupils")):
        expected = receipt["boroughs"][borough][measure]
        assert len(expected) == count
        assert set(expected) <= register
        assert all(type(row[denominator]) is int and row[denominator] > 0 for row in expected.values())
        if measure == "ks4":
            assert all(row["la"] == code and row["version"] == "Provisional" for row in expected.values())
        observed = {urn: values[measure] for urn, values in indicators.items() if measure in values}
        assert observed == {urn: float(row["mean"].rstrip("%")) for urn, row in expected.items()}
