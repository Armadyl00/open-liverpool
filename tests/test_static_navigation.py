"""Generated pages remain discoverable even without executing JavaScript."""

import xml.etree.ElementTree as ET
from collections import deque
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site", "test_pages"]


class PageLinks(HTMLParser):
    """Only links in the document, not its inert templates."""

    def __init__(self):
        super().__init__()
        self.links = []
        self.template = 0

    def handle_starttag(self, tag, attrs):
        if tag == "template":
            self.template += 1
        if tag == "a" and not self.template:
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag == "template":
            self.template -= 1


def test_every_sitemap_page_reachable_via_static_links(web_dir):
    addresses = [node.text for node in ET.parse(web_dir / "sitemap.xml").getroot().iter() if node.tag.endswith("}loc")]
    assert addresses and len(addresses) == len(set(addresses))
    home = addresses[0]
    assert home.endswith("/")
    known = set(addresses)
    seen = {home}
    pending = deque([home])
    while pending:
        url = pending.popleft()
        file = web_dir / url.removeprefix(home) / "index.html"
        assert file.is_file(), url
        page = PageLinks()
        page.feed(file.read_text(encoding="utf-8"))
        for href in page.links:
            parts = urlsplit(urljoin(url, href))
            target = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            if target in known and target not in seen:
                pending.append(target)
                seen.add(target)
    assert seen == known, f"Sitemap pages unreachable by ordinary HTML links: {sorted(known - seen)}"


@pytest.mark.parametrize("prefix,borough", [("", "Liverpool"), ("sefton/", "Sefton")])
def test_static_home_tool_links_work_without_javascript(browser, web, prefix, borough):
    context = browser.new_context(java_script_enabled=False, viewport={"width": 390, "height": 800})
    page = context.new_page()
    try:
        for label, path in [
            ("Compare two streets", "compare/"),
            ("Compare council areas and wards", "census/"),
            (f"Food hygiene ratings in {borough}", prefix + "food/"),
        ]:
            page.goto(web + prefix)
            expect(page.get_by_role("heading", name="Explore the data")).to_be_visible()
            link = page.get_by_role("link", name=label, exact=True)
            expect(link).to_be_visible()
            assert link.evaluate("(a) => a.href") == web + path
            with page.expect_navigation() as navigation:
                link.click()
            assert navigation.value.status == 200
            assert page.url == web + path
            expect(page.locator("main")).to_contain_text("This page needs JavaScript")
    finally:
        context.close()


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_static_home_tool_links_are_replaced_on_interactive_home(web, page, prefix):
    page.goto(web + prefix)
    expect(page.locator(".front")).to_be_visible()
    expect(page.get_by_role("heading", name="Explore the data")).to_have_count(0)
    expect(page.get_by_role("link", name="Compare", exact=True)).to_have_count(1)
