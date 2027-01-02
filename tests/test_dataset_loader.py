"""Dataset loading failures must be retryable even after a successful HTTP response."""

import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("body", ["/* no registration */", "OL.data('wrong-name', {});", "this is not valid javascript !"])
def test_food_recovers_from_script_without_registration(browser, server, body):
    page = browser.new_page()
    try:
        page.goto(server)
        page.route("**/data/food.js", lambda route: route.fulfill(status=200, content_type="application/javascript", body=body))
        page.get_by_role("link", name="Food hygiene ratings").click()
        expect(page.get_by_role("alert")).to_contain_text("ratings couldn’t load", timeout=3000)
        page.unroute_all()
        page.get_by_role("button", name="Try again").click()
        expect(page.get_by_role("searchbox")).to_be_visible()
    finally:
        page.context.close()


def test_concurrent_dataset_requests_share_success_and_failure(browser, server):
    page = browser.new_page()
    try:
        page.goto(server)
        requests = []

        def respond(route):
            requests.append(route.request.url)
            body = "OL.data('test-success', {value: 42});" if "test-success" in route.request.url else "/* missing */"
            route.fulfill(status=200, content_type="application/javascript", body=body)

        page.route("**/data/test-*.js", respond)
        result = page.evaluate("""async () => {
          const loadBoth = name => Promise.allSettled([OL.load(name), OL.load(name)]);
          return [await loadBoth('test-success'), await loadBoth('test-failure')];
        }""")
        assert [item["status"] for item in result[0]] == ["fulfilled", "fulfilled"]
        assert [item["value"]["value"] for item in result[0]] == [42, 42]
        assert [item["status"] for item in result[1]] == ["rejected", "rejected"]
        assert len(requests) == 2
    finally:
        page.context.close()
