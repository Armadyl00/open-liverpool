"""Prepare the October 2026 practice appointment snapshot separately from workforce facts.

For the first migration, supply the original patient and workforce ZIPs used for facts.js:
    python pipeline/gp_appointments.py workbook.xlsx --patients patients.zip --workforce workforce.zip
Future refreshes can use the retained practice codes with an independently verified workbook.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from collections import defaultdict
from pathlib import Path

import build

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site/data"
MONTH = "Oct-2026"
SOURCE = "https://files.digital.nhs.uk/E5/1B793E/GPAD_Annex1_Practice_Level_Breakdown_Summary_October_2026.xlsx"
TIMES = ("Same Day", "1 Day", "2 to 7 Days", "8 to 14 Days", "15 to 21 Days", "22 to 28 Days")


def data(path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


def csv_rows(path, suffix):
    with zipfile.ZipFile(path) as z:
        files = [n for n in z.namelist() if n.endswith(suffix)]
        if len(files) != 1:
            raise ValueError(f"Expected exactly one {suffix} in {path}")
        yield from csv.DictReader(io.TextIOWrapper(z.open(files[0]), "utf-8-sig"))


def directory_key(p):
    return tuple(p[k] for k in ("p", "patients", "gps", "each"))


def directory_codes(patient_zip, workforce_zip):
    """Match the complete original published tuple, never a fuzzy practice name."""
    staff = {}
    for row in csv_rows(workforce_zip, "Practice Level - Detailed.csv"):
        code = row["PRAC_CODE"]
        if code in staff:
            raise ValueError(f"Duplicate workforce practice: {code}")
        staff[code] = row
    matches = defaultdict(list)
    seen = set()
    for row in csv_rows(patient_zip, ".csv"):
        code = row["CODE"]
        if code in seen:
            raise ValueError(f"Duplicate patient practice: {code}")
        seen.add(code)
        if code not in staff:
            continue
        source = staff[code]
        patients = int(row["NUMBER_OF_PATIENTS"])
        posts = float(source["TOTAL_GP_EXTG_FTE"]) if source["TOTAL_GP_EXTG_FTE"] != "NA" else 0
        note = "Not reported" if not posts else "Partly estimated" if source["GP_SOURCE"] != "Fully provided" else ""
        note = note or ("Under 1" if posts < 1 else "")
        matches[(row["POSTCODE"], patients, note or round(posts, 1), None if note else round(patients / posts))].append(code)
    return matches


def attach_codes(practices, matches):
    for practice in practices:
        codes = matches.get(directory_key(practice), [])
        if len(codes) != 1 or (practice.get("ods") and practice["ods"] != codes[0]):
            raise ValueError(f"Practice identity not uniquely verified: {practice['n']}")
        practice["ods"] = codes[0]


def count(value):
    if not re.fullmatch(r"\d+", value or ""):
        raise ValueError(f"Invalid or suppressed appointment count: {value!r}")
    return int(value)


def sheet_rows(workbook, sheet, month):
    result = {}
    for row in build.table(workbook, sheet, "Appointment_Month" if sheet == "Table 1" else "Appointment Month Start Date"):
        r = {" ".join(k.split()): v for k, v in row.items()}
        code = r.get("GP_CODE")
        if not code:
            continue
        if r.get("Appointment_Month", r.get("Appointment Month Start Date")) != month:
            raise ValueError(f"Unexpected appointment month in {sheet}: {code}")
        if code in result:
            raise ValueError(f"Duplicate {sheet} practice: {code}")
        result[code] = r
    return result


def bucket_counts(row):
    return [count(row.get(k)) for k in TIMES] + [
        count(row.get("More than 28 Days")),
        count(row.get("Unknown / Data Quality", row.get("Unknown / Data Issue"))),
    ]


def assert_share(share, numerator, denominator):
    if denominator and not math.isclose(float(share), numerator / denominator, abs_tol=1e-10):
        raise ValueError("Published booking-time percentage does not reconcile")


def appointments(workbook, month, codes):
    total, all_timing, urgent, routine = (
        sheet_rows(workbook, table, month) for table in ("Table 1", "Table 2a", "Table 2d", "Table 2e")
    )
    result = {}
    for code in sorted(codes):
        if not all(code in t for t in (total, all_timing, urgent, routine)):
            continue  # not published: leave it unavailable, never zero
        a, u, n = (bucket_counts(t[code]) for t in (all_timing, urgent, routine))
        if sum(a) != count(total[code].get("APPOINTMENTS")) or any(x + y > z for x, y, z in zip(u, n, a)):
            raise ValueError(f"Timing counts do not reconcile: {code}")
        assert_share(urgent[code].get("% urgent appointments same day"), u[0], sum(u))
        assert_share(routine[code].get("% non-urgent appointments 7 day"), sum(n[:3]), sum(n))
        assert_share(routine[code].get("% non-urgent appointments 14 day"), sum(n[:4]), sum(n))
        result[code] = {"all": a, "urgent": u, "nonurgent": n}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workbook", type=Path)
    p.add_argument("--patients", type=Path)
    p.add_argument("--workforce", type=Path)
    args = p.parse_args()
    if bool(args.patients) != bool(args.workforce):
        p.error("Supply both original workforce and patient ZIPs for identity migration")
    sets = {prefix: data(DATA / f"{prefix}facts.js") for prefix in ("", "sefton/")}
    if args.patients:
        matches = directory_codes(args.patients, args.workforce)
        for facts in sets.values():
            attach_codes(facts["gps"], matches)
    codes = [g.get("ods") for facts in sets.values() for g in facts["gps"]]
    if not all(codes) or len(codes) != len(set(codes)):
        raise ValueError("Missing or duplicate stable practice codes")
    all_data = appointments(args.workbook, MONTH, codes)
    for prefix, facts in sets.items():
        local = {g["ods"]: all_data[g["ods"]] for g in facts["gps"] if g["ods"] in all_data}
        if args.patients:  # migration only; normal refresh does not rewrite existing facts
            build.write(prefix + "facts", facts, DATA)
        build.write(
            prefix + "gpappointments",
            {
                "month": "2026-10",
                "source": SOURCE,
                "sha256": hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
                "practices": local,
            },
            DATA,
        )
        print(prefix or "liverpool", len(local), "of", len(facts["gps"]))


if __name__ == "__main__":
    main()
