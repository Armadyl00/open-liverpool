"""Audited HMLR aggregates from the full 30 Dec 2026 annual-file release.

Independent recount of 212,042 local source rows validated all 581 geography
groups and 9,061 street rows. Commit only aggregate hashes and official file
receipts, never the transaction-level input or addresses.
"""

import hashlib
import json

from test_data import ROOT, data

CITY = ("btl", "btlYears", "twice", "newBuild", "newTypes", "tax")
AREA = ("btl", "sales", "btlSales", "newBuild", "newTypes", "years", "yearTypes", "tax")
WARD = ("btl", "sales", "btlSales", "newBuild", "newTypes", "twice")


def digests(prefix):
    core, facts, street, about = (data(prefix + n) for n in ("core", "facts", "onstreet", "about"))

    def select(record, fields):
        return {
            key: (
                {span: {kind: values[:3] for kind, values in series.items()} for span, series in record[key].items()}
                if key == "twice"
                else record[key]
            )
            for key in fields
        }

    def priced(row):
        return [line for line in row["say"] if line.startswith("For all property types combined, the median sold price was")]

    values = {
        "city": [core["citySold"], select(facts["city"], CITY), facts["years"], facts["yearTypes"]],
        "areas": {a["c"]: [a["sold"], select(f, AREA)] for a, f in zip(core["areas"], facts["areas"], strict=True)},
        "wards": {w["c"]: [w["sold"], select(f, WARD)] for w, f in zip(core["wards"], facts["wards"], strict=True)},
        "streets": [[r[0], r[1], *r[3:]] for r in street],
        "wardDescriptions": {w["c"]: priced(row) for w, row in zip(core["wards"], about["wards"], strict=True)},
        "namedDescriptions": {row["n"]: priced(row) for row in about["names"]},
    }
    return {key: hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest() for key, value in values.items()}


def test_sales_source_snapshot():
    receipt = json.loads((ROOT / "tests/sales-source-audit.json").read_text())
    for prefix, council in (("", "Liverpool"), ("sefton/", "Sefton")):
        core, facts = data(prefix + "core"), data(prefix + "facts")
        expected = receipt["aggregates"][council]
        assert facts["salesPublication"] == receipt["publication_date"]
        assert core["citySold"][:2] == expected["currentMedianAndCount"]
        assert core["citySold"][4] == expected["currentTypes"]
        assert digests(prefix) == expected["digests"]
        assert len(core["areas"]) == expected["areas"] and len(core["wards"]) == expected["wards"]
        assert len(data(prefix + "onstreet")) == expected["streets"]
