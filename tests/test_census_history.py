"""ONS LSOA11_LSOA21_LAD22_EW_LU_v5 and Nomis KS404EW, KS402EW, TS045 and TS054."""

from test_data import data


def test_census_history():
    areas = {
        a["c"]: x
        for prefix in ("", "sefton/")
        for a, x in zip(data(prefix + "core")["areas"], data(prefix + "facts")["areas"], strict=True)
    }
    # All CHGIND=S destinations in the two authorities.
    splits = {f"E010{n}" for n in [*range(33797, 33801), *range(34396, 34401), 34402, 34403, *range(34405, 34409), 34410, 34411]}
    assert len(areas) == 493
    assert {code for code, x in areas.items() if x["census2011"] is None} == splits
    for code, cars, tenure, no_car, private, social, owned, now_cars, now_tenure in [
        ("E01006512", 799, 799, 532, 401, 220, 161, 544, 544),
        ("E01007002", 585, 585, 96, 57, 6, 514, 907, 906),
        # Complete merger of E01033749 and E01033766.
        ("E01034404", 1039 + 424, 1039 + 424, 812 + 142, 743 + 160, 228 + 25, 65 + 234, 430, 429),
    ]:
        x = areas[code]
        assert x["census2011"] == dict(
            carsBase=cars, tenureBase=tenure, nocar=no_car, private=private, social=social, owned=owned
        )
        assert (x["census"]["carsBase"], x["census"]["tenureBase"]) == (now_cars, now_tenure)


def test_whole_predecessors(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    import build
    import facts
    import pytest

    monkeypatch.setattr(build, "RAW", tmp_path)
    monkeypatch.setattr(facts, "RAW", tmp_path)
    for topic, columns in [
        ("cars", ["All categories: Car or van availability", "No cars or vans in household"]),
        ("tenure", ["All households", "Private rented", "Social rented", "Owned"]),
    ]:
        with (tmp_path / f"census2011_{topic}.csv").open("w") as f:
            print("GEOGRAPHY_CODE,CELL_NAME,OBS_VALUE", file=f)
            for code, total in [(facts.CITY, 600), ("E011", 100), ("E012", 300), ("E013", 200)]:
                for i, label in enumerate(columns):
                    print(code, label, 10 if i else total, sep=",", file=f)

    city = SimpleNamespace(areas=[{"c": c} for c in ("A", "B", "C")], out={"areas": [{}, {}, {}]})
    pairs = [("E011", "A"), ("E013", "B"), ("E013", "C"), ("E012", "A")]

    def generate():
        rows = [{"attributes": {"LSOA11CD": a, "LSOA21CD": b}} for a, b in pairs]
        (tmp_path / "lsoa_changes.json").write_text(json.dumps({"features": rows}))
        facts.census_2011(city)

    generate()
    merged, left, right = [x["census2011"] for x in city.out["areas"]]
    assert (merged["owned"], merged["tenureBase"]) == (20, 400)
    assert left is right is None
    pairs.pop()
    with pytest.raises(ValueError, match="boundary lookup"):
        generate()
