import os

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = getattr(p, os.environ.get("BROWSER", "chromium")).launch(executable_path=os.environ.get("BROWSER_PATH"))
        yield b
        b.close()
