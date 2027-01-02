"""Compare integrated core, facts, food and street sales with the PR base, by geography and public identifiers."""

import copy
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

AUDIT = Path("tests/source-audit.json")


def metrics(core, facts):
    result = {}
    for level in ("areas", "wards"):
        seen = set()
        for row, extra in zip(core[level], facts[level], strict=True):
            code = row["c"]
            if code in seen:
                raise ValueError(f"Duplicate {level} code {code}")
            result[f"position.{level}", code] = len(seen)
            seen.add(code)
            for dataset, record in (("core", row), ("facts", extra)):
                for key, value in record.items():
                    result[f"{dataset}.{level}.{key}", code] = value
    for dataset, record in (("core", core), ("facts", facts)):
        for key, value in record.items():
            if key == "city" and isinstance(value, dict):
                for field, item in value.items():
                    result[f"{dataset}.city.{field}", "city"] = item
            elif dataset == "facts" and key in ("schools", "otherSchools"):
                for school in value:
                    identifier = (f"facts.{key}", school["urn"])
                    if identifier in result:
                        raise ValueError(f"Duplicate school identifier {identifier}")
                    result[identifier] = copy.deepcopy(school)
            elif key not in ("areas", "wards"):
                result[f"{dataset}.{key}", "city"] = value
    return result


def differences(old, new):
    groups = defaultdict(lambda: defaultdict(list))
    for key in sorted(old.keys() | new.keys()):
        metric, code = key
        if key not in old:
            action = "added"
        elif key not in new:
            action = "removed"
        elif json.dumps(old[key], sort_keys=True) != json.dumps(new[key], sort_keys=True):
            action = "changed"
        else:
            continue
        groups[metric][action].append(code)
    for metric, group in groups.items():
        # Bind the reviewed list of codes to both values, including nested data.
        pairs = [(action, code, old.get((metric, code)), new.get((metric, code))) for action in group for code in group[action]]
        group["sha256"] = hashlib.sha256(json.dumps(pairs, sort_keys=True).encode()).hexdigest()
    return dict(groups)


def references(core, search):
    """Resolve positional references using the same indices as the browser."""
    areas, wards = core["areas"], core["wards"]

    def indexed(rows, index, owner):
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(rows):
            raise ValueError(f"Invalid geography index for {owner}: {index}")
        return rows[index]

    def token_index(value, owner):
        # JS arrays do not resolve negative or non-canonical integer strings as indices.
        if not re.fullmatch(r"0|[1-9][0-9]*", value):
            raise ValueError(f"Invalid geography index for {owner}: {value}")
        return int(value)

    result = {("links.ward", a["c"]): indexed(wards, a["w"], a["c"])["c"] for a in areas}
    for position, entry in enumerate(search["postcodes"].split(" ")):
        parts = entry.split(":")
        if len(parts) not in (2, 3) or not parts[0]:
            raise ValueError("Invalid postcode mapping")
        postcode, index, *override = parts
        if ("links.postcode", postcode) in result:
            raise ValueError(f"Duplicate postcode mapping: {postcode}")
        area = indexed(areas, token_index(index, postcode), postcode)
        # An official postcode ward can differ from the area default even when
        # the area is not listed as overlapping that ward in the area summary.
        ward_index = token_index(override[0], postcode) if override else area["w"]
        ward = indexed(wards, ward_index, postcode)
        result["links.postcode", postcode] = [area["c"], ward["c"]]
        # Points and flood risk use the postcode array's position as their join key.
        result["position.postcodes", postcode] = position
    for row, (_, indices) in enumerate(search["streets"]):
        result["links.street", str(row)] = [indexed(areas, i, f"street row {row}")["c"] for i in indices]
    return result


def food_metrics(directory, onstreet):
    """Bind public directory records and locations to IDs, and postcode origins to postcode codes."""
    result = {}
    public = set()
    for row in directory["places"]:
        identifier = str(row[3])
        if identifier in public:
            raise ValueError(f"Duplicate food identifier {identifier}")
        public.add(identifier)
        result["food.places", identifier] = copy.deepcopy(row)
    for identifier, point in directory.get("locations", {}).items():
        if identifier not in public:
            raise ValueError(f"Location without public food record {identifier}")
        result["food.locations", identifier] = copy.deepcopy(point)
    for postcode, point in directory.get("postcodeLocations", {}).items():
        result["food.postcodeLocations", postcode] = copy.deepcopy(point)
    for key, value in directory.items():
        if key not in ("places", "locations", "postcodeLocations"):
            result[f"food.{key}", "city"] = value
    for i, row in enumerate(onstreet):
        result["onstreet.food", str(i)] = row[2]
    return result


