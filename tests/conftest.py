import os

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = getattr(p, os.environ.get("BROWSER", "chromium")).launch(executable_path=os.environ.get("BROWSER_PATH"))
        yield b
        b.close()


def pytest_addoption(parser):
    parser.addoption("--suite", choices=("all", "browser", "static"), default="all")
    parser.addoption("--shard", help="Run one slice of the selected tests, e.g. 1/3")


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    suite = config.getoption("--suite")
    shard = config.getoption("--shard")
    if suite == "all" and not shard:
        return
    # fixturenames includes indirect dependencies such as visit -> browser.
    selected = [item for item in items if suite == "all" or ("browser" in item.fixturenames) == (suite == "browser")]
    if shard:
        try:
            index, count = map(int, shard.split("/"))
            if not 1 <= index <= count:
                raise ValueError
        except ValueError:
            raise pytest.UsageError("--shard needs INDEX/TOTAL with 1 <= INDEX <= TOTAL") from None
        # Keep the split reproducible across runners and spread parameterised cases out.
        selected = sorted(selected, key=lambda item: item.nodeid)[index - 1 :: count]
    keep = set(selected)
    config.hook.pytest_deselected(items=[item for item in items if item not in keep])
    items[:] = [item for item in items if item in keep]
