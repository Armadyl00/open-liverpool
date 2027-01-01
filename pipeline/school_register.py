"""The open GIAS establishments used by the site, including neighbouring districts."""

import datetime
import hashlib
import json

FIELDS = [
    "URN",
    "EstablishmentName",
    "PhaseOfEducation (name)",
    "EstablishmentTypeGroup (name)",
    "SchoolCapacity",
    "NumberOfPupils",
    "PercentageFSM",
    "CensusDate",
    "Postcode",
    "LSOA (code)",
    "Easting",
    "Northing",
    "ReligiousCharacter (name)",
    "OfficialSixthForm (name)",
]


def signature(records):
    """Hash by URN. A new extract date or row order alone does not change the register."""
    by_urn = {}
    councils = set()
    dates = set()
    for row in records:
        urn = row["URN"]
        if not urn or not urn.isdigit() or urn in by_urn:
            raise ValueError(f"Missing or duplicate school URN: {urn}")
        if any(row.get(key) is None for key in [*FIELDS, "council", "register_date"]):
            raise ValueError(f"Incomplete GIAS record: {urn}")
        dates.add(datetime.date.fromisoformat(row["register_date"]))
        councils.add(row["council"])
        by_urn[urn] = {key: row[key] for key in [*FIELDS, "council"] if key != "URN"}
    # West Lancashire schools have Lancashire as their education authority.
    required = {"Liverpool", "Sefton", "Knowsley", "St. Helens", "Halton", "Lancashire", "Wigan"}
    if len(dates) != 1 or not required <= councils:
        raise ValueError("Missing authority or inconsistent dates in the school register")
    return hashlib.sha256(json.dumps(by_urn, sort_keys=True).encode()).hexdigest()