def gp_asset_metrics(raw):
    return {} if raw is None else {("gpappointments.asset", "city"): hashlib.sha256(raw).hexdigest()}


def street_sales_metrics(core, search, onstreet):
    """Bind each published street sale record to its name and geographic destinations."""
    result = {}
    areas = core["areas"]
    for i, ((name, indices), row) in enumerate(zip(search["streets"], onstreet, strict=True)):
        sales, price, _, standard, flats, addresses = row
        # Actual join key is the row index, since even name plus geographic codes can repeat.
        result["onstreet.sales", str(i)] = [
            name,
            [areas[j]["c"] for j in indices],
            sales,
            price,
            standard,
            flats,
            addresses,
        ]
    return result


def indicator_metrics(indicators):
    """Bind each published area and school indicator to its geographic code or URN."""
    result = {}
    for key, value in indicators.items():
        if key in ("areas", "schools"):
            for identifier, row in value.items():
                result[f"indicators.{key}", identifier] = copy.deepcopy(row)
        else:
            result[f"indicators.{key}", "city"] = copy.deepcopy(value)
    return result


def optional_asset(value, name):
    """Bind the entire standalone asset, including source metadata and all rows."""
    return {} if value is None else {(name, "city"): copy.deepcopy(value)}


def read_asset_bytes(path, revision, *, optional=False):
    """Read an exact asset from either the historical tree or working checkout."""
    if optional:
        exists = subprocess.check_output(["git", "ls-tree", revision, "--", str(path)]) if revision else path.exists()
        if not exists:
            return None
    return subprocess.check_output(["git", "show", f"{revision}:{path}"]) if revision else path.read_bytes()


def bus_asset_metrics(prefix, revision):
    """Bind each optional, pinned bus asset to its exact bytes; absent before introduction is valid."""
    names = ["bus-summary", "bus-postcodes"] if not prefix else [prefix + "bus-postcodes"]
    result = {}
    for name in names:
        raw = read_asset_bytes(Path("site/data") / (name + ".js"), revision, optional=True)
        if raw is not None:
            result["bus.asset", name] = hashlib.sha256(raw).hexdigest()
    return result


def attendance_metrics(data):
    if data is None:
        return {}
    return {
        **{("attendance.schools", urn): copy.deepcopy(row) for urn, row in data["schools"].items()},
        **{(f"attendance.{key}", "city"): copy.deepcopy(value) for key, value in data.items() if key != "schools"},
    }


