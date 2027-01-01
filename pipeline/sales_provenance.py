"""Publication metadata is optional; a local checksum alone does not establish an official release date."""

import datetime
import hashlib
import json
from email.utils import parsedate_to_datetime

import fetch
import periods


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


def repeat_lengths(snapshot):
    """Widths of all existing matched-home records, independently of any missing groups."""
    return {
        len(values)
        for scope in (snapshot["city"], *snapshot["wards"])
        for span in scope["twice"].values()
        for values in span.values()
    }


def cpi_publication(raw):
    """Release date only from the exact fingerprinted official monthly CPI payload."""
    path = raw / "cpi.json"
    if not path.is_file():
        return None
    try:
        manifest = json.loads((raw / "manifest.json").read_text())
        fetch.verify_cache(path, manifest)
        if manifest[path.name].get("url") != fetch.CPI:
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        periods.parse_cpi(payload, required_months=periods.repeat_cpi_months(periods.NOW["sales"]))
        return datetime.datetime.fromisoformat(payload["description"]["releaseDate"].replace("Z", "+00:00")).date().isoformat()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
