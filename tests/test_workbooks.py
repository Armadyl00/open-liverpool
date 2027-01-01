"""SpreadsheetML tab names identify parts via workbook relationships, independent of tab order."""

import zipfile
from xml.sax.saxutils import escape

import build
import fetch
import pytest

REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def workbook(path, tabs):
    names, rels = [], []
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{SHEET}"/>')
        for i, (title, part, rows) in enumerate(tabs, 1):
            names.append(f'<sheet name="{title}" sheetId="{100 + i}" r:id="rel{i}"/>')
            rels.append(f'<Relationship Id="rel{i}" Type="{REL}/worksheet" Target="{part}"/>')
            body = ""
            for n, values in enumerate(rows, 1):
                cells = "".join(f'<c r="{chr(65 + j)}{n}" t="str"><v>{escape(v)}</v></c>' for j, v in enumerate(values))
                body += f"<row>{cells}</row>"
            z.writestr(
                part.lstrip("/") if part.startswith("/") else "xl/" + part,
                f'<worksheet xmlns="{SHEET}"><sheetData>{body}</sheetData></worksheet>',
            )
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{SHEET}" xmlns:r="{REL}"><sheets>{"".join(names)}</sheets></workbook>')
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels)
            + "</Relationships>",
        )


@pytest.mark.parametrize("target", ["worksheets/sheet2.xml", "/xl/worksheets/estimate.xml"])
def test_year_uses_relationship(tmp_path, target):
    path = tmp_path / "years.xlsx"
    workbook(
        path,
        [
            ("2025", target, [["Year"], ["200"]]),
            ("2024", "worksheets/sheet1.xml", [["Year"], ["100"]]),
        ],
    )
    assert list(build.table(path, "2025", "Year")) == [{"Year": "200"}]


def test_missing_year_is_not_the_second_tab(tmp_path):
    path = tmp_path / "years.xlsx"
    workbook(path, [("2025", "worksheets/sheet2.xml", [["Year"], ["200"]])])
    with pytest.raises(ValueError, match="2027"):
        list(build.table(path, "2027", "Year"))


def test_validate_named_year_before_install(tmp_path, monkeypatch):
    path = tmp_path / "electricity_areas.xlsx"
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}, {"LSOA21CD": "B"}])
    header = ["LSOA code", "Number of meters", "Median consumption (kWh per meter)"]
    rows = [header, ["A", "10", "2500"], ["B", "20", "3000"]]
    workbook(path, [("2025", "worksheets/sheet2.xml", rows[:-1]), ("2024", "worksheets/sheet1.xml", rows)])
    with pytest.raises(ValueError, match="coverage"):
        fetch.validate_source(path)


@pytest.mark.parametrize(
    "title,header", [("renamed", ["Period", "Area code", "Sex"]), ("4", ["Period"]), ("4", ["Period", "Area code", "Sex"])]
)
def test_exclusions_need_named_sheet_and_header_even_when_empty(tmp_path, monkeypatch, title, header):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "msoa.csv").write_text("lsoa,msoa,name\nA,M,Example\n")
    path = tmp_path / "life_expectancy.xlsx"
    rows = [["Period", "Area code", "Sex", "LE", "LCI", "UCI", "LE imputed"]]
    rows += [
        ["2019 to 2023", code, sex, "80", "79", "81", "0"]
        for code in ("M", *fetch.CODES, fetch.ENGLAND)
        for sex in ("Male", "Female")
    ]
    workbook(path, [("1", "worksheets/sheet1.xml", rows), (title, "worksheets/sheet4.xml", [header])])
    if title == "4" and len(header) == 3:
        fetch.validate_source(path)
    else:
        with pytest.raises(ValueError, match="4"):
            fetch.validate_source(path)


@pytest.mark.parametrize("missing", [*fetch.CODES, fetch.ENGLAND])
def test_life_expectancy_requires_borough_and_england_rows(tmp_path, monkeypatch, missing):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "msoa.csv").write_text("lsoa,msoa,name\nA,M,Example\n")
    path = tmp_path / "life_expectancy.xlsx"
    rows = [["Period", "Area code", "Sex", "LE", "LCI", "UCI", "LE imputed"]]
    rows += [
        ["2019 to 2023", code, sex, "80", "79", "81", "0"]
        for code in ("M", *fetch.CODES, fetch.ENGLAND)
        if code != missing
        for sex in ("Male", "Female")
    ]
    workbook(path, [("1", "worksheets/sheet1.xml", rows), ("4", "worksheets/sheet4.xml", [["Period", "Area code", "Sex"]])])
    with pytest.raises(ValueError, match="coverage"):
        fetch.validate_source(path)


def test_imd_requires_rank_and_decile(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    path = tmp_path / "imd.xlsx"
    workbook(path, [("IMD25", "worksheets/sheet2.xml", [["LSOA code (2021)"], ["A"]])])
    with pytest.raises(ValueError, match="rank or decile"):
        fetch.validate_source(path)


def test_missing_geography_before_legacy_workbook(tmp_path, monkeypatch):
    import json
    import sys
    from types import SimpleNamespace

    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "PARTS", {})
    monkeypatch.setattr(sys, "argv", ["fetch.py"])
    geography = "lsoa_wgs84.json"
    path = tmp_path / "electricity_areas.xlsx"
    monkeypatch.setattr(fetch, "SOURCES", {k: fetch.SOURCES[k] for k in (geography, path.name)})
    codes = [f"E{i:08d}" for i in range(sum(p.areas for p in fetch.PLACES.values()))]
    body = {"features": [{"properties": {"LSOA21CD": code}, "geometry": {"coordinates": [1, 2]}} for code in codes]}

    def download(url, **kwargs):
        assert url == fetch.SOURCES[geography][0]
        return SimpleNamespace(content=json.dumps(body).encode())

    monkeypatch.setattr(fetch, "get", download)
    header = ["LSOA code", "Number of meters", "Median consumption (kWh per meter)"]
    workbook(path, [("2025", "worksheets/sheet1.xml", [header, *[[code, "10", "2000"] for code in codes]])])
    receipt = {"validated": True, "fetched": "2026-12-30", **fetch.fingerprint(path)}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({path.name: receipt}))
    fetch.main()
    log = json.loads(manifest.read_text())
    assert log[path.name] == receipt | {"validated": fetch.validation_version(path.name)}
    assert log[geography]["sha256"] == fetch.fingerprint(tmp_path / geography)["sha256"]
