"""Join ONS lookups by OA code and check residential Ofcom rows before aggregation."""

import csv
from collections import Counter, defaultdict


def lookup(raw, name, fields):
    result = {}
    with (raw / name).open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            oa = row["oa"]
            values = tuple(row[k] for k in fields)
            if not oa or oa in result or not all(values):
                raise ValueError(f"Duplicate or incomplete ONS row in {name}: {oa}")
            result[oa] = values
    if not result:
        raise ValueError(f"Empty ONS lookup: {name}")
    return result


def geography(raw):
    wards = lookup(raw, "oa_wards.csv", ["ward"])
    areas = lookup(raw, "oa_lsoa.csv", ["lsoa", "lad"])
    if areas.keys() != wards.keys():
        raise ValueError("ONS output areas differ between ward and LSOA lookups")
    return {oa: (lsoa, wards[oa][0], lad) for oa, (lsoa, lad) in areas.items()}


FIELDS = ("homes", "gigabit", "under_30", "under_10")


def residential(rows, mapping):
    """Check all OAs before yielding any counts. A zero-premises OA still needs a row."""
    found = {}
    for row in rows:
        oa = row["output_area"]
        if oa in found or oa not in mapping or row["lsoa"] != mapping[oa][0]:
            raise ValueError(f"Duplicate or unmatched Ofcom output area: {oa}")
        homes, giga, slow, very_slow = (int(row[k]) for k in FIELDS)
        if not (0 <= very_slow <= slow <= homes and 0 <= giga <= homes - slow):
            raise ValueError(f"Inconsistent Ofcom residential counts for {oa}")
        found[oa] = row
    if mapping.keys() != found.keys():
        raise ValueError(f"Missing Ofcom output areas: {sorted(mapping.keys() - found.keys())[:5]}")
    return found.values()


def reconcile(rows, mapping, boroughs):
    totals = defaultdict(Counter)
    for row in rows:
        lad = mapping[row["output_area"]][2]
        totals[lad].update({key: int(row[key]) for key in FIELDS})
    if totals.keys() != boroughs.keys():
        raise ValueError("Missing Ofcom residential borough totals")
    for lad, counts in totals.items():
        if [counts[key] for key in FIELDS] != boroughs[lad]:
            raise ValueError(f"Ofcom residential totals disagree for {lad}")
