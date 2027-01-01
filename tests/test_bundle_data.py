"""The offline bundle must preserve data strings without interpreting them as HTML."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    "name",
    [
        "Test </ScRiPt><p id=unexpected-data-markup>Harmless marker</p>",
        "Test <!--<script> and < signs",
    ],
)
def test_offline_bundle_keeps_literal_data_strings(tmp_path, browser, name):
    # Build the real distributable, with a harmless synthetic name in the same JSONP format as the source data.
    for folder in ("pipeline", "site"):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for file in ("LICENSE", "DATA-LICENCES.md"):
        shutil.copy(ROOT / file, tmp_path / file)
    (tmp_path / "site/data/bundle-probe.js").write_text(f'OL.data("bundle-probe",{json.dumps([name])});\n', encoding="utf-8")
    subprocess.run([sys.executable, str(tmp_path / "pipeline/bundle.py")], check=True)
    url = (tmp_path / "dist/Open-Liverpool.html").as_uri() + "#/"
    # Inspect the parser output before application JavaScript can replace the page.
    raw = browser.new_page(java_script_enabled=False)
    try:
        raw.goto(url)
        assert raw.locator("#unexpected-data-markup").count() == 0
    finally:
        raw.close()
    page = browser.new_page()
    try:
        page.goto(url)
        assert page.locator("#unexpected-data-markup").count() == 0
        assert page.evaluate('OL.store["bundle-probe"]') == [name]
        expect(page.get_by_role("heading", name="Look up a street in Liverpool or Sefton")).to_be_visible()
    finally:
        page.close()
