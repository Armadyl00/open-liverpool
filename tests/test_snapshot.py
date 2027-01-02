import pytest
from snapshot import differences, metrics


def sample():
    core = {"areas": [{"c": "A", "w": 0}, {"c": "B", "w": 0}], "wards": [{"c": "W"}]}
    facts = {"areas": [{"n": None}, {"n": 0}], "wards": [{"ages": {"old": 10}}], "city": {"count": 1}}
    return core, facts


def test_align_by_code():
    core, facts = sample()
    old = metrics(core, facts)
    core["areas"].reverse()
    facts["areas"].reverse()
    assert differences(old, metrics(core, facts))["position.areas"]["changed"] == ["A", "B"]
    old = metrics(core, facts)
    facts["areas"][1].pop("n")
    facts["wards"][0]["ages"] = {}
    facts["city"]["count"] = 0
    changes = differences(old, metrics(core, facts))
    assert set(changes) == {"facts.areas.n", "facts.wards.ages", "facts.city.count"}
    assert changes["facts.areas.n"]["removed"] == ["A"]
    facts["areas"][1]["n"] = 0
    assert differences(old, metrics(core, facts))["facts.areas.n"]["changed"] == ["A"]


def test_incomplete_or_duplicate_geography():
    core, facts = sample()
    core["areas"][1]["c"] = "A"
    with pytest.raises(ValueError, match="Duplicate"):
        metrics(core, facts)
    facts["areas"].pop()
    with pytest.raises(ValueError):
        metrics(core, facts)


def test_audit_rejects_unreviewed_values_and_missing_evidence():
    from snapshot import verify

    core, facts = sample()
    old = metrics(core, facts)
    facts["city"]["count"] = 2
    approved = differences(old, metrics(core, facts))
    facts["city"]["count"] = 3
    with pytest.raises(ValueError, match="Unexpected"):
        verify({"changes": approved}, differences(old, metrics(core, facts)))
    with pytest.raises(ValueError, match="source"):
        verify({"changes": approved}, approved)


def test_audit_rejects_skipped_tests(monkeypatch):
    import snapshot

    def skip(args, check):
        report = next(arg.split("=", 1)[1] for arg in args if arg.startswith("--junitxml="))
        snapshot.Path(report).write_text("<testsuite><testcase><skipped/></testcase></testsuite>")

    monkeypatch.setattr(snapshot.subprocess, "run", skip)
    evidence = {"changes": {}, "source": "ONS", "vintage": "2021", "sha256": "a" * 64, "tests": ["tests/test_data.py::test_x"]}
    with pytest.raises(ValueError, match="no skips"):
        snapshot.verify(evidence, {})


@pytest.mark.parametrize("level", ["areas", "wards"])
def test_positional_references(level):
    from snapshot import references

    core, facts = sample()
    core["wards"].append({"c": "X"})
    facts["wards"].append({})
    for i, row in enumerate(core["areas"]):
        row["w"] = i
    search = {"postcodes": "P:0 Q:1:0", "streets": [["Road", [0, 1]]]}
    before = references(core, search)
    old = metrics(core, facts)
    core[level].reverse()
    facts[level].reverse()
    assert f"position.{level}" in differences(old, metrics(core, facts))
    assert references(core, search) != before
    if level == "areas":
        search = {"postcodes": "P:1 Q:0:0", "streets": [["Road", [1, 0]]]}
    else:
        for row in core["areas"]:
            row["w"] = 1 - row["w"]
        search["postcodes"] = "P:0 Q:1:1"
    assert references(core, search) == before


def test_boolean_is_not_a_numeric_count():
    key = ("facts.areas.count", "A")
    assert differences({key: [0]}, {key: [False]})


def test_school_snapshot_by_urn():
    core, facts = sample()
    facts["schools"] = [{"urn": "A", "eligible": 0}, {"urn": "B", "eligible": 5}]
    old = metrics(core, facts)
    facts["schools"].reverse()
    assert differences(old, metrics(core, facts)) == {}
    facts["schools"][1].pop("eligible")
    assert differences(old, metrics(core, facts))["facts.schools"]["changed"] == ["A"]
    facts["schools"].append({"urn": "A"})
    with pytest.raises(ValueError, match="Duplicate school"):
        metrics(core, facts)


