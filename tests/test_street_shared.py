"""Shared-area sales independently recounted from the exact published HMLR release."""

import hashlib
import json
from types import SimpleNamespace

import facts
import pytest
from playwright.sync_api import expect
from test_data import ROOT, data

pytest_plugins = ["test_site"]


def test_street_shared_source_receipt():
    receipt = json.loads((ROOT / "tests/street-shared-source-audit.json").read_text())
    sales = json.loads((ROOT / "tests/sales-source-audit.json").read_text())
    assert receipt["publication_date"] == "2026-12-30"
    assert receipt["window"] == ["2023-10-01", "2026-10-01"]
    assert set(receipt["annual"]) == {"2023", "2024", "2025", "2026"}
    assert all(receipt["annual"][year] == sales["annual"][year] for year in receipt["annual"])
    for borough, prefix, expected in zip(("Liverpool", "Sefton"), ("", "sefton/"), receipt["aggregate_summary"], strict=True):
        core, search, rows, asset = (data(prefix + name) for name in ("core", "search", "onstreet", "streetshared"))
        source = receipt["assets"][borough]
        assert asset["publication"] == data(prefix + "facts")["salesPublication"] == receipt["publication_date"]
        assert set(asset) == {"schemaVersion", "publication", "period", "baselineSha256", "unassigned"}
        assert asset["schemaVersion"] == 1 and asset["period"] == "October 2023 to September 2026"
        assert hashlib.sha256((ROOT / f"site/data/{prefix}streetshared.js").read_bytes()).hexdigest() == source["sha256"]
        values = [[a["c"] for a in core["areas"]], search["streets"], [[r[0], r[1], *r[3:]] for r in rows]]
        digest = hashlib.sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        assert digest == asset["baselineSha256"] == source["baselineSha256"]
        assert len(rows) == len(search["streets"]) == expected["rows"]
        assert sum(r[0] for r in rows) == expected["direct"]
        refs = source["removed_reference_rows"]
        assert len(refs) == expected["reference_rows"]
        assert all(rows[i][0] == 0 and rows[i][1] is None and rows[j][0] > 0 for i, j, _ in refs)
        assert asset["unassigned"] == source["shared_cohorts"]
        assert len(asset["unassigned"]) == expected["unassigned_groups"]
        assert sum(row[0] for _, _, row in asset["unassigned"]) == expected["unassigned"]
        for area, candidates, row in asset["unassigned"]:
            assert len(set(candidates)) == len(candidates) >= 2
            assert all(area in search["streets"][i][1] for i in candidates)
            assert row[0] > 0 and 0 <= row[3] <= row[0] and row[2] is None
        assert (
            sum(expected[k] for k in ("direct", "unassigned", "unmatched_name_or_area", "unmapped_postcode"))
            == expected["residential_input"]
        )


def test_unassigned_sales_do_not_change_direct_section_counts(monkeypatch):
    city = SimpleNamespace(
        streets=[("Higher Lane", [0, 1, 2]), ("Higher Lane", [2]), ("Higher Lane", [2])],
        areas=[{"c": f"X{i}"} for i in range(3)],
        directory={"places": []},
        find=lambda code: (int(code[1:]), 0),
    )

    def sale(area, price, category="A", kind="T"):
        return {
            "street": "HIGHER LANE",
            "postcode": f"X{area}",
            "price": str(price),
            "date": facts.NOW[0],
            "category": category,
            "type": kind,
            "number": "1",
        }

    rows = [sale(0, 200000), sale(1, 250000), sale(2, 100000), sale(2, 120000, "B"), sale(2, 999999, "B", "O")]
    monkeypatch.setattr(facts, "rows", lambda name: rows if name == "sales.csv" else [])
    facts.on_street(city)
    assert city.on_street == [[2, 225000, None, 2, False, 0], [0, None, None, 0, False, 0], [0, None, None, 0, False, 0]]
    asset = facts.street_shared_asset(city, "2026-12-30")
    assert asset["unassigned"] == [[2, [0, 1, 2], [2, 100000, None, 1, False, 0]]]
    assert city.on_street[1][0] == city.on_street[2][0] == 0
    city.on_street[0][2] = 72
    assert facts.street_shared_asset(city, "2026-12-30") == asset


@pytest.mark.parametrize(
    "route,amount,count",
    [
        ("#/area/E01006659?street=Higher+Lane&section=E01006659&show=price", "£141,000", "6 residential sales"),
        ("#/sefton/area/E01006943?street=St+Michaels+Road&show=price", "£410,000", "9 residential sales"),
        ("#/sefton/area/E01007006?street=Chesnut+Grove&show=price", "£172,000", "1 residential sale"),
    ],
)
def test_shared_area_sales_not_zero_or_assigned_to_a_section(visit, base, route, amount, count):
    page = visit(route, base=base, width=375)
    box = page.locator(".onstreet")
    expect(box).to_contain_text("Shared-area sales")
    expect(box).to_contain_text(amount)
    expect(box).to_contain_text(count)
    expect(box).to_contain_text("No individual section assigned")
    expect(box).not_to_contain_text("No sales matched")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    expect(box).to_contain_text(amount)


def test_compare_shared_area_sales_are_not_additional_section_counts(visit):
    page = visit(
        "#/compare/E01006659/E01006659?a=Higher+Lane&b=Higher+Lane&section0=E01006659&section1=E01006652.E01006654.E01006659&show=price"
    )
    cards = page.locator(".street-price")
    expect(cards).to_have_count(2)
    for i in range(2):
        expect(cards.nth(i)).to_contain_text("Shared-area sales")
        expect(cards.nth(i)).to_contain_text("£141,000")
        expect(cards.nth(i)).to_contain_text("Not an additional section count")
    expect(cards.nth(0)).not_to_contain_text("£225,000")
    expect(cards.nth(1)).to_contain_text("£225,000")


def test_wrong_shared_asset_keeps_independent_scope_without_inventing_values(browser, server):
    page = browser.new_page()
    source = data("sefton/streetshared")
    text = (ROOT / "site/data/sefton/streetshared.js").read_text()
    page.route(
        "**/data/sefton/streetshared.js",
        lambda route: route.fulfill(body=text.replace(source["baselineSha256"], "0" * 64), content_type="text/javascript"),
    )
    try:
        page.goto(server + "#/sefton/area/E01006943?street=St+Michaels+Road")
        box = page.locator(".onstreet")
        expect(box).to_contain_text("No sales independently matched")
        expect(box).to_contain_text("Shared-area sales detail unavailable")
        expect(box).not_to_contain_text("£410,000")
        expect(box).not_to_contain_text("£747,500")  # the old inherited reference never returns
    finally:
        page.close()
