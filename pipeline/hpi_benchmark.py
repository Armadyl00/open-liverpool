"""Extract a separate borough-level UK HPI benchmark from a pinned official release.

UK HPI is mix-adjusted (January 2023 = 100), not a median of actual local sales.
Keep calendar-year means and a partial reporting year distinct. Never create area-level indices.
"""

import argparse
import csv
import datetime
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from sale_history import digest

CODES = {"E08000012": "Liverpool", "E08000014": "Sefton"}


def benchmark(rows, last_month):
    if not isinstance(last_month, str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", last_month) or last_month < "2013-01":
        raise ValueError("HPI reporting month must be YYYY-MM from 2013-01 onwards")
    months = defaultdict(dict)
    base = set()
    for row in rows:
        # The official index-only and full UK HPI CSVs have different schemas.
        fields = {"Area_Code", "AreaCode"} & row.keys()
        if len(fields) != 1:
            raise ValueError("Unexpected HPI area code schema")
        field = fields.pop()
        code = row[field]
        if code not in CODES:
            continue
        if field == "Area_Code":
            parsed = datetime.date.fromisoformat(row["Date"])
            canonical = parsed.isoformat()
        else:
            parsed = datetime.datetime.strptime(row["Date"], "%d/%m/%Y").date()
            canonical = parsed.strftime("%d/%m/%Y")
        if parsed.day != 1 or row["Date"] != canonical:
            raise ValueError(f"Invalid HPI monthly date {row['Date']}")
        date = parsed.isoformat()[:7]
        if date == "2023-01":
            if code in base or Decimal(row["Index"]) != 100:
                raise ValueError(f"Invalid or duplicate January 2023 HPI base for {code}")
            base.add(code)
        if not "2013-01" <= date <= last_month:
            continue
        city = months[code]
        value = Decimal(row["Index"])
        if date in city or not value.is_finite() or value <= 0:
            raise ValueError(f"Duplicate or invalid HPI month {code} {date}")
        city[date] = value
    if base != set(CODES):
        raise ValueError("Missing January 2023 HPI reference base")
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