def test_food_snapshot_binds_visible_ids_and_postcode_locations():
    from snapshot import food_metrics

    source = {
        "date": "2027-01-01",
        "locationVersion": 1,
        "places": [["A", 5, "", 1], ["B", 3, "", 2]],
        "locations": {"1": [1, 2]},
        "postcodeLocations": {"L11AA": [3, 4]},
    }
    old = food_metrics(source, [[1, 100000, 2, 1]])
    source["places"].reverse()
    assert not differences(old, food_metrics(source, [[1, 100000, 2, 1]]))
    source["places"][0][1] = 4
    source["locations"]["1"][0] = 9
    source["postcodeLocations"]["L11AA"][0] = 0
    changed = differences(old, food_metrics(source, [[1, 100000, 3, 1]]))
    assert set(changed) == {"food.places", "food.locations", "food.postcodeLocations", "onstreet.food"}
    assert changed["food.places"]["changed"] == ["2"]
    source["locations"]["10"] = [0, 1]
    with pytest.raises(ValueError, match="without public food record"):
        food_metrics(source, [])


def test_gp_appointments_asset_binds_added_changed_removed():
    from snapshot import gp_asset_metrics

    missing, old, new = map(gp_asset_metrics, (None, b"old", b"new"))
    assert differences(missing, old)["gpappointments.asset"]["added"] == ["city"]
    assert differences(old, new)["gpappointments.asset"]["changed"] == ["city"]
    assert differences(old, missing)["gpappointments.asset"]["removed"] == ["city"]
    assert differences(old, old) == {}


@pytest.mark.parametrize("value", ["P:-1", "P:2", "P:01", "P:0:-1", "P:0:1", "P:0:0:0", "P:0 P:1", "P:0 ", ":0"])
def test_invalid_postcode_references_fail(value):
    from snapshot import references

    core, _ = sample()
    with pytest.raises(ValueError, match="postcode mapping|geography index"):
        references(core, {"postcodes": value, "streets": []})


def test_postcode_ward_override_and_sequence():
    from snapshot import references

    core, _ = sample()
    core["wards"].append({"c": "X"})
    search = {"postcodes": "P:0:1 Q:1", "streets": []}
    old = references(core, search)
    assert old["links.postcode", "P"] == ["A", "X"]
    assert old["links.postcode", "Q"] == ["B", "W"]
    # Ward overrides remain independent of the area default.
    search["postcodes"] = "P:0 Q:1"
    change = differences(old, references(core, search))
    assert set(change) == {"links.postcode"} and change["links.postcode"]["changed"] == ["P"]
    # Identical meanings at different positions still change which point and flood-risk row is used.
    search["postcodes"] = "Q:1 P:0:1"
    change = differences(old, references(core, search))
    assert set(change) == {"position.postcodes"} and change["position.postcodes"]["changed"] == ["P", "Q"]


