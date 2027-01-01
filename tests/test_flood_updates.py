"""Environment Agency address counts in high, medium and low risk bands."""

import pytest
import updates


@pytest.fixture
def check(monkeypatch):
    data = {
        "search": {"postcodes": "L10AA:0 L10AB:1 L10AC:1"},
        "floodrisk": [[2, 0, 0], 0, None],
        "facts": {"city": {"risk": [2, 0, 0]}},
        "sefton/search": {"postcodes": "PR81AA:0 PR81AB:0"},
        "sefton/floodrisk": [[0, 3, 4], 0],
        "sefton/facts": {"city": {"risk": [0, 3, 4]}},
    }
    monkeypatch.setattr(updates, "load", data.__getitem__)

    def run(rows):
        def download(path):
            path.write_text("Postcode,HIGH_CNT,MED_CNT,LOW_CNT,GWTR_RISK\n" + "".join(row + ",Unlikely\n" for row in rows))

        monkeypatch.setattr(updates.fetch, "flood", download)
        return updates.flood()

    return run


BASE = ["L1 0AA,2,0,0", "L1 0AB,0,0,0", "PR8 1AA,0,3,4", "PR8 1AB,0,0,0"]


def test_flood_order_and_spacing(check):
    old, new = check([row.lower().replace(" ", "") for row in reversed(BASE)])
    assert old == new


@pytest.mark.parametrize(
    "rows",
    [
        ["L1 0AA,0,0,0", "L1 0AB,2,0,0", *BASE[2:]],
        [*BASE[:2], "PR8 1AA,0,0,4", "PR8 1AB,0,3,0"],
        [*BASE[:2], "PR8 1AA,0,3,0", "PR8 1AB,0,0,4"],
        [*BASE, "L1 0AC,0,0,0"],
        BASE[:-1],
    ],
)
def test_flood_changes_with_identical_totals(check, rows):
    old, new = check(rows)
    assert old != new


def test_duplicate_flood_postcode(check):
    with pytest.raises(ValueError, match="L10AB"):
        check([*BASE, "L10AB,0,0,0"])


def test_normalise_before_filtering(tmp_path, monkeypatch):
    from types import SimpleNamespace

    body = b"Postcode,HIGH_CNT,MED_CNT,LOW_CNT,GWTR_RISK\n l1 0aa,1,0,0,Unlikely\npr8 1aa,0,2,3,Unlikely\n"
    monkeypatch.setattr(updates.fetch, "get", lambda url: SimpleNamespace(content=body))
    path = tmp_path / "flood.csv"
    updates.fetch.flood(path)
    assert path.read_text().splitlines()[1:] == ["L1 0AA,1,0,0,Unlikely", "PR8 1AA,0,2,3,Unlikely"]


def test_published_flood_coverage():
    # Environment Agency Postcodes_Risk_Assessment_All.csv, downloaded 31 December 2026.
    # Filtered CSV SHA-256 dcb564577ee8883f4d3d322f86f9d7fa012c9e9e9f797931dd2a80fcb479c409.
    for prefix, coverage, zeros, totals in [
        ("", 10239, 5540, [5066, 7045, 24870]),
        ("sefton/", 6513, 875, [28688, 8943, 18892]),
    ]:
        risks = updates.load(prefix + "floodrisk")
        assert len(risks) == len(updates.load(prefix + "search")["postcodes"].split())
        assert len(risks) - risks.count(None) == coverage
        assert risks.count(0) == zeros
        assert [sum(row[i] for row in risks if row) for i in range(3)] == totals
        assert updates.load(prefix + "facts")["city"]["risk"] == totals
