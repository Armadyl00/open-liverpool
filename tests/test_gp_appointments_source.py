"""Independent source receipt for the exact NHS practice directory and appointment snapshot."""

import hashlib
import json
from pathlib import Path

from test_data import data

ROOT = Path(__file__).resolve().parent.parent


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_gp_appointment_source_snapshot():
    receipt = json.loads((ROOT / "tests/gp-appointments-source-audit.json").read_text())
    assert receipt["periods"] == {
        "appointments": "2026-10",
        "publication": "2026-11-26",
        "workforce": "2026-11-30",
        "patients": "2026-12-01",
    }
    seen = set()
    for prefix, borough in (("", "Liverpool"), ("sefton/", "Sefton")):
        directory = data(prefix + "facts")["gps"]
        appointments = data(prefix + "gpappointments")
        expected = receipt["boroughs"][borough]
        assert appointments["month"] == receipt["periods"]["appointments"]
        assert appointments["source"] == receipt["sources"]["gp-oct26.xlsx"]["url"]
        assert appointments["sha256"] == receipt["sources"]["gp-oct26.xlsx"]["sha256"]
        rows = appointments["practices"]
        codes = {g["ods"] for g in directory}
        assert len(codes) == len(directory) == expected["practices"]
        assert not seen.intersection(codes)
        seen.update(codes)
        assert codes == set(rows)
        identities = sorted([[g["ods"], g["p"], g["patients"], g["gps"], g["each"]] for g in directory])
        assert digest(identities) == expected["directory_tuple_sha256"]
        assert digest([{k: v for k, v in g.items() if k != "ods"} for g in directory]) == expected["old_directory_sha256"]
        assert digest(rows) == expected["appointment_rows_sha256"]
        for cohort in ("all", "urgent", "nonurgent"):
            assert [sum(row[cohort][i] for row in rows.values()) for i in range(8)] == expected["counts"][cohort]
    assert len(seen) == 123