def test_compare_checks_search_only_changes_in_both_boroughs(tmp_path, monkeypatch):
    import json
    import subprocess

    from snapshot import compare

    core, facts = sample()
    core["wards"].append({"c": "X"})
    facts["wards"].append({})
    search = {"postcodes": "P:0 Q:1:1", "streets": [["Road", [0]]]}
    monkeypatch.chdir(tmp_path)

    def write(prefix, name, value):
        path = tmp_path / "site/data" / (prefix + name + ".js")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("OL.data(" + json.dumps(prefix + name) + "," + json.dumps(value) + ");", encoding="utf-8")

    for prefix in ("", "sefton/"):
        for name, value in {
            "core": core,
            "facts": facts,
            "search": search,
            "onstreet": [[0, None, 0, 0, False, 0]],
            "food": {"places": []},
        }.items():
            write(prefix, name, value)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "site/data"], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    assert compare("HEAD") == {}
    # New separately loaded official assets must trigger the same release gate.
    domains = {"year": 2025, "areas": {"A": {"overall": [100, 1], "domains": [[200, 1]]}}}
    write("", "deprivation-domains", domains)
    report = compare("HEAD")
    assert set(report["liverpool"]) == {"deprivationDomains"}
    assert report["liverpool"]["deprivationDomains"]["added"] == ["city"]
    domains["areas"]["A"]["domains"][0][0] = 201
    write("", "deprivation-domains", domains)
    changed = compare("HEAD")
    assert changed["liverpool"]["deprivationDomains"]["sha256"] != report["liverpool"]["deprivationDomains"]["sha256"]
    (tmp_path / "site/data/deprivation-domains.js").unlink()

    # Shared EPC must be checked once, including values for Sefton and source metadata.
    epc = {"areas": {"A": [71, 6303]}, "boroughs": {"Liverpool": [71, 6303], "Sefton": [69, 5311]}, "source": {"year": 2026}}
    write("", "epc", epc)
    report = compare("HEAD")
    assert set(report) == {"liverpool"} and set(report["liverpool"]) == {"epc"}
    assert report["liverpool"]["epc"]["added"] == ["city"]
    epc["boroughs"]["Sefton"][1] = 5312
    write("", "epc", epc)
    changed = compare("HEAD")
    assert changed["liverpool"]["epc"]["sha256"] != report["liverpool"]["epc"]["sha256"]
    epc["source"]["year"] = 2027
    write("", "epc", epc)
    assert compare("HEAD")["liverpool"]["epc"]["sha256"] != changed["liverpool"]["epc"]["sha256"]
    (tmp_path / "site/data/epc.js").unlink()

    fly_tipping = {"boroughs": {"Liverpool": [[20300, 508961, 399]], "Sefton": [[4110, 286281, 144]]}, "source": {"year": 2026}}
    write("", "fly-tipping", fly_tipping)
    report = compare("HEAD")
    assert set(report) == {"liverpool"} and set(report["liverpool"]) == {"flyTipping"}
    assert report["liverpool"]["flyTipping"]["added"] == ["city"]
    fly_tipping["boroughs"]["Sefton"][0][0] = 4111
    write("", "fly-tipping", fly_tipping)
    changed = compare("HEAD")
    assert changed["liverpool"]["flyTipping"]["sha256"] != report["liverpool"]["flyTipping"]["sha256"]
    fly_tipping["source"]["year"] = 2027
    write("", "fly-tipping", fly_tipping)
    assert compare("HEAD")["liverpool"]["flyTipping"]["sha256"] != changed["liverpool"]["flyTipping"]["sha256"]
    (tmp_path / "site/data/fly-tipping.js").unlink()

    winter_fuel = {
        "boroughs": {"Liverpool": {"recipients": [73285]}, "Sefton": {"recipients": [62714]}},
        "sources": [{"winter": "2025-26"}],
    }
    write("", "winter-fuel", winter_fuel)
    report = compare("HEAD")
    assert set(report) == {"liverpool"} and set(report["liverpool"]) == {"winterFuel"}
    assert report["liverpool"]["winterFuel"]["added"] == ["city"]
    winter_fuel["boroughs"]["Sefton"]["recipients"][0] = 62715
    write("", "winter-fuel", winter_fuel)
    changed = compare("HEAD")
    assert changed["liverpool"]["winterFuel"]["sha256"] != report["liverpool"]["winterFuel"]["sha256"]
    winter_fuel["sources"][0]["winter"] = "2026-27"
    write("", "winter-fuel", winter_fuel)
    assert compare("HEAD")["liverpool"]["winterFuel"]["sha256"] != changed["liverpool"]["winterFuel"]["sha256"]
    (tmp_path / "site/data/winter-fuel.js").unlink()
    assert compare("HEAD") == {}
    # No core change; Liverpool changes an area, Sefton changes just the ward override.
    write("", "search", {"postcodes": "P:1 Q:1:1", "streets": search["streets"]})
    write("sefton/", "search", {"postcodes": "P:0 Q:1", "streets": search["streets"]})
    report = compare("HEAD")
    assert set(report["liverpool"]) == set(report["sefton"]) == {"links.postcode"}
    assert report["liverpool"]["links.postcode"]["changed"] == ["P"]
    assert report["sefton"]["links.postcode"]["changed"] == ["Q"]
    # Swapping positions does not change the mappings but still changes sidecar association.
    write("", "search", {"postcodes": "Q:1:1 P:0", "streets": search["streets"]})
    write("sefton/", "search", search)
    report = compare("HEAD")
    assert set(report) == {"liverpool"} and set(report["liverpool"]) == {"position.postcodes"}
    assert report["liverpool"]["position.postcodes"]["changed"] == ["P", "Q"]

    for prefix in ("", "sefton/"):
        write(prefix, "search", search)
        write(prefix, "indicators", {"rent": [922], "schools": {"1": {"ks2": 60}}, "areas": {"A": [10]}})
    report = compare("HEAD")
    assert set(report["liverpool"]) == set(report["sefton"]) == {"indicators.rent", "indicators.schools", "indicators.areas"}
    subprocess.run(["git", "add", "site/data"], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "indicators",
        ],
        check=True,
    )
    write("", "indicators", {"rent": [999], "schools": {"1": {"ks2": 61}}, "areas": {"A": [10]}})
    (tmp_path / "site/data/sefton/indicators.js").unlink()
    report = compare("HEAD")
    assert set(report["liverpool"]) == {"indicators.rent", "indicators.schools"}
    assert report["liverpool"]["indicators.schools"]["changed"] == ["1"]
    assert report["sefton"]["indicators.areas"]["removed"] == ["A"]


