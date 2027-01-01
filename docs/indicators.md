# Neighbourhood indicators

These figures are a dated snapshot. The site and offline bundle use the committed indicators.js files. The normal refresh leaves them in place.

## Rebuild

Use the development environment with openpyxl 3.1.5 and pyshp 3.2.1 installed. Save the files listed in [the input manifest](../pipeline/indicator-sources.json) under their manifest names in a private directory. Keep the Key Stage 4 response gzip-compressed. Use the same Code-Point Open archive as the postcode index.

Run both commands with the directory containing those inputs.

```sh
PLACE=liverpool .venv/bin/python pipeline/indicators.py /path/to/inputs
PLACE=sefton .venv/bin/python pipeline/indicators.py /path/to/inputs
```

The script verifies the exact source bytes before writing. Live timetable and stop downloads change regularly. A new release requires reviewing the dates, fields, coverage and checksums together. Keep the originals privately if a historical rebuild will be needed. Run tests/test_indicators.py and review both boroughs before publishing.

## Measures

- ONS private rents use Table 1 for November 2026, including existing tenancies. Purchase and rental affordability use separate income definitions from the year ending March 2025. The wider neighbourhood uses the 2021 MSOA code, mean equivalised disposable household income after housing costs and 95% limits for the year ending March 2023.
- DfE results match current school URNs exactly. The 2025/26 figures use revised KS2 combined expected standard, provisional KS4 mean Attainment 8 for all pupils, and the autumn and spring overall absence percentage. Missing or suppressed values are omitted. No predecessor results are transferred.
- Defra 2025 background grids use the 1 km National Grid cell containing each Code-Point Open postcode centre. The area mean weights each postcode equally. These are model estimates, separate from roadside monitors.
- Bus Open Data Service North West feed 20270101_045843 uses route type 3, calendar dates and exceptions on 5, 9 and 10 January 2027. Count distinct scheduled trips with regular pickup at active Merseyside NaPTAN BCT or BCS stops within 400 metres of each postcode centre. Take the median across the area's postcodes. Nearby stops outside Merseyside are excluded. A route can run in both directions and the totals do not measure reliability or walking routes.
