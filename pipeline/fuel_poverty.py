"""Allocate published modelled fuel poverty counts to wards using Census household shares."""

from collections import Counter, defaultdict
from fractions import Fraction

POOR = "Number of households in fuel poverty"
HOUSEHOLDS = "Number of households"
CENSUS_HOUSEHOLDS = "Number of cars or vans: Total: All households"


def counts(rows, key, expected):
    """Read exactly one count pair per relevant geographic code. Never impute a missing cell."""
    expected = set(expected)
    found = {}
    for row in rows:
        code = row.get(key)
        if code not in expected:
            continue
        if code in found:
            raise ValueError(f"Duplicate fuel poverty geography: {code}")
        try:
            poor, homes = int(row[POOR]), int(row[HOUSEHOLDS])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Missing or invalid fuel poverty counts: {code}") from error
        if not 0 <= poor <= homes or homes <= 0:
            raise ValueError(f"Inconsistent fuel poverty counts: {code}")
        found[code] = poor, homes
    if not expected or found.keys() != expected:
        raise ValueError("Incomplete fuel poverty geography")
    return found


def ward_estimates(areas, mapping, census_rows, borough, wards):
    """Allocate both DESNZ counts by within-LSOA 2021 Census household shares.

    The same fuel poverty rate and 2024 household growth are assumed throughout a split LSOA.
    Keep rational fractions for exact conservation. The result is an approximation, not a published ward count.
    """
    wards = set(wards)
    local = {}
    for oa, (area, ward, lad) in mapping.items():
        if lad != borough and area not in areas:
            continue
        if lad != borough or area not in areas or ward not in wards:
            raise ValueError(f"Unmatched fuel poverty output area: {oa}")
        local[oa] = area, ward
    if {area for area, _ in local.values()} != areas.keys() or {ward for _, ward in local.values()} != wards:
        raise ValueError("Incomplete fuel poverty output-area geography")

    households = {}
    for row in census_rows:
        oa = row.get("geography code")
        if oa not in local:
            continue
        if oa in households:
            raise ValueError(f"Duplicate Census household output area: {oa}")
        try:
            homes = int(row[CENSUS_HOUSEHOLDS])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Missing or invalid Census households: {oa}") from error
        if homes < 0:
            raise ValueError(f"Negative Census households: {oa}")
        households[oa] = homes
    if households.keys() != local.keys():
        raise ValueError("Incomplete Census households for fuel poverty estimates")

    weights = defaultdict(Counter)
    for oa, (area, ward) in local.items():
        weights[area][ward] += households[oa]
    poor, homes, split = Counter(), Counter(), Counter()
    for area, (p, h) in areas.items():
        weights_here = weights[area]
        denominator = weights_here.total()
        if not denominator:
            raise ValueError(f"No Census household weight for fuel poverty area: {area}")
        is_split = sum(value > 0 for value in weights_here.values()) > 1
        for ward, weight in weights_here.items():
            if not weight:
                continue
            fraction = Fraction(weight, denominator)
            poor[ward] += p * fraction
            homes[ward] += h * fraction
            if is_split:
                split[ward] += h * fraction
    if homes.keys() != wards or not all(homes.values()):
        raise ValueError("Missing allocated fuel poverty households for a ward")
    if sum(poor.values()) != sum(p for p, _ in areas.values()) or sum(homes.values()) != sum(h for _, h in areas.values()):
        raise ValueError("Allocated fuel poverty figures do not conserve borough totals")
    return {ward: {"poor": poor[ward], "households": homes[ward], "splitHouseholds": split[ward]} for ward in sorted(wards)}
