# UK House Price Index benchmark

The borough price view includes a separate, mix-adjusted UK HPI series. It is the arithmetic mean of official monthly index observations, not a transaction median. The pinned release is [October 2026](https://www.gov.uk/government/statistical-data-sets/uk-house-price-index-data-downloads-october-2026), published 16 December 2026. Each borough has 166 months from January 2013 through October 2026; the last displayed year is partial and recent observations are provisional. January 2023 equals 100.

To reproduce the asset, download the official non-seasonally adjusted Index CSV from that release page and run:

```sh
python pipeline/hpi_benchmark_asset.py raw/Indices-2026-10.csv /tmp/hpi-benchmark.js
```

The generator requires the pinned official file SHA-256 and verifies complete canonical months for both boroughs. Compare the output to `site/data/hpi-benchmark.js`. The separate `tests/hpi-source-oct26.json` receipt retains the two public borough monthly series and their independently recounted annual means; the full source CSV stays in `raw/`. To refresh the asset, explicitly verify the new release and update the source receipt, coverage, UI period labels and release audit together, without modifying transactional price data.
