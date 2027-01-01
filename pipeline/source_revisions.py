"""Read-only comparison with the verified private raw cache.

Reporting periods do not establish whether sources were revised. The annual
Land Registry files need their original HTTP version receipts; a legacy local
checksum cannot establish those versions. The optional six energy comparisons
download the workbooks into memory and compare bytes, not statistical values.
Neither check changes the cache, rebuilds the site or publishes anything.
"""

import argparse
import hashlib
import io
import json
import zipfile

import fetch

ENERGY_FILES = tuple(f"{kind}_{part}.xlsx" for kind in ("electricity", "gas") for part in ("areas", "councils", "bills"))


def verified_receipt(name, log, raw=None):
    """Never compare a source against an unverified or modified local input."""
    path = (fetch.RAW if raw is None else raw) / name
    if not path.is_file():
        raise ValueError(f"{name}: original cache missing")
    fetch.verify_cache(path, log)
    return log[name]


def annual_tags(versions):
    """Require an original strong validator for every annual representation."""
    if not isinstance(versions, dict) or set(versions) != {str(year) for year in fetch.PRICE_YEARS}:
        raise ValueError("sales.csv: missing original annual GET version receipts; review/re-fetch once")
    tags = {}
    for year in fetch.PRICE_YEARS:
        source = versions[str(year)]
        tag = fetch.strong_etag({"ETag": source.get("etag") or ""})
        if source.get("url") != fetch.PRICES.format(year) or tag is None:
            raise ValueError(f"Land Registry {year}: no matching original strong ETag receipt")
        tags[year] = tag
    return tags


def cached_sales_tags(raw, log):
    """Accept both original cache manifest and exact standalone HMLR receipt schemas."""
    entry = verified_receipt("sales.csv", log, raw)
    versions = entry.get("annual_sources")
    if versions is None:
        # A sales-only rebuild records its GET receipts separately. The entry
        # must describe the same bytes as the verified private cache.
        try:
            receipt = json.loads((raw / "sales-source-receipt.json").read_text(encoding="utf-8"))
            if receipt.get("fetched") and all(receipt["sales.csv"].get(k) == entry[k] for k in ("sha256", "bytes")):
                versions = receipt["annual"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return annual_tags(versions)


def compare_sales(raw, log):
    """Compare all original strong validators without changing any local input."""
    original = cached_sales_tags(raw, log)
    for year, before in original.items():
        try:
            response = fetch.requests.head(
                fetch.PRICES.format(year),
                timeout=30,
                headers=fetch.HEADERS | {"Accept-Encoding": "identity"},
                allow_redirects=True,
            )
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("unexpected HTTP response")
            after = fetch.strong_etag(response.headers)
            if after is None:
                raise ValueError("current response lacks a strong ETag")
            yield year, before, after, None
        except Exception as error:
            yield year, before, None, f"{type(error).__name__}: {str(error)[:150]}"


def annual_sales(log):
    """A changed strong ETag identifies a source representation to review, not a changed local median."""
    for year, before, after, error in compare_sales(fetch.RAW, log):
        name = f"Land Registry {year}"
        if error:
            yield name, "not checked", error
        else:
            yield (
                name,
                "same version" if before == after else "review",
                "Original source version still matches"
                if before == after
                else "Annual file version changed; review even if sales quarter is unchanged",
            )


def sales_refresh_tags(raw):
    """Return all expected GET tags only after a complete, verified changed-source check."""
    log = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    compared = list(compare_sales(raw, log))
    unknown = [f"Land Registry {year}: {error}" for year, _, _, error in compared if error]
    if unknown:
        raise ValueError("Sales source versions not checked; no update: " + "; ".join(unknown))
    if any(before != after for _, before, after, _ in compared):
        return {year: after for year, _, after, _ in compared}
    return None


def verify_refreshed_sales(raw, expected):
    """A release changing between HEAD and GET is not the checked source set."""
    log = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    entry = verified_receipt("sales.csv", log, raw)
    if annual_tags(entry.get("annual_sources")) != expected:
        raise ValueError("Annual sales source changed during download; retry the update")


def energy_bytes(name, log):
    """The stored hash is of the original workbook bytes, so no HTTP validator is required."""
    entry = verified_receipt(name, log)
    url, params = fetch.SOURCES[name]
    if entry.get("url") != url:
        raise ValueError("No matching original source URL receipt; review the changed source")
    response = fetch.get(url, params=params)
    if response.status_code != 200:
        raise ValueError("unexpected HTTP response")
    body = response.content
    # An error page or damaged ZIP is not evidence of a source revision.
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if archive.testzip() or not {"[Content_Types].xml", "xl/workbook.xml"} <= set(archive.namelist()):
            raise ValueError("Response is not a complete XLSX workbook")
    if len(body) == entry["bytes"] and hashlib.sha256(body).hexdigest() == entry["sha256"]:
        return name, "same bytes", "Matches verified original workbook"
    return name, "review", "Workbook bytes changed; validate reporting period and compare figures before refreshing"


def checked(name, action):
    try:
        yield from action()
    except Exception as error:
        yield name, "not checked", f"{type(error).__name__}: {str(error)[:150]}"


def check(energy=False):
    try:
        log = json.loads((fetch.RAW / "manifest.json").read_text(encoding="utf-8"))
        if not isinstance(log, dict):
            raise ValueError("Expected manifest object")
    except (OSError, ValueError) as error:
        print(f"NOT CHECKED  Source revisions: {type(error).__name__}: {error}; original private cache/receipt required")
        return 1
    results = list(checked("Land Registry", lambda: annual_sales(log)))
    if energy:
        for name in ENERGY_FILES:
            results.extend(checked(name, lambda name=name: [energy_bytes(name, log)]))
    for name, status, detail in results:
        print(f"{status.upper()}  {name}: {detail}")
    return int(any(status in {"review", "not checked"} for _, status, _ in results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--energy", action="store_true", help="also compare the six DESNZ workbook downloads against the cache")
    raise SystemExit(check(parser.parse_args().energy))


if __name__ == "__main__":
    main()
