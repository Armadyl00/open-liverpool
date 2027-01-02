"""Import official Defra borough-wide fly-tipping counts and reported rates."""

import argparse
import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from fetch import sheet_rows

ROOT = Path(__file__).resolve().parent.parent
URL = "https://assets.publishing.service.gov.uk/media/699dbf7e3e672177d0bc75b0/Flytipping_incidents_and_actions_taken__reported_by_LAs_in_England__2012-13_to_2024-25v2.ods"
SOURCE = (
    "https://www.gov.uk/government/statistics/fly-tipping-statistics-for-england/fly-tipping-statistics-for-england-2024-to-2025"
)
BOROUGHS = {"E08000012": "Liverpool", "E08000014": "Sefton"}
YEARS = [f"{y}-{(y + 1) % 100:02d}" for y in range(2019, 2025)]


def build(path):
    rows = iter(sheet_rows(path, "LA_incidents"))
    if "2012/13 to 2024/25" not in next(rows)[0]:
        raise ValueError("Unexpected Defra release period")
    head = next(r for r in rows if r[:3] == ["Year", "ONS Code", "LA Name"])
    fields = [
        "Year",
        "ONS Code",
        "LA Name",
        "Total Incidents",
        "Mid population estimates",
        "Incidents per 1,000 people",
        "Reporting basis",
    ]
    indices = [head.index(field) for field in fields]
    found = {b: {} for b in BOROUGHS.values()}
    for row in rows:
        if row[1] not in BOROUGHS or row[0] not in YEARS:
            continue
        year, code, name, count, population, rate, scope = [row[i] for i in indices]
        if name != BOROUGHS[code] or year in found[name] or scope != "All incidents":
            raise ValueError(f"Unexpected geography, duplicate or reporting basis: {row[:5]}")
        count, population = (int(v.replace(",", "")) for v in (count, population))
        if count < 0 or population <= 0:
            raise ValueError(f"Invalid count or population: {name} {year}")
        # Store the exact published 1-decimal rate, checked against its own denominator.
        expected = (Decimal(count) * 1000 / population).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if Decimal(rate) != expected:
            raise ValueError(f"Inconsistent source values: {name} {year}")
        found[name][year] = [count, population, int(Decimal(rate) * 10)]
    if any(set(rows) != set(YEARS) for rows in found.values()):
        raise ValueError("Missing Defra borough/year row")
    return {
        "boroughs": {name: [rows[y] for y in YEARS] for name, rows in found.items()},
        "years": YEARS,
        "source": {
            "publicationDate": "2026-02-25",
            "period": "April 2019 to March 2025",
            "url": SOURCE,
            "workbook": URL,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "reportingBasis": "All incidents",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, default=ROOT / "raw/fly-tipping.ods")
    parser.add_argument("--output", type=Path, default=ROOT / "site/data/fly-tipping.js")
    args = parser.parse_args()
    args.output.write_text(
        f'OL.data("fly-tipping",{json.dumps(build(args.workbook), separators=(",", ":"))});\n', encoding="utf-8"
    )


if __name__ == "__main__":
    main()
