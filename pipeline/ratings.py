"""Validate the FSA's daily files and build a local index without publishing street addresses."""

import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date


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


def directory(rows, city, kinds):
    """Non-numeric ratings stay separate from zero. Keep the postcode's own ward for boundary cases."""
    street = street_matcher(city.patterns)
    out = []
    for r in rows:
        if not r.get("PostCode"):  # the agency hides these addresses, mostly people's homes, and the name can give one away
            continue
        area, ward = city.find(r["PostCode"]) or (None, None)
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
        )
    return out


def locations(rows, postcodes, project):
    """Locations of public directory records only. A postcode centre is a distinct, approximate fallback."""
    out = {}
    for r in rows:
        postcode = r.get("PostCode")
        if not postcode or not any((r.get(f"AddressLine{i}") or "").strip() for i in range(1, 5)):
            continue
        geo = r.get("Geocode") or {}
        try:
            lat, lon = float(geo["Latitude"]), float(geo["Longitude"])
        except (KeyError, ValueError, TypeError):
            lat, lon = math.nan, math.nan
        # UK coordinates only: reject missing, non-finite or placeholder (0, 0) points.
        if 49 <= lat <= 61 and -9 <= lon <= 3:
            out[str(r["FHRSID"])] = [round(v) for v in project(lon, lat)]
        elif (code := postcode.replace(" ", "").upper()) in postcodes:
            out[str(r["FHRSID"])] = [*postcodes[code], 1]
    return out
