"""Regression tests for transaction-month CPI adjustment of repeat-sale price changes."""

import datetime
import json
import statistics

import facts
import periods


class FakeCity:
    """Minimal stand-in for facts.City covering a single ward."""

    def __init__(self, postcodes):
        self.postcodes = postcodes
        self.out = {"city": {}, "wards": [{}]}

    def find(self, postcode):
        return self.postcodes.get(postcode)

    def everywhere(self):
        yield "city", self.out["city"]
        yield ("ward", 0), self.out["wards"][0]


def _make_sales_rows():
    """Two homes with identical +50% nominal change, sold in different CPI months."""
    return [
        # Home A: bought 2014-01 (CPI 100) for £100k, sold 2024-01 (CPI 125) for £150k -> real +20%
        {
            "category": "A",
            "type": "T",
            "postcode": "L1 1AA",
            "number": "1",
            "flat": "",
            "street": "OAK ST",
            "new": "N",
            "date": "2014-01-15",
            "price": "100000",
        },
        {
            "category": "A",
            "type": "T",
            "postcode": "L1 1AA",
            "number": "1",
            "flat": "",
            "street": "OAK ST",
            "new": "N",
            "date": "2024-01-20",
            "price": "150000",
        },
        # Home B: bought 2014-06 (CPI 105) for £200k, sold 2024-06 (CPI 150) for £300k -> real +5%
        {
            "category": "A",
            "type": "T",
            "postcode": "L1 1AA",
            "number": "2",
            "flat": "",
            "street": "OAK ST",
            "new": "N",
            "date": "2014-06-10",
            "price": "200000",
        },
        {
            "category": "A",
            "type": "T",
            "postcode": "L1 1AA",
            "number": "2",
            "flat": "",
            "street": "OAK ST",
            "new": "N",
            "date": "2024-06-12",
            "price": "300000",
        },
    ]


def _make_cpi_months():
    months = {}
    for year in range(2005, 2027):
        for month in range(1, 13):
            months[f"{year}-{month:02}"] = 100.0
    months["2014-01"] = 100.0
    months["2024-01"] = 125.0
    months["2014-06"] = 105.0
    months["2024-06"] = 150.0
    return months


def _make_cpi_payload(values):
    return {
        "description": {"cdid": "D7BT"},
        "months": [
            {
                "date": datetime.date.fromisoformat(f"{month}-01").strftime("%Y %b"),
                "value": str(value),
            }
            for month, value in values.items()
        ],
    }


def test_different_transaction_months_give_different_real_changes(monkeypatch, tmp_path):
    monkeypatch.setattr(facts, "RAW", tmp_path)  # explicitly exercise absent CPI rather than inherited raw cache
    sample = _make_sales_rows()
    monkeypatch.setattr(facts, "rows", lambda name: iter(sample))
    monkeypatch.setattr(facts, "NOW", ("2024-01-01", "2027-01-01"))
    monkeypatch.setattr(periods, "RESOLD", [(2005, 2007), (2014, 2016), (2024, 2026)])

    cpi = _make_cpi_months()
    with_cpi = FakeCity({"L1 1AA": (0, 0)})
    facts.sold_twice(with_cpi, cpi=cpi)

    without_cpi = FakeCity({"L1 1AA": (0, 0)})
    facts.sold_twice(without_cpi, cpi=None)

    real_home_a = (150000 / 100000) / (cpi["2024-01"] / cpi["2014-01"]) - 1
    real_home_b = (300000 / 200000) / (cpi["2024-06"] / cpi["2014-06"]) - 1
    assert round(100 * real_home_a) == 20
    assert round(100 * real_home_b) == 5
    assert real_home_a != real_home_b

    expected_real_median = round(100 * statistics.median([real_home_a, real_home_b]))
    for scope in (with_cpi.out["city"], with_cpi.out["wards"][0]):
        entry = scope["twice"]["decade"]["all"]
        assert entry == [50, 2, 0, expected_real_median]

    # Nominal median, matched count, and sold-for-less count stay unchanged.
    assert without_cpi.out["city"]["twice"]["decade"]["all"] == [50, 2, 0]
    assert with_cpi.out["city"]["twice"]["decade"]["all"][:3] == without_cpi.out["city"]["twice"]["decade"]["all"]


def test_sold_twice_loads_raw_cpi_on_normal_build_path(monkeypatch, tmp_path):
    sample = _make_sales_rows()
    cpi = _make_cpi_months()
    (tmp_path / "cpi.json").write_text(json.dumps(_make_cpi_payload(cpi)), encoding="utf-8")

    monkeypatch.setattr(facts, "RAW", tmp_path)
    monkeypatch.setattr(facts, "rows", lambda name: iter(sample))
    monkeypatch.setattr(facts, "NOW", ("2024-01-01", "2027-01-01"))
    monkeypatch.setattr(periods, "RESOLD", [(2005, 2007), (2014, 2016), (2024, 2026)])

    city = FakeCity({"L1 1AA": (0, 0)})
    facts.sold_twice(city)

    real_home_a = (150000 / 100000) / (cpi["2024-01"] / cpi["2014-01"]) - 1
    real_home_b = (300000 / 200000) / (cpi["2024-06"] / cpi["2014-06"]) - 1
    expected_real_median = round(100 * statistics.median([real_home_a, real_home_b]))
    assert city.out["city"]["twice"]["decade"]["all"] == [50, 2, 0, expected_real_median]
    assert city.out["wards"][0]["twice"]["decade"]["all"] == [50, 2, 0, expected_real_median]


def test_missing_historical_cpi_month_raises(monkeypatch):
    sample = _make_sales_rows()
    monkeypatch.setattr(facts, "rows", lambda name: iter(sample))
    monkeypatch.setattr(facts, "NOW", ("2024-01-01", "2027-01-01"))
    monkeypatch.setattr(periods, "RESOLD", [(2005, 2007), (2014, 2016), (2024, 2026)])

    cpi = _make_cpi_months()
    del cpi["2014-06"]

    city = FakeCity({"L1 1AA": (0, 0)})
    try:
        facts.sold_twice(city, cpi=cpi)
    except ValueError as exc:
        assert "2014-06" in str(exc)
    else:
        raise AssertionError("Expected ValueError for missing transaction CPI month")


def test_parse_cpi_validation():
    payload = _make_cpi_payload(_make_cpi_months())
    parsed = periods.parse_cpi(payload, required_months=["2005-01", "2026-09"])
    assert parsed == {"2005-01": 100.0, "2026-09": 100.0}


def test_full_cpi_window_missing_even_if_no_pair_uses_that_month():
    import pytest

    payload = _make_cpi_payload(_make_cpi_months())
    payload["months"] = [row for row in payload["months"] if row["date"].upper() != "2005 FEB"]
    with pytest.raises(ValueError, match="2005-02"):
        periods.parse_cpi(payload, required_months=periods.repeat_cpi_months("2026-09"))


def test_all_published_repeat_groups_use_one_schema():
    from test_data import data

    for prefix in ("", "sefton/"):
        facts = data(prefix + "facts")
        groups = [
            entry for scope in [facts["city"], *facts["wards"]] for span in scope["twice"].values() for entry in span.values()
        ]
        assert len({len(x) for x in groups}) == 1
        assert all(len(x) in (3, 4) and x[1] > 0 and 0 <= x[2] <= x[1] for x in groups)
