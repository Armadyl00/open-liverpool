"""The official publication date is separate from the transaction reporting window."""

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_sales_source_date_is_optional_and_distinct_from_window(visit, prefix):
    page = visit(f"#/{prefix}sources")
    panel = page.locator("details", has=page.locator("summary", has_text="Home prices"))
    panel.locator("summary").click()
    dated = panel.locator(".cap", has_text="Land Registry extract published")
    current = data(prefix + "facts").get("salesPublication")
    if current:
        expect(dated).to_contain_text(for_site()["sales"])
    else:
        expect(dated).to_have_count(0)
    page.evaluate("delete facts.salesPublication; sources()")
    panel.locator("summary").click()
    expect(dated).to_have_count(0)
    page.evaluate("facts.salesPublication = '2026-12-30'; sources()")
    panel.locator("summary").click()
    expect(dated).to_have_text(f"Land Registry extract published 30 Dec 2026; current sale prices cover {for_site()['sales']}.")
