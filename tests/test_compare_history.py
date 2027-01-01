"""The same tab's history retains comparison choices but links disclose no postcode."""

import re

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site", "test_pages"]


def enter(page, slot, code):
    field = page.get_by_role("combobox", name=slot)
    field.fill(code)
    field.press("Enter")
    expect(page.get_by_role("heading", name=code, exact=True).first).to_be_visible()


def pair(page, first, second):
    expect(page.locator(".charts h3")).to_have_text([first, second])
    expect(page.locator(".charts")).to_contain_text(f"from {first}")
    expect(page.locator(".charts")).to_contain_text(f"from {second}")
    return page.locator(".charts").inner_text()


def private(value, codes):
    compact = re.sub(r"\s|\+|%20", "", value.upper())
    assert not any(code.replace(" ", "") in compact for code in codes)


@pytest.mark.parametrize("route", ["web", "hash"])
@pytest.mark.parametrize("width", [390, 1280])
def test_compare_history_keeps_both_exact_slots_without_exporting_them(browser, web, server, route, width):
    codes = ["L1 8JQ", "PR8 3HR", "L4 4EJ", "PR8 1RH", "L1 1FS"]
    context = browser.new_context(viewport={"width": width, "height": 800})
    # Observe what the copy action writes without granting desktop clipboard permissions.
    context.add_init_script(
        "Object.defineProperty(navigator, 'clipboard', {value: {writeText: async (text) => {window.copiedLink = text;}}})"
    )
    page = context.new_page()
    requests, errors = [], []
    page.on("request", lambda r: requests.append(r.url + str(r.post_data or "")))
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(web if route == "web" else server + "#/")
        field = page.get_by_role("combobox", name="Street or postcode")
        field.fill(codes[0])
        field.press("Enter")
        expect(page.locator(".title")).to_contain_text(codes[0])
        page.get_by_role("tab", name="Local").click()
        page.get_by_role("button", name=re.compile("^Nearest bank")).click()
        expect(page.locator(".detail h2")).to_contain_text("50 m from L1 8JQ")
        page.get_by_role("link", name="Compare with another street").click()
        enter(page, "Second street or postcode", codes[1])
        original = pair(page, codes[0], codes[1])
        assert "50 m" in original and "3.9 km" in original
        url = page.url
        enter(page, "First street or postcode", codes[2])
        after_first = pair(page, codes[2], codes[1])
        enter(page, "Second street or postcode", codes[3])
        final = pair(page, codes[2], codes[3])

        page.go_back()
        assert pair(page, codes[2], codes[1]) == after_first
        page.go_back()
        assert page.url == url
        assert pair(page, codes[0], codes[1]) == original
        assert "City Centre North ward" in page.locator(".compare").inner_text()
        page.go_forward()
        assert pair(page, codes[2], codes[1]) == after_first
        page.go_forward()
        assert pair(page, codes[2], codes[3]) == final

        # Both postcode searches can resolve to exactly the same area URL. Keep distinct entries.
        page.go_back()
        page.go_back()
        enter(page, "First street or postcode", codes[4])
        same_area = pair(page, codes[4], codes[1])
        assert page.url == url
        page.go_back()
        assert pair(page, codes[0], codes[1]) == original
        page.go_forward()
        assert pair(page, codes[4], codes[1]) == same_area

        page.go_back()
        assert pair(page, codes[0], codes[1]) == original
        page.get_by_role("button", name="Copy link").click()
        expect(page.get_by_role("button", name="Link copied")).to_be_visible()
        copied = page.evaluate("window.copiedLink")
        assert copied == url
        private(copied, codes)
        private(page.evaluate("JSON.stringify(history.state)"), codes)

        # Reload intentionally falls back to area figures without storing a postcode.
        page.reload()
        expect(page.locator(".charts")).to_contain_text("typical for this area")
        expect(page.locator(".charts h3")).to_have_text(["Salthouse Quay area", "Sandbrook Road area"])
        expect(page.locator(".charts")).to_contain_text("250 m")
        expect(page.locator(".compare")).to_contain_text("City Centre North ward")
        fresh = context.new_page()
        fresh.on("request", lambda r: requests.append(r.url + str(r.post_data or "")))
        fresh.goto(copied)
        expect(fresh.locator(".charts h3")).to_have_text(["Salthouse Quay area", "Sandbrook Road area"])
        expect(fresh.locator(".charts")).to_contain_text("typical for this area")
        expect(fresh.locator(".compare")).to_contain_text("City Centre South ward")
        assert not errors
        for request in requests:
            private(request, codes)
    finally:
        context.close()


def test_comparison_history_keeps_a_bounded_number_of_private_choices(visit):
    page = visit()
    assert page.evaluate("""() => {
      const tokens = Array.from({length: 40}, (_, i) => comparisonEntry([{code: 'test' + i}, null]).comparison);
      return {
        size: comparisonHistory.size,
        oldest: comparisonHistory.has(tokens[0]),
        latest: comparisonHistory.has(tokens.at(-1)),
        opaque: tokens.every(t => /^[0-9a-f]{32}$/.test(t))
      };
    }""") == {"size": 32, "oldest": False, "latest": True, "opaque": True}


