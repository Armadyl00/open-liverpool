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


def verified_receipt(name, log):
    """Never compare a source against an unverified or modified local input."""
    path = fetch.RAW / name
    if not path.is_file():
        raise ValueError(f"{name}: original cache missing")
    fetch.verify_cache(path, log)
    return log[name]


def annual_sales(log):
    """A changed strong ETag identifies a source representation to review, not a changed local median."""
    entry = verified_receipt("sales.csv", log)
    versions = entry.get("annual_sources")
    if not isinstance(versions, dict):
        raise ValueError(
            "sales.csv: no original annual GET version receipts; review/re-fetch once, do not stamp the current versions"
        )
    if set(versions) != {str(year) for year in fetch.PRICE_YEARS}:
        raise ValueError("sales.csv: annual receipt years disagree with requested history; review required")
    for year in fetch.PRICE_YEARS:
        name = f"Land Registry {year}"
        url = fetch.PRICES.format(year)
        try:
            receipt = versions[str(year)]
            before = fetch.strong_etag({"ETag": receipt.get("etag") or ""})
            if receipt.get("url") != url or before is None:
                raise ValueError("no matching original strong ETag receipt")
            response = fetch.requests.head(
                url, timeout=30, headers=fetch.HEADERS | {"Accept-Encoding": "identity"}, allow_redirects=True
            )
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("unexpected HTTP response")
            after = fetch.strong_etag(response.headers)
            if after is None:
                raise ValueError("current response lacks a strong ETag")
            yield (
                name,
                "same version" if before == after else "review",
                "Original source version still matches"
                if before == after
                else "Annual file version changed; review even if sales quarter is unchanged",
            )
        except Exception as error:
            yield name, "not checked", f"{type(error).__name__}: {str(error)[:150]}"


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