@pytest.mark.parametrize("field,value", [(0, 13), (1, 1600000), (3, 10), (4, True), (5, 1)])
def test_snapshot_binds_every_street_sale_field(field, value):
    from snapshot import street_sales_metrics

    core, _ = sample()
    search = {"streets": [["Walton Hall Avenue", [0]], ["Walton Hall Avenue", [0]]]}
    rows = [[12, 160000, 1, 9, False, 0], [1, 100000, 0, 1, False, 0]]
    before = street_sales_metrics(core, search, rows)
    assert len(before) == 2  # identical names and area references still have distinct row keys
    rows[0][field] = value
    changed = differences(before, street_sales_metrics(core, search, rows))
    assert set(changed) == {"onstreet.sales"}
    assert changed["onstreet.sales"]["changed"] == ["0"]
    assert len(changed["onstreet.sales"]["sha256"]) == 64


def test_snapshot_street_sale_identity_and_count():
    from snapshot import street_sales_metrics

    core, _ = sample()
    search = {"streets": [["Road", [0]]]}
    rows = [[12, 160000, 1, 9, False, 0]]
    old = street_sales_metrics(core, search, rows)
    search["streets"][0][1] = [1]
    assert differences(old, street_sales_metrics(core, search, rows))["onstreet.sales"]["changed"] == ["0"]
    search["streets"][0][0] = "Other Road"
    assert differences(old, street_sales_metrics(core, search, rows))["onstreet.sales"]["changed"] == ["0"]
    # Food has its own independently checked metric.
    search["streets"] = [["Road", [0]]]
    rows[0][2] = 9
    assert not differences(old, street_sales_metrics(core, search, rows))
    with pytest.raises(ValueError):
        street_sales_metrics(core, search, [])