@pytest.mark.parametrize("route", ["web", "hash"])
def test_opening_compare_in_new_tab_remains_area_only(browser, web, server, route):
    context = browser.new_context()
    page = context.new_page()
    try:
        page.goto(web if route == "web" else server + "#/")
        field = page.get_by_role("combobox", name="Street or postcode")
        field.fill("L1 8JQ")
        field.press("Enter")
        expect(page.locator(".title")).to_contain_text("L1 8JQ")
        with context.expect_page() as new_tab:
            page.get_by_role("link", name="Compare with another street").click(modifiers=["Control"])
        fresh = new_tab.value
        expect(fresh.get_by_role("combobox", name="First street or postcode")).to_have_value("")
        expect(fresh.locator(".pair h2").first).to_have_text("Salthouse Quay area")
        expect(page.locator(".title")).to_contain_text("L1 8JQ")
        private(fresh.url, ["L1 8JQ"])
    finally:
        context.close()


@pytest.mark.parametrize("route", ["web", "hash"])
@pytest.mark.parametrize("width", [390, 1280])
def test_comparison_waits_for_uncached_postcode_before_next_selection(browser, web, server, route, width):
    codes = ["L1 8JQ", "PR8 3HR"]
    context = browser.new_context(viewport={"width": width, "height": 800})
    page = context.new_page()
    requests, errors, held = [], [], []
    page.on("request", lambda r: requests.append(r.url + str(r.post_data or "")))
    page.on("pageerror", lambda e: errors.append(str(e)))
    # Deliberately hold the first postcode's uncached distance asset. The old controls must
    # not keep operating on the pair that was rendered before this selection.
    page.route(re.compile(r"/data/points\.js$"), lambda r: held.append(r))
    try:
        page.goto(
            web + "compare/?areas=E01006615,E01006920&area0=1&area1=1&show=bank"
            if route == "web"
            else server + "#/compare/E01006615/E01006920?area0=1&area1=1&show=bank"
        )
        expect(page.locator(".charts")).to_contain_text("typical for this area")
        field = page.get_by_role("combobox", name="First street or postcode")
        field.fill(codes[0])
        field.press("Enter")
        # Use Playwright's event-pumping wait rather than sleep with an arbitrary time.
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(25)
        assert held, "The exact postcode should need its uncached distance asset"
        expect(page.get_by_role("status").filter(has_text="Loading comparison")).to_be_visible()
        expect(page.get_by_role("combobox", name="Second street or postcode")).to_have_count(0)
        expect(page.locator("#show, #property-type, .copy, .parts a")).to_have_count(0)
        # Back to the previous pair, then Forward while the same request is still held.
        # The saved postcode must not be rendered with typical-area distances prematurely.
        page.go_back()
        expect(page.locator(".charts")).to_contain_text("typical for this area")
        page.go_forward()
        expect(page.get_by_role("status").filter(has_text="Loading comparison")).to_be_visible()
        expect(page.locator(".charts")).to_have_count(0)
        held.pop().continue_()
        expect(page.get_by_role("heading", name=codes[0], exact=True).first).to_be_visible()
        expect(page.locator(".charts")).to_contain_text("50 m")
        enter(page, "Second street or postcode", codes[1])
        final = pair(page, *codes)
        assert "50 m" in final and "3.9 km" in final
        page.go_back()
        expect(page.locator(".charts")).to_contain_text(f"from {codes[0]}")
        page.go_forward()
        assert pair(page, *codes) == final
        private(page.url, codes)
        private(page.evaluate("JSON.stringify(history.state)"), codes)
        for request in requests:
            private(request, codes)
        assert not errors
    finally:
        for request in held:
            request.abort()
        context.close()


def test_comparison_recovers_after_distance_request_failure(browser, server):
    page = browser.new_page()
    try:
        page.route(re.compile(r"/data/points\.js$"), lambda r: r.abort())
        page.goto(server + "#/compare/E01006615/E01006920?area0=1&area1=1&show=bank")
        expect(page.locator(".charts")).to_contain_text("typical for this area")
        enter(page, "First street or postcode", "L1 8JQ")
        expect(page.locator(".charts")).to_contain_text("typical for this area")
        expect(page.get_by_role("status").filter(has_text="Loading comparison")).to_have_count(0)
        enter(page, "Second street or postcode", "PR8 3HR")
        expect(page.locator(".charts h3")).to_have_text(["L1 8JQ", "PR8 3HR"])
        expect(page.locator(".charts")).to_contain_text("3.9 km")
        private(page.url, ["L1 8JQ", "PR8 3HR"])
    finally:
        page.close()
