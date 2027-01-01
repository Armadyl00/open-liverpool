"""Exact transaction-month CPI evidence from official ONS and complete HMLR source snapshots."""

import hashlib
import json

from test_data import ROOT, data


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_repeat_cpi_source_snapshot():
    receipt = json.loads((ROOT / "tests/repeat-cpi-source-audit.json").read_text())
    sales_receipt = json.loads((ROOT / "tests/sales-source-audit.json").read_text())
    assert receipt["source"]["series"] == "D7BT"
    assert receipt["source"]["required_months"] == 105
    assert receipt["sales_source"]["publication_date"] == sales_receipt["publication_date"]
    assert receipt["sales_source"]["sha256"] == sales_receipt["sales.csv"]["sha256"]
    # Both official sources are independently pinned. This test always runs with committed data.
    for prefix, council in (("", "Liverpool"), ("sefton/", "Sefton")):
        core, facts = data(prefix + "core"), data(prefix + "facts")
        expected = receipt["boroughs"][council]
        assert facts["salesPublication"] == receipt["sales_source"]["publication_date"]
        assert facts["repeatCpiPublication"] == receipt["source"]["publication_date"]
        records = {"city": facts["city"]["twice"]} | {
            ward["c"]: more["twice"] for ward, more in zip(core["wards"], facts["wards"], strict=True)
        }
        assert len(records) == expected["geographies"]
        assert all(len(v) == 4 for record in records.values() for span in record.values() for v in span.values())
        assert sum(len(span) for record in records.values() for span in record.values()) == expected["groups"]
        assert digest(records) == expected["real_sha256"]
        nominal = {
            code: {span: {kind: v[:3] for kind, v in entries.items()} for span, entries in record.items()}
            for code, record in records.items()
        }
        assert digest(nominal) == expected["nominal_sha256"]
        assert records["city"] == expected["borough"]
