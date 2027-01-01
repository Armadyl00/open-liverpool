"""Compare the official weekly HB LHA with the same-market rent sample.

This is a separate optional asset. It never computes UC payments or modifies
the monthly DWP LHA asset or any existing statistics.
"""

import argparse
import csv
import hashlib
import io
import json
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from build import sheet, table
from lha import PERIOD, START_YEAR, read_data

ROOT = Path(__file__).resolve().parent.parent
CATEGORIES = [f"CAT {letter}" for letter in "ABCDE"]
RENT_PERIOD = "1 October 2024 to 30 September 2025"
SOURCES = {
    "workbook": "https://assets.publishing.service.gov.uk/media/697b8034f8f4a746d9572f47/2026-27_LHA_TABLES.xlsx",
    "rents": "https://assets.publishing.service.gov.uk/media/69c136e27e02b81c0d1c7652/Shadow_List_of_Rents_April_2026.csv",
}


def pence(value, *, workbook=False):
    amount = Decimal(value) * 100
    rounded = amount.quantize(Decimal(1))
    # Excel serialises some exact pence as binary floating point values.
    if not amount.is_finite() or amount <= 0 or abs(amount - rounded) > (Decimal("0.000001") if workbook else 0):
        raise ValueError(f"Invalid weekly rent in pounds: {value}")
    return int(rounded)


def workbook_rows(blob, tab, heading, names):
    if next(sheet(io.BytesIO(blob), tab)).get("B") != heading:
        raise ValueError(f"Unexpected {tab} heading")
    out = {}
    for row in table(io.BytesIO(blob), tab, "BRMA", CATEGORIES):
        name = row.get("BRMA")
        if name not in names:
            continue
        if name in out:
            raise ValueError(f"Duplicate {tab} row for {name}")
        out[name] = [pence(row[category], workbook=True) for category in CATEGORIES]
    if out.keys() != names:
        raise ValueError(f"{tab} does not cover every expected rental market")
    return out


def rent_samples(blob, names):
    rows = csv.DictReader(io.StringIO(blob.decode("utf-8-sig")))
    if rows.fieldnames != ["NET_RENT", "PERIOD", "BRMA", "LHA_TYPE"]:
        raise ValueError("Unexpected Shadow List of Rents header")
    groups = defaultdict(list)
    for row in rows:
        if row["BRMA"] not in names:
            continue
        category = row["LHA_TYPE"].upper()
        if row["PERIOD"] != "Week" or category not in CATEGORIES:
            raise ValueError(f"Unexpected source period or category for {row['BRMA']}")
        groups[row["BRMA"], category].append(pence(row["NET_RENT"]))
    if set(groups) != {(name, category) for name in names for category in CATEGORIES}:
        raise ValueError("Missing rent sample for a market/category")
    return {key: sorted(values) for key, values in groups.items()}


def build(site, workbook_blob, rent_blob):
    lha = read_data(site, "lha")
    if lha["period"] != PERIOD:
        raise ValueError("The monthly UC and weekly Housing Benefit rate years differ")
    names = {market["name"] for market in lha["rates"].values()}
    if len(names) != len(lha["rates"]) or not names:
        raise ValueError("Missing or duplicate current BRMA names")
    limits = workbook_rows(workbook_blob, "Table 4", f"LHA April {START_YEAR}", names)
    percentiles = workbook_rows(workbook_blob, "Table 2", "List of Rents 30th Percentile", names)
    observations = rent_samples(rent_blob, names)
    markets = {}
    for code, market in lha["rates"].items():
        name = market["name"]
        bands = []
        for category, limit, published in zip(CATEGORIES, limits[name], percentiles[name], strict=True):
            sample = observations[name, category]
            count = len(sample)
            # Nearest rank at 30%, independently matched to the published table.
            rank = (3 * count + 9) // 10
            if sample[rank - 1] != published:
                raise ValueError(f"Rent sample does not reproduce the published 30th percentile: {name}, {category}")
            bands.append(
                {
                    "weeklyHousingBenefitPence": limit,
                    "p30WeeklyRentPence": published,
                    "sampleCount": count,
                    "atOrBelow": bisect_right(sample, limit),
                }
            )
        markets[code] = {"name": name, "bands": bands}
    return {
        "rentPeriod": RENT_PERIOD,
        "ratePeriod": PERIOD,
        "markets": markets,
        "source": {
            "workbook": {"url": SOURCES["workbook"], "sha256": hashlib.sha256(workbook_blob).hexdigest()},
            "rents": {"url": SOURCES["rents"], "sha256": hashlib.sha256(rent_blob).hexdigest()},
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, default=ROOT / "raw/lha-hb-tables.xlsx")
    parser.add_argument("--rents", type=Path, default=ROOT / "raw/lha-shadow-rents.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "site/data/lha-rents.js")
    args = parser.parse_args()
    data = build(ROOT / "site/data", args.workbook.read_bytes(), args.rents.read_bytes())
    args.output.write_text(f'OL.data("lha-rents",{json.dumps(data, separators=(",", ":"))});\n', encoding="utf-8")


if __name__ == "__main__":
    main()
