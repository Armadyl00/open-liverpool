"""Compare integrated core, facts and food with the PR base, by geography and public identifiers."""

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
    result = {("links.ward", a["c"]): wards[a["w"]]["c"] for a in areas}
    for entry in search["postcodes"].split():
        postcode, index, *override = entry.split(":")
        area = areas[int(index)]
        ward = wards[int(override[0]) if override else area["w"]]
        result["links.postcode", postcode] = [area["c"], ward["c"]]
    for row, (_, indices) in enumerate(search["streets"]):
        result["links.street", str(row)] = [areas[i]["c"] for i in indices]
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


def compare(base):
    changes = {}
    for prefix in ("", "sefton/"):

        def read(name, revision, prefix=prefix):
            path = Path(f"site/data/{prefix}{name}.js")
            text = subprocess.check_output(["git", "show", f"{revision}:{path}"]).decode() if revision else path.read_text()
            return json.loads(text[text.index(",") + 1 : text.rindex(")")])

        before, after = (metrics(read("core", rev), read("facts", rev)) for rev in (base, None))
        diff = differences(before, after)
        food_before, food_after = (food_metrics(read("food", rev), read("onstreet", rev)) for rev in (base, None))
        diff.update(differences(food_before, food_after))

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
        if any(key.startswith("position.") for key in diff):
            links = (references(read("core", rev), read("search", rev)) for rev in (base, None))
            diff.update(differences(*links))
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
