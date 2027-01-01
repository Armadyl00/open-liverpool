"""Validate the FSA daily files and retain publicly published business locations only."""

import hashlib
import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path


def records(content, council):
    root = ET.fromstring(content)
    made = date.fromisoformat(root.findtext("Header/ExtractDate"))
    rows = []
    for entry in root.iter("EstablishmentDetail"):
        r = {field.tag: field.text for field in entry}
        geo = entry.find("Geocode")
        if geo is not None:
            r["Geocode"] = {field.tag: field.text for field in geo}
        rows.append(r)
    if root.findtext("Header/ReturnCode") != "Success" or not rows or len(rows) != int(root.findtext("Header/ItemCount")):
        raise ValueError(f"Incomplete food hygiene file for {council}")
    seen = set()
    for r in rows:
        key = int(r["FHRSID"])
        if key <= 0 or key in seen or r["LocalAuthorityName"] != council or not r["BusinessName"].strip():
            raise ValueError(f"Unexpected {council} food record {key}")
        seen.add(key)
        rating, rated = r["RatingValue"], r.get("RatingDate")
        if rating in {"0", "1", "2", "3", "4", "5"}:
            if not rated or date.fromisoformat(rated) > made:
                raise ValueError(f"Invalid date on food record {key}")
        elif rating not in {"AwaitingInspection", "Exempt"}:
            raise ValueError(f"Unknown food rating {rating!r} on record {key}")
        if r["NewRatingPending"] not in ("True", "False"):
            raise ValueError(f"Unknown pending status on food record {key}")
    return made.isoformat(), rows


def words(name):
    name = unicodedata.normalize("NFKD", name.casefold()).replace("’", "").replace("'", "")
    return ["st" if word == "saint" else word for word in re.findall("[a-z0-9]+", name)]


def street_matcher(names):
    """Only return known street names at the end of an address line. Never infer a street from a postcode."""
    streets = {tuple(words(name)): name for name in sorted(names)}
    longest = max(map(len, streets))

    def match(row):
        if not row.get("PostCode"):
            return None
        for field in ("AddressLine1", "AddressLine2", "AddressLine3", "AddressLine4"):
            line = words(row.get(field) or "")
            for n in range(min(len(line), longest), 0, -1):
                if street := streets.get(tuple(line[-n:])):
                    return street
        return None

    return match


PUBLIC_ADDRESS_REVIEW = Path(__file__).with_name("food-public-addresses.json")


def normal_field(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def fingerprint(values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def address_lines(row):
    return [(row.get(f"AddressLine{i}") or "").strip() for i in range(1, 5)]


def address_fingerprint(row, council):
    return fingerprint(
        [
            str(row["FHRSID"]),
            normal_field(council),
            normal_field(row["BusinessName"]),
            normal_field(row["BusinessType"]),
            *map(normal_field, address_lines(row)),
        ]
    )


def map_fingerprint(row):
    geo = row.get("Geocode") or {}
    return fingerprint([normal_field(geo.get("Longitude")), normal_field(geo.get("Latitude"))])


def reviewed_public_addresses(rows, council, review=None):
    """Only include no-postcode addresses individually confirmed on the public FSA record.

    A missing postcode is not a private-address flag. Neither is a coordinate proof of
    public disclosure. Never infer a postcode, area or ward from these records. If a
    published address or reviewed map changes, require new source evidence before use.
    """
    entries = (json.loads(PUBLIC_ADDRESS_REVIEW.read_text()) if review is None else review)["records"][council]
    approved = {str(entry["id"]): entry for entry in entries}
    if len(approved) != len(entries):
        raise ValueError("Duplicate reviewed food address")
    matched = {}
    for row in rows:
        if row.get("PostCode"):
            continue
        lines = [x for x in address_lines(row) if x]
        # A hidden address, locality-only placeholder or explicitly private address is not a public premises address.
        normal = [normal_field(x) for x in lines]
        if not normal or set(normal) == {normal_field(council)} or any("private address" in x for x in normal):
            continue
        ident = str(row["FHRSID"])
        entry = approved.get(ident)
        if not entry or entry["source"] != f"https://ratings.food.gov.uk/business/{ident}":
            raise ValueError(f"Public food address {ident} requires source review")
        if entry["source_fingerprint"] != address_fingerprint(row, council):
            raise ValueError(f"Reviewed public food address {ident} changed; review the current FSA record")
        if "map_fingerprint" in entry and entry["map_fingerprint"] != map_fingerprint(row):
            raise ValueError(f"Reviewed public food map {ident} changed; review the current FSA record")
        matched[ident] = entry
    return matched


def directory(rows, city, kinds, reviewed=None):
    """Non-numeric ratings stay separate from zero. Keep the postcode's own ward for boundary cases."""
    street = street_matcher(city.patterns)
    reviewed = reviewed or {}
    out = []
    for r in rows:
        postcode = r.get("PostCode")
        if not postcode and str(r["FHRSID"]) not in reviewed:
            continue
        area, ward = (city.find(postcode) or (None, None)) if postcode else (None, None)
        value = r["RatingValue"]
        kind = kinds.get(r["BusinessType"], "Other")
        out.append(
            [
                r["BusinessName"].strip(),
                int(value) if value.isdigit() else value,
                r.get("RatingDate"),
                int(r["FHRSID"]),
                kind,
                area,
                ward,
                street(r),
            ]
            + ([] if postcode else [address_lines(r)])
        )
    return out


def locations(rows, postcodes, project, reviewed=None):
    """Locations of public directory records only. A postcode centre is a distinct, approximate fallback."""
    reviewed = reviewed or {}
    out = {}
    for r in rows:
        postcode = r.get("PostCode")
        if not any(address_lines(r)):
            continue
        if not postcode and "map_fingerprint" not in reviewed.get(str(r["FHRSID"]), {}):
            continue
        geo = r.get("Geocode") or {}
        try:
            lat, lon = float(geo["Latitude"]), float(geo["Longitude"])
        except (KeyError, ValueError, TypeError):
            lat, lon = math.nan, math.nan
        # UK coordinates only: reject missing, non-finite or placeholder (0, 0) points.
        if 49 <= lat <= 61 and -9 <= lon <= 3:
            out[str(r["FHRSID"])] = [round(v) for v in project(lon, lat)]
        elif postcode and (code := postcode.replace(" ", "").upper()) in postcodes:
            out[str(r["FHRSID"])] = [*postcodes[code], 1]
    return out