def compare(base):
    changes = {}
    for prefix in ("", "sefton/"):

        def read(name, revision, prefix=prefix, *, optional=False):
            path = Path(f"site/data/{prefix}{name}.js")
            if optional:
                exists = subprocess.check_output(["git", "ls-tree", revision, "--", str(path)]) if revision else path.exists()
                if not exists:
                    return None
            text = subprocess.check_output(["git", "show", f"{revision}:{path}"]).decode() if revision else path.read_text()
            return json.loads(text[text.index(",") + 1 : text.rindex(")")])

        before, after = (metrics(read("core", rev), read("facts", rev)) for rev in (base, None))
        diff = differences(before, after)
        food_before, food_after = (food_metrics(read("food", rev), read("onstreet", rev)) for rev in (base, None))
        diff.update(differences(food_before, food_after))

        # Shared street cohorts are new audited values, not replacements for existing direct rows.
        def shared_metric(value):
            return {} if value is None else {("streetshared", "city"): value}

        diff.update(differences(*(shared_metric(read("streetshared", rev, optional=True)) for rev in (base, None))))

        # Historical GP records are lazy standalone data, rather than facts fields.
        def gp_asset(rev, prefix=prefix):
            path = Path(f"site/data/{prefix}gpappointments.js")
            if rev:
                obj = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True)
                if obj.returncode:
                    return gp_asset_metrics(None)
                raw = obj.stdout
            else:
                raw = path.read_bytes() if path.is_file() else None
            return gp_asset_metrics(raw)

        diff.update(differences(gp_asset(base), gp_asset(None)))

        street_before, street_after = (
            street_sales_metrics(read("core", rev), read("search", rev), read("onstreet", rev)) for rev in (base, None)
        )
        diff.update(differences(street_before, street_after))
        # Search-only edits can change a visitor's area or ward without touching core positions.
        links = (references(read("core", rev), read("search", rev)) for rev in (base, None))
        diff.update(differences(*links))

        # Older snapshots can predate this additive asset. Once present, a
        # missing file is a removal, not permission to skip the comparison.
        def indicators(revision, prefix=prefix):
            path = f"site/data/{prefix}indicators.js"
            exists = bool(subprocess.check_output(["git", "ls-tree", revision, "--", path])) if revision else Path(path).exists()
            return indicator_metrics(read("indicators", revision)) if exists else {}

        diff.update(differences(indicators(base), indicators(None)))
        # Standalone official source assets must trigger the same release gate.
        domains = (optional_asset(read("deprivation-domains", rev, optional=True), "deprivationDomains") for rev in (base, None))
        diff.update(differences(*domains))

        diff.update(differences(bus_asset_metrics(prefix, base), bus_asset_metrics(prefix, None)))

        # EPC is one shared asset covering both boroughs and England.
        def epc(revision):
            path = "site/data/epc.js"
            exists = bool(subprocess.check_output(["git", "ls-tree", revision, "--", path])) if revision else Path(path).exists()
            return {("epc", "city"): read("epc", revision)} if exists else {}

        if not prefix:
            diff.update(differences(epc(base), epc(None)))

        def attendance(revision, prefix=prefix):
            path = f"site/data/{prefix}attendance.js"
            exists = bool(subprocess.check_output(["git", "ls-tree", revision, "--", path])) if revision else Path(path).exists()
            return attendance_metrics(read("attendance", revision)) if exists else {}

        diff.update(differences(attendance(base), attendance(None)))

        if not prefix:

            def fly_tipping_data(revision):
                path = "site/data/fly-tipping.js"
                exists = (
                    bool(subprocess.check_output(["git", "ls-tree", revision, "--", path])) if revision else Path(path).exists()
                )
                return {("flyTipping", "city"): read("fly-tipping", revision)} if exists else {}

            diff.update(differences(fly_tipping_data(base), fly_tipping_data(None)))

        if not prefix:

            def hpi_data(revision):
                path = "site/data/hpi-benchmark.js"
                exists = (
                    bool(subprocess.check_output(["git", "ls-tree", revision, "--", path])) if revision else Path(path).exists()
                )
                return optional_asset(read("hpi-benchmark", revision) if exists else None, "hpi")

            diff.update(differences(hpi_data(base), hpi_data(None)))

        if not prefix:

            def winter_fuel(revision, read=read):
                path = "site/data/winter-fuel.js"
                exists = (
                    bool(subprocess.check_output(["git", "ls-tree", revision, "--", path])) if revision else Path(path).exists()
                )
                return {("winterFuel", "city"): read("winter-fuel", revision)} if exists else {}

            diff.update(differences(winter_fuel(base), winter_fuel(None)))
        if diff:
            changes[prefix.rstrip("/") or "liverpool"] = diff
    return changes


def verify(evidence, changes):
    if evidence.get("changes") != changes:
        raise ValueError("Unexpected snapshot changes. Review the code and value differences against the current base.")
    if not evidence.get("source") or not evidence.get("vintage") or not evidence.get("tests"):
        raise ValueError("Supply source, vintage and independent source tests")
    if not re.fullmatch(r"[0-9a-f]{64}", evidence.get("sha256", "")):
        raise ValueError("Supply the SHA-256 digest of the source input")
    for test in evidence["tests"]:
        if not re.fullmatch(r"tests/test_\w+\.py::test_\w+", test):
            raise ValueError(f"Expected a pytest function: {test}")
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "audit.xml"
        subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *evidence["tests"]], check=True)
        cases = ET.parse(report).findall(".//testcase")
        if not cases or any(case.find("skipped") is not None for case in cases):
            raise ValueError("Source audit requires passing tests with no skips")


if __name__ == "__main__":
    changes = compare(sys.argv[1])
    if "--report" in sys.argv:
        print(json.dumps(changes, indent=2, sort_keys=True))
    elif changes:
        if not AUDIT.is_file():
            raise SystemExit(f"Missing {AUDIT}. See Reviewing generated figures in CONTRIBUTING.md")
        verify(json.loads(AUDIT.read_text()), changes)
