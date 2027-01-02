"""The food-only rebuild cannot rewrite unrelated facts or partially install an output."""

import copy
import json
from types import SimpleNamespace

import pytest
import refresh_food


def test_food_only_merge_updates_only_food():
    before = {
        "city": dict.fromkeys(refresh_food.CITY_FIELDS, 1) | {"foodDate": "2026-12-30", "sold": 123},
        "areas": [dict.fromkeys(refresh_food.AREA_FIELDS, 1) | {"price": 456}],
        "wards": [dict.fromkeys(refresh_food.WARD_FIELDS, 1) | {"population": 789}],
        "markets": ["unchanged"],
    }
    new = {
        "city": dict.fromkeys(refresh_food.CITY_FIELDS, 2) | {"foodDate": "2027-01-01"},
        "areas": [dict.fromkeys(refresh_food.AREA_FIELDS, 2)],
        "wards": [dict.fromkeys(refresh_food.WARD_FIELDS, 2)],
    }
    updated = refresh_food.merge_food(copy.deepcopy(before), new)
    assert updated["city"]["sold"] == 123
    assert updated["areas"][0]["price"] == 456
    assert updated["wards"][0]["population"] == 789
    assert updated["markets"] == before["markets"]
    for level in new:
        if level == "city":
            assert all(updated[level][k] == v for k, v in new[level].items())
        else:
            assert all(updated[level][0][k] == v for k, v in new[level][0].items())
    with pytest.raises(ValueError, match="Unexpected food field"):
        refresh_food.merge_food(copy.deepcopy(before), new | {"city": new["city"] | {"sold": 999}})
    with pytest.raises(ValueError, match="Older food"):
        refresh_food.merge_food(copy.deepcopy(before), new | {"city": new["city"] | {"foodDate": "2026-12-01"}})


@pytest.mark.parametrize("problem", ["coordinate", "ward", "origin", "coverage"])
def test_food_refresh_rejects_changed_published_postcodes(monkeypatch, problem):
    city = SimpleNamespace(postcodes={"A": (0, 0), "B": (0, 1)}, shapes=[None], wards=[{"c": "one"}, {"c": "two"}])
    points = {"A": (1000, 2000), "B": (1003, 2004)}
    mapped = {"A": (0, "one"), "B": (0, "two")}
    origin = refresh_food.build.ORIGIN
    packed = "000000003004"
    monkeypatch.setattr(refresh_food.build, "postcode_points", lambda: points)
    monkeypatch.setattr(refresh_food.build, "postcodes", lambda _: mapped)
    monkeypatch.setattr(refresh_food.facts, "built", lambda name: {"origin": origin} if name == "core" else packed)
    refresh_food.checked_postcodes(city)
    if problem == "coordinate":
        points["B"] = (1004, 2004)
    elif problem == "ward":
        mapped["B"] = (0, "one")
    elif problem == "origin":
        origin = (0, 0)
    else:
        points["C"] = (1000, 2000)
    with pytest.raises(ValueError):
        refresh_food.checked_postcodes(city)


def test_staging_failure_leaves_no_snapshot(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    for name in refresh_food.INPUTS:
        (raw / name).write_text("fixture")
    body = (
        "<root><Header><ExtractDate>2026-01-01</ExtractDate></Header>"
        "<EstablishmentDetail><RatingValue>AwaitingInspection</RatingValue></EstablishmentDetail></root>"
    )
    for name in ("Liverpool", "Sefton"):
        (raw / f"food_{name}.xml").write_text(body)
    (raw / "food_cities.json").write_text(
        json.dumps({name: [1, 1, 0, "2026-01-01"] for name in refresh_food.fetch.FOOD_COMPARED})
    )
    monkeypatch.setattr(refresh_food.fetch, "validate_source", lambda _: None)
    output = tmp_path / "snapshot"
    calls = []

    def step(args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("fake second borough failure")

    monkeypatch.setattr(refresh_food.subprocess, "run", step)
    baseline = {name: refresh_food.digest(raw / name) for name in refresh_food.INPUTS}
    with pytest.raises(RuntimeError, match="fake second borough"):
        refresh_food.stage_food(raw, output)
    assert len(calls) == 2
    assert not output.exists()
    assert baseline == {name: refresh_food.digest(raw / name) for name in refresh_food.INPUTS}


def test_download_records_every_official_source_and_never_overwrites(tmp_path, monkeypatch):
    output = tmp_path / "sources"
    monkeypatch.setattr(refresh_food.fetch, "get", lambda url, **kwargs: SimpleNamespace(content=url.encode()))
    monkeypatch.setattr(refresh_food.fetch, "validate_source", lambda _: None)

    def food(path, audit):
        path.write_text("{}")
        for name in refresh_food.fetch.FOOD_COMPARED:
            audit[name] = {"url": "https://example.invalid", "sha256": name}

    monkeypatch.setattr(refresh_food.fetch, "food", food)
    refresh_food.download(output)
    receipt = json.loads((output / "food-source-receipt.json").read_text())
    assert set(receipt["fsa"]) == set(refresh_food.fetch.FOOD_COMPARED)
    assert set(receipt["geography"]) == set(refresh_food.INPUTS[:3])
    for name, detail in receipt["geography"].items():
        assert detail["sha256"] == refresh_food.digest(output / name)
    with pytest.raises(ValueError, match="new raw-input"):
        refresh_food.download(output)
