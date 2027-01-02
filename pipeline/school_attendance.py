"""Build the pinned DfE school persistent-absence sidecars; no live source refresh.

Download the official school-level CSV and run with a fresh staging directory.
The output contains public aggregate school records only; URNs are not transferred
to successor schools. The current directory is joined by exact URN at display.
"""

import argparse
import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

SOURCE = "https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/b01feede-e832-43ce-a806-8e70ec0a9d0a"
SHA256 = "e670dbc0f4e13d25094930477c4f5d667d3f81daaad21b43fd53632e607a1bac"
RELEASE = "2026-10-15"
YEAR = "202526"
TERM = "Autumn and spring term"
BOROUGHS = {"E08000012": ("", 162), "E08000014": ("sefton/", 98)}
PHASES = {"State-funded primary", "State-funded secondary", "Special"}


def count(value):
    # DfE uses x for unavailable and z for not applicable; neither means zero.
    if value in ("x", "z"):
        return None
    if not re.fullmatch(r"0|[1-9][0-9]*", value):
        raise ValueError(f"Invalid absence count: {value}")
    return int(value)


def school_record(row):
    urn = row["school_urn"]
    if not re.fullmatch(r"[0-9]{6}", urn) or not row["school_name"] or row["education_phase"] not in PHASES:
        raise ValueError("Invalid school identity or phase")
    enrolled = count(row["enrolments"])
    persistent = count(row["enrolments_pa_10_exact"])
    # Never recover an unpublished count from a rounded rate.
    if enrolled is not None and persistent is not None:
        if persistent > enrolled:
            raise ValueError(f"Persistent absence exceeds enrolments: {urn}")
        if enrolled:
            rate = Decimal(row["enrolments_pa_10_exact_percent"])
            if abs(rate - Decimal(100 * persistent) / enrolled) > Decimal("0.00001"):
                raise ValueError(f"Published absence percentage does not match its counts: {urn}")
    return urn, {"name": row["school_name"], "phase": row["education_phase"], "enrolments": enrolled, "persistent": persistent}


def read_source(path):
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != SHA256:
        raise ValueError("School absence CSV is not the pinned October 2026 source")
    found = {code: {} for code in BOROUGHS}
    all_rows = current_rows = 0
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            all_rows += 1
            if row["time_period"] != YEAR:
                continue
            current_rows += 1
            if row["new_la_code"] not in found:
                continue
            if row["time_identifier"] != TERM or row["geographic_level"] != "School" or row["country_code"] != "E92000001":
                raise ValueError("Wrong school absence source period or geography")
            urn, record = school_record(row)
            schools = found[row["new_la_code"]]
            if urn in schools:
                raise ValueError(f"Duplicate school attendance URN: {urn}")
            schools[urn] = record
    if (all_rows, current_rows) != (191017, 21223):
        raise ValueError("Incomplete school absence CSV")
    for code, (_, expected) in BOROUGHS.items():
        if len(found[code]) != expected:
            raise ValueError(f"Incomplete school absence rows for {code}")
    if set(found["E08000012"]) & set(found["E08000014"]):
        raise ValueError("School absence URN appears in both authorities")
    return found


def sidecar(code, schools):
    return {
        "source": SOURCE,
        "sha256": SHA256,
        "release": RELEASE,
        "period": "2025/26 autumn and spring terms",
        "authority": code,
        "schools": dict(sorted(schools.items())),
    }


def generate(source, output):
    schools = read_source(source)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use an empty staging directory, not the published data directory")
    output.mkdir(parents=True, exist_ok=True)
    for code, (prefix, _) in BOROUGHS.items():
        name = prefix + "attendance"
        target = output / (name + ".js")
        target.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(sidecar(code, schools[code]), separators=(",", ":"), ensure_ascii=False)
        target.write_text(f'OL.data("{name}",{text});\n', encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.source, args.output)
