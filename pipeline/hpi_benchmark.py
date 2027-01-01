"""Extract a separate borough-level UK HPI benchmark from a pinned official release.

UK HPI is mix-adjusted (January 2023 = 100), not a median of actual local sales.
Keep calendar-year means and a partial reporting year distinct. Never create area-level indices.
"""

import argparse
import csv
import datetime
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from sale_history import digest

CODES = {"E08000012": "Liverpool", "E08000014": "Sefton"}


def benchmark(rows, last_month):
    months = defaultdict(dict)
    for row in rows:
        if row["AreaCode"] not in CODES:
            continue
        date = datetime.datetime.strptime(row["Date"], "%d/%m/%Y").date().isoformat()[:7]
        if not "2013-01" <= date <= last_month:
            continue
        city = months[row["AreaCode"]]
        value = Decimal(row["Index"])
        if date in city or not value.is_finite() or value <= 0:
            raise ValueError(f"Duplicate or invalid HPI month {row['AreaCode']} {date}")
        city[date] = value
    last_year, end_month = map(int, last_month.split("-"))
    expected = {
        f"{year}-{month:02d}"
        for year in range(2013, last_year + 1)
        for month in range(1, (end_month if year == last_year else 12) + 1)
    }
    result = {}
    for code in CODES:
        city = months[code]
        if city.keys() != expected:
            raise ValueError(f"Incomplete HPI monthly series for {code}")
        annual = []
        for year in range(2013, last_year + 1):
            values = [value for month, value in city.items() if month.startswith(str(year))]
            annual.append([year, float((sum(values) / len(values)).quantize(Decimal("0.01"))), len(values)])
        result[code] = annual
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--release", required=True, help="official source publication page URL")
    parser.add_argument("--through", required=True, help="last month included (YYYY-MM)")
    args = parser.parse_args()
    if digest(args.source) != args.sha256:
        raise ValueError("HPI file differs from pinned source receipt")
    with args.source.open(encoding="utf-8-sig", newline="") as f:
        values = benchmark(csv.DictReader(f), args.through)
    print(
        json.dumps(
            {"source": args.release, "sha256": args.sha256, "through": args.through, "base": "2023-01", "annualIndex": values},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
