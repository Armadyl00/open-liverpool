"""Publication metadata is optional; a local checksum alone does not establish an official release date."""

import hashlib
import json
from email.utils import parsedate_to_datetime

import fetch


def publication(raw):
    """Return a common official annual-file publication date only for this exact verified input."""
    sales = raw / "sales.csv"
    if not sales.is_file():
        return None
    with sales.open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    size = sales.stat().st_size
    for name in ("sales-source-receipt.json", "manifest.json"):
        try:
            receipt = json.loads((raw / name).read_text())
            entry = receipt["sales.csv"]
            fetched = receipt.get("fetched") if name == "sales-source-receipt.json" else entry.get("fetched")
            if not fetched or entry.get("sha256") != sha or entry.get("bytes") != size:
                continue
            annual = receipt["annual"] if name == "sales-source-receipt.json" else entry["annual_sources"]
            if set(annual) != {str(year) for year in fetch.PRICE_YEARS}:
                continue
            dates = set()
            for year, source in annual.items():
                if source["url"] != fetch.PRICES.format(year) or not fetch.strong_etag({"ETag": source.get("etag") or ""}):
                    break
                dates.add(parsedate_to_datetime(source["last_modified"]).date().isoformat())
            else:
                if len(dates) == 1:
                    date = dates.pop()
                    if name == "manifest.json" or date == receipt.get("publication_date"):
                        return date
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None
