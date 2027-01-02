"""Write an additive, pinned UK HPI borough benchmark from the official October 2026 index file.

Usage: python pipeline/hpi_benchmark_asset.py /path/to/Indices-2026-10.csv /path/to/staging/hpi-benchmark.js
The source CSV stays outside the repository.
"""

import argparse
import csv
import json
from pathlib import Path

from hpi_benchmark import benchmark
from sale_history import digest

SOURCE = "https://publicdata.landregistry.gov.uk/market-trend-data/house-price-index-data/Indices-2026-10.csv"
RELEASE = "https://www.gov.uk/government/statistical-data-sets/uk-house-price-index-data-downloads-october-2026"
SHA256 = "68765a630207946467a8e506f2e860d1cab35bafefbcc3f743e6a7e5585d82a5"
THROUGH = "2026-10"
PUBLICATION = "2026-12-16"
BASE = "2023-01"


def payload(rows):
    return {
        "source": SOURCE,
        "release": RELEASE,
        "sha256": SHA256,
        "through": THROUGH,
        "publication": PUBLICATION,
        "base": BASE,
        "annualIndex": benchmark(rows, THROUGH),
    }


def generate(source, output):
    if digest(source) != SHA256:
        raise ValueError("HPI source differs from the pinned official October 2026 index file")
    with source.open(encoding="utf-8-sig", newline="") as stream:
        result = payload(csv.DictReader(stream))
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    output.write_text(f'OL.data("hpi-benchmark",{text});\n', encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.source, args.output)


if __name__ == "__main__":
    main()