def test_compare_catches_street_price_only_change_in_both_boroughs(tmp_path, monkeypatch):
    import json
    import subprocess

    from snapshot import compare

    core, facts = sample()
    search = {"streets": [["Road", [0]]], "postcodes": "P:0"}
    street = [[12, 160000, 1, 9, False, 0]]
    monkeypatch.chdir(tmp_path)

    def write(prefix, name, value):
        path = tmp_path / "site/data" / (prefix + name + ".js")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("OL.data(" + json.dumps(prefix + name) + "," + json.dumps(value) + ");", encoding="utf-8")

    for prefix in ("", "sefton/"):
        for name, value in {"core": core, "facts": facts, "search": search, "onstreet": street, "food": {"places": []}}.items():
            write(prefix, name, value)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "site/data"], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    assert compare("HEAD") == {}
    for prefix in ("", "sefton/"):
        write(prefix, "onstreet", [[12, 1600000, 1, 9, False, 0]])
    report = compare("HEAD")
    assert set(report) == {"liverpool", "sefton"}
    for changes in report.values():
        assert set(changes) == {"onstreet.sales"}
        assert changes["onstreet.sales"]["changed"] == ["0"]


def test_indicator_snapshot_binds_areas_schools_and_rents():
    from snapshot import indicator_metrics

    source = {
        "rent": [922, 692, 846, 975, 1307],
        "areas": {"A": [12.7, 7.2, 400, 300, 200]},
        "schools": {"104516": {"ks2": 55, "absence": 4.9}, "104517": {}},
    }
    old = indicator_metrics(source)
    source["rent"][0] += 1
    source["areas"]["A"][0] += 0.1
    source["schools"]["104516"]["ks2"] = 56
    source["schools"]["104517"]["absence"] = 0
    changes = differences(old, indicator_metrics(source))
    assert set(changes) == {"indicators.rent", "indicators.areas", "indicators.schools"}
    assert changes["indicators.areas"]["changed"] == ["A"]
    assert changes["indicators.schools"]["changed"] == ["104516", "104517"]
    assert differences({}, old)["indicators.schools"]["added"] == ["104516", "104517"]
    assert differences(old, {})["indicators.schools"]["removed"] == ["104516", "104517"]


def test_bus_asset_digest_add_change_remove(tmp_path, monkeypatch):
    import hashlib
    import subprocess

    from snapshot import bus_asset_metrics

    monkeypatch.chdir(tmp_path)
    (tmp_path / "site/data/sefton").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    assert bus_asset_metrics("", "HEAD") == bus_asset_metrics("sefton/", "HEAD") == {}
    assert bus_asset_metrics("", None) == bus_asset_metrics("sefton/", None) == {}
    assets = {
        "bus-summary": b'OL.data("bus-summary",{});\n',
        "bus-postcodes": b'OL.data("bus-postcodes",{});\n',
        "sefton/bus-postcodes": b'OL.data("sefton/bus-postcodes",{});\n',
    }
    for name, raw in assets.items():
        (tmp_path / "site/data" / (name + ".js")).write_bytes(raw)
    local = bus_asset_metrics("", None)
    sefton = bus_asset_metrics("sefton/", None)
    assert local == {("bus.asset", n): hashlib.sha256(assets[n]).hexdigest() for n in ("bus-summary", "bus-postcodes")}
    assert sefton == {("bus.asset", "sefton/bus-postcodes"): hashlib.sha256(assets["sefton/bus-postcodes"]).hexdigest()}
    assert differences(bus_asset_metrics("", "HEAD"), local)["bus.asset"]["added"] == ["bus-postcodes", "bus-summary"]
    subprocess.run(["git", "add", "site/data"], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "bus fixture",
        ],
        check=True,
    )
    assert bus_asset_metrics("", "HEAD") == local and bus_asset_metrics("sefton/", "HEAD") == sefton
    (tmp_path / "site/data/bus-summary.js").write_bytes(assets["bus-summary"] + b" ")
    (tmp_path / "site/data/sefton/bus-postcodes.js").unlink()
    assert differences(bus_asset_metrics("", "HEAD"), bus_asset_metrics("", None))["bus.asset"]["changed"] == ["bus-summary"]
    assert differences(bus_asset_metrics("sefton/", "HEAD"), bus_asset_metrics("sefton/", None))["bus.asset"]["removed"] == [
        "sefton/bus-postcodes"
    ]
