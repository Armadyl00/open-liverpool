"""Reviewed archive identities for manually refreshed statistics."""

import datetime
import hashlib
from pathlib import Path

STOCK = datetime.date(2026, 3, 31)
TABLES = {"bands.zip": "CTSOP1_1", "built.zip": "CTSOP4_1"}
NHS = {"patients": datetime.date(2026, 12, 1), "workforce": datetime.date(2026, 11, 30)}
# Practice counts from the two independent extracts and their intersection.
COVERAGE = (6119, 6126, 6100)
SHA256 = {
    "bands.zip": "a59b842ae151513aef295b5f9bfe61f99dbfe4fd1e3054010a2c6fb14c6628ae",
    "built.zip": "5cd6580757035e36d66f76ea9fe7456e064af6f97e558df7393a427f2ba35d05",
    "patients": "122b852dd66d28061881c47f51bec50566a834930d5227c9631942bc9d46bb84",
    "workforce": "25ca70e89610d2a6877a6d1f7d661d84a9cbbede996700d6fe0dbf8733ce8509",
}


def member(archive, name):
    if name in TABLES:
        expected = f"{TABLES[name]}_{STOCK:%Y_%m_%d}.csv"
    elif name == "patients":
        expected = "gp-reg-pat-prac-all.csv"
    else:
        expected = f"1 General Practice – {NHS['workforce']:%B %Y} Practice Level - Detailed.csv"
    matches = [i.filename for i in archive.infolist() if i.file_size and Path(i.filename).name == expected]
    if len(matches) != 1:
        raise ValueError(f"Expected one {expected}")
    return matches[0]


def verify(name, data):
    if hashlib.sha256(data).hexdigest() != SHA256[name]:
        raise ValueError(f"{name}: archive changed, review the release before replacing the cache")
