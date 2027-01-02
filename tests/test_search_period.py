from urllib.parse import parse_qs

import pytest
from playwright.sync_api import expect
from test_site import look_up

pytest_plugins = ["test_site"]


# Recounted from Category A Land Registry sales through September 2026, matched by address within borough.
@pytest.mark.parametrize(
    "borough,queries,values",
    [
        ("", ("Gwladys Street", "L4 4EJ", "County"), ((84, 30), (-19, 57), (40, 60))),
        ("sefton/", ("Sandbrook Road, Ainsdale", "PR8 3HR", "Ainsdale"), ((52, 59), (1, 68), (49, 49))),
    ],
)
@pytest.mark.parametrize("index,period", list(enumerate(("decade", "before", "whole"))))
def test_search_period(visit, borough, queries, values, index, period):
    rate, count = values[index]
    page = visit(f"#/{borough}?show=resale&period={period}")
    for query in queries:
        expect(page.locator(".headline")).to_be_visible()
        look_up(page, query)
        ward = query == queries[-1]
        result = page.locator(".sentence" if ward else "tr[data-key=resale]")
        expect(result).to_be_visible()
        assert parse_qs(page.url.split("?")[-1])["period"] == [period]
        expect(result).to_contain_text(f"{abs(rate)}%")
        if ward:
            expect(result).to_contain_text(f"typically sold for {abs(rate)}% {'less' if rate < 0 else 'more'}")
            expect(result).to_contain_text(f"{count} homes")
        page.go_back()
        expect(page.locator(".headline")).to_be_visible()
        page.go_forward()
        expect(result).to_contain_text(f"{abs(rate)}%")
        page.go_back()


def test_legacy_resale_link(visit):
    page = visit("#/area/E01006615?show=resale")
    result = page.locator("tr[data-key=resale]")
    expect(result).to_contain_text("40%")
    page.reload()
    expect(result).to_contain_text("40%")
