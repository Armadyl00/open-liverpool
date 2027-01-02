# Building and updating the data


## CSV download schema

The Sources page offers the same plain area and ward CSV filenames and a companion JSON data dictionary. Keep the dictionary with the CSV files; it records each column's definition, units, reference period, sources, missingness and applicable reuse terms. Where a content-addressed runtime release is supplied by the build, the dictionary records its identifier. Otherwise the runtimeRelease field is null, including source/disk/single-file builds.

Schema 2 replaces two misleading legacy headers without changing the corresponding figures:
- `shared_or_student_homes_pct_2021` becomes `other_households_without_dependent_children_pct_2021` (Census TS003).
- `takeaways_2026` becomes `takeaways`, with `takeaways_extract_date` giving the actual FSA snapshot date. The count does not represent an annual total.

It also includes the published exact Census no-car and tenure counts, MSOA life-expectancy reliability and imputation fields, and the estimated ward pre-1900 share with its known/unknown-age denominator and suppression flags. The existing broader private-rented percentage remains alongside the narrower private-landlord/agency count; these are different definitions. Estimated ward dwelling counts are allocated, not official ward observations. Blank, reported zero and suppressed values are distinct.

The code's MIT licence does not cover source datasets. See [Data licences](../DATA-LICENCES.md); the Post Office-derived column remains available for non-commercial use only.

## Rebuild with Docker

This downloads the sources and rebuilds the data without installing Python:

```sh
docker compose run --rm data
docker compose up -d --build
```

## Rebuild with Python

You need Python 3.12 or newer.

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python pipeline/fetch.py    # downloads the sources into raw/ (about 750 MB kept)
.venv/bin/python pipeline/build.py    # writes site/data/
.venv/bin/python pipeline/facts.py    # adds site/data/facts.js
.venv/bin/python pipeline/about.py    # adds site/data/about.js, the summary of each ward
.venv/bin/python pipeline/council.py  # adds site/data/council.js, councillors, MPs and mentions in Parliament
.venv/bin/python pipeline/pages.py    # writes dist/web/, the copy to put on a server
.venv/bin/python pipeline/previews.py # only if ward boundaries change: redraws the pictures for shared links
.venv/bin/python pipeline/bundle.py   # optional: one HTML file in dist/
```

`pipeline/places.py` lists the boroughs and everything that differs between them. The downloads hold both. `build.py`, `facts.py`, `about.py` and `council.py` run once for each: Liverpool goes in `site/data/` and Sefton in `site/data/sefton/`. Set `PLACE=sefton` to run one of them for Sefton only. The website's own settings for each borough are in `PLACES` in `measures.js`.

Run `fetch.py` before rebuilding an older checkout. It adds `oa_wards.csv` and `oa_lsoa.csv` from ONS and replaces a police cache that lacks map coordinates or any of the 36 months. It records the address, date and checksum of the cached files in `raw/manifest.json`. The two ONS lookups must cover the same output areas. Ofcom residential data must include each of those areas once, including zero-premises rows, and reconcile to the published local authority counts. Keep `raw/` private. Only the built files in `dist/web/` belong on a public host.

Before reusing a cache, `fetch.py` checks sizes and SHA-256 digests against the manifest. It checks file formats on download and on first use of older direct downloads. If a check fails, restore the matching file and manifest from backup, or move the affected file aside and rerun the fetch. Legacy food extracts are checked against their FSA records and retain an unknown retrieval date until refreshed.

For a public build, set `SITE_URL` to the full site address when running `pages.py`. It writes the sitemap and share metadata. The web copy carries `licences.txt` and the single HTML file includes the same notices under Sources.

To refresh only the food hygiene register, run `.venv/bin/python pipeline/fetch.py --refresh-food` and then `.venv/bin/python pipeline/facts.py`. The download checks all the files before replacing the cached copies. Rebuild the pages or the single file if you use them.

When the full raw cache is unavailable, stage a food-only refresh instead:

```sh
.venv/bin/python pipeline/refresh_food.py --download --raw /tmp/open-liverpool-food-inputs --output /tmp/open-liverpool-food-snapshot
```

Both directories must be new. This downloads the eleven food authority extracts, the current Code-Point Open source and the two LSOA geometry files, then compares **every** postcode's relative location and area/ward assignment against the existing published snapshot. If the geography changed, use the normal full rebuild. It regenerates both boroughs' food directories and just the food fields in facts and street data, records source, baseline and output checksums, and installs the six staged files as a directory only when both boroughs succeed. It does not modify the repository or publish anything. Review the generated files, transfer them together into site/data only after validation, and run the food and site tests. Use `--raw` without `--download` to reproduce a staged build with the same private input files. The public no-postcode address review in `pipeline/food-public-addresses.json` contains the reviewed FSA record links and address/map fingerprints only. When a new substantive no-postcode address appears or a reviewed address/map changes, check the current official FSA public display and update this review before building. Never fill missing postcodes, area or ward codes from other data.

## Local Housing Allowance

The Homes pages use the separate `site/data/lha.js` asset. For a manual annual refresh, download the [DWP England monthly UC rate CSV](https://www.gov.uk/government/publications/universal-credit-local-housing-allowance-rates-2026-to-2027) to `raw/lha-uc.csv` and the [effective BRMA boundary archive](https://www.gov.uk/government/publications/broad-rental-market-area-boundary-data) to `raw/lha-brma.zip`. Use the Code-Point Open snapshot (`raw/codepo.zip`) matching the existing published postcode index.

```sh
.venv/bin/python pipeline/lha.py
.venv/bin/python -m pytest tests/test_lha.py
```

The builder requires every indexed postcode to have the same district and ward in Code-Point Open and exactly one BRMA polygon. It stores the official monthly UC amounts (pence) by BRMA, the BRMAs represented by postcodes in each published area/ward, and exact postcode assignments for mixed areas only, with source checksums. It does not edit any existing statistical snapshot. Do not substitute council-level means or Housing Benefit weekly conversions. On a new rate year, update the source URLs and period in `pipeline/lha.py` and Sources, and review the independent source receipt and tests. Rerun after any postcode geography rebuild.

For the optional weekly comparison, download the [VOA LHA tables workbook](https://www.gov.uk/government/publications/local-housing-allowance-lha-rates-applicable-from-april-2026-to-march-2027) to `raw/lha-hb-tables.xlsx` and the [official Shadow List of Rents](https://www.gov.uk/government/publications/shadow-list-of-rents-april-2026-collated-1st-october-2024-30th-september-2025) to `raw/lha-shadow-rents.csv`. Run `.venv/bin/python pipeline/lha_rent_evidence.py` after the monthly LHA asset. This only writes `site/data/lha-rents.js`, validating that every raw sample category reproduces the published 30th percentile and counting rents at or below the weekly Housing Benefit rate. It does not calculate UC payments or alter the monthly UC asset. On a new release, update the workbook/CSV URLs and dates, independently recount, and run `.venv/bin/python -m pytest tests/test_lha_rent_evidence.py`.

## Household income and housing affordability

Download the 2025 [purchase affordability workbook](https://www.ons.gov.uk/peoplepopulationandcommunity/housing/datasets/housingpurchaseaffordabilitylocalauthorityareasenglandandwales), 2025 [private rental affordability workbook](https://www.ons.gov.uk/peoplepopulationandcommunity/housing/datasets/privaterentalaffordabilityengland) and FYE 2023 [MSOA income workbook](https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/earningsandworkinghours/datasets/smallareaincomeestimatesformiddlelayersuperoutputareasenglandandwales) as `raw/affordability-purchase.xlsx`, `raw/affordability-rental.xlsx` and `raw/affordability-income.xlsx`.

Run `.venv/bin/python pipeline/affordability.py` and `.venv/bin/python -m pytest tests/test_affordability.py`. The separate asset records source periods, publication dates and checksums, validates exact MSOA identities against the existing geography, and contains the two local authority ratios and four MSOA estimates with confidence intervals. Refresh each source independently, updating the relevant period, validation receipt and display labels; do not produce LSOA or street income estimates or ratios from inconsistent sources.

## Energy performance certificates

Download the 2026 [LT1 median EPC rating](https://assets.publishing.service.gov.uk/media/6ae0bf43779378370fd80a3f/LT_1_Median_energy_efficiency_rating_2026.ods) and [LT2 percentage rated C or above](https://assets.publishing.service.gov.uk/media/6ae0bf63ee0b648ce360623d/LT_2_Band_C_or_above_energy_efficiency_rating_2026.ods) workbooks as `raw/epc-lt1.ods` and `raw/epc-lt2.ods`. Run `.venv/bin/python pipeline/epc.py` and `.venv/bin/python -m pytest tests/test_epc.py`. The separate asset uses official all-dwellings aggregates, joins every small-area code to the site's 2021 LSOAs and checks the local authority identities. It also keeps the published borough and England figures, source dates and file checksums.

The MHCLG coverage estimate of 52% refers to England's dwellings, not the local denominator. The two tables do not publish local sample counts or ward figures. Do not estimate ward figures, aggregate area medians, or use the anomalous regional property-type columns. The next announced release is 28 October 2027; review the edition, cohort, source paths and test receipt before refreshing manually.

## Keep it up to date

```sh
.venv/bin/python pipeline/updates.py                  # lists the sources that have newer figures
.venv/bin/python pipeline/updates.py --apply          # takes in the ones that change during the year
.venv/bin/python pipeline/updates.py --compare main   # how both boroughs' figures differ from another commit
```

Sales reporting periods and source versions are separate. HM Land Registry revises its cumulative annual files, including older years, without necessarily changing the latest complete sales quarter. From the next normal sales download, the private `raw/manifest.json` records the strong ETag of each successfully downloaded annual file alongside the filtered local cache fingerprint. Run `python pipeline/source_revisions.py` against that original, verified cache to compare current annual versions. A changed version means review is needed even if the reporting quarter is unchanged; it does not establish that any local figure changed. Missing original receipts remain unknown until a reviewed refetch, never backfilled from current HEAD responses. Use the private cache that actually produced the published snapshot when assessing its freshness.

Add `--energy` to explicitly compare all six current DESNZ workbook downloads by SHA-256 against their verified cached original bytes. A changed file may contain formatting or data revisions; validate the actual reporting dates and reconcile figures before deciding what to publish. Neither check changes downloads, manifests, reporting periods or generated assets. They return a nonzero exit for a changed or unverified source. To refresh sales after a reviewed revision, move the old cache aside in a private update worktree and download the complete annual cumulative files, rather than appending the monthly change file (which includes corrections and deletions). Run the normal validation, source recount and PR checks before merging.

`--apply` handles sold prices, crimes, stop and searches, unemployment benefits, food ratings, betting shops, the open school register and the inflation figure. It moves the dates in `pipeline/periods.json`, downloads, rebuilds and lists what changed. The dates on the pages come from the same file, through `site/js/dates.js`. Allow space for a second copy of the raw inputs and site during the run. Downloads and builds run in a temporary directory. If a stage fails, the original snapshot stays in place. If installing the results fails, the previous files are restored. An interrupted restore leaves a private `previous-*` directory for recovery. It doesn't commit or publish anything. Anything marked `LOOK AT THIS` moved by a fifth or more and needs a reason.

The staged refresh checks both boroughs separately for every month of the sales extracts through the cutoff, 36 months of crime and 12 months of stop and search. It uses the sale district, crime LSOA and stop location within ward boundaries. A missing borough-month stops publication unless `CONFIRMED_ZERO` cites a published zero for that source, borough code and month. Low nonzero counts below half the usual volume also stop installation for review. Presence alone cannot prove every record was supplied.

The Schools check compares the pupil census month and the GIAS register by school identifier (URN), including neighbouring districts. A change in row order or extract date alone has no effect. `--apply` downloads the register again before rebuilding school details, distances and road casualty counts. The annual school census and capacity survey have separate releases and still need manual updates.

The energy check covers all six DESNZ workbooks. On a new annual consumption release for either fuel, update both its small-area and council source URLs in `pipeline/fetch.py` and its intended year under `energy` in `pipeline/periods.json`, then replace both cached workbooks. The fetch and rebuild reject either workbook if its latest year tab does not match that intended year; a changed source URL in a receipt also requires a fresh download. Page and CSV labels follow the validated year. Regional bills have their own years, taken from their actual rows, and can be refreshed separately.

The police download covers 36 months, for the crime trends. Counts, categories and anti-social behaviour use the latest 12. Outcomes use the 12 months that end six months earlier, giving cases six months to progress. Both dates come from `crimes` in `periods.json`. Stop and search has its own release date. Sold prices move a quarter at a time.

The other sources come out about once a year, at a new address and sometimes in a new layout, so they are done by hand:

1. Change the address in `fetch.py`, or `bills` in `places.py` for council tax.
2. Delete its file from `raw/`, then run `fetch.py`, `build.py`, `facts.py` and `about.py`.
3. Change its dates on the site. Search `site/js/` and these docs for the old one.

Then run the tests. If a fixed total fails, recount it from the source before changing it.

## Councillors, MPs and speeches

`council.py` reads three sources, all updated by hand:

- **Councillors:** a list made after each May's elections. Change the year in `fetch.py`, `site/js/pages/council.js`, `site/js/pages/sources.js` and `DATA-LICENCES.md`, then delete `raw/councillors.csv`.
- **MPs:** delete `raw/seats.json` after a by-election or general election.
- **Speeches:** run `pipeline/hansard.py`. It writes new speeches that name one of our places to `raw/mentions_to_check.csv`. Read each one, delete those about something else and add the rest to `pipeline/mentions.csv`. Then move the last date in `CHECKED` in `council.py`.

Then run `fetch.py` and `council.py`.

See [neighbourhood indicators](indicators.md) for the separate rent, education, bus and air quality snapshot.

### Housing stock and GP releases

The read-only update check compares the publication links and SHA-256 of both VOA archives and both NHS archives with the reviewed releases in `pipeline/releases.py`. A changed archive needs review even when the reporting date is unchanged. Check [VOA tables 1.1 and 4.1](https://www.gov.uk/government/statistics/council-tax-stock-of-properties-2026), the [patient extract](https://digital.nhs.uk/data-and-information/publications/statistical/patients-registered-at-a-gp-practice/december-2026) and [practice-level workforce file](https://digital.nhs.uk/data-and-information/publications/statistical/general-and-personal-medical-services/30-november-2026) separately.

Keep the previous raw files and manifest together. In a private copy, move aside only the affected ZIP or joined `gps.csv`. Legacy GP receipts lack the two input hashes and require a fresh join. Review the dated members, patient extract dates, practice counts and intersection before updating URLs, digests, periods, coverage and public source labels. Refetch and compare the resulting figures before accepting the replacement. Discard the copy on failure.

### Bus timetable snapshot (independent rebuild)

The separate bus assets use three actual civil dates: 5, 9 and 10 January 2027. They are not changed by the monthly source refresh. The North West GTFS feed is about 154 MB; it is never shipped to browsers. The complete pinned input SHA-256 receipts, source URLs and query parameters are in `pipeline/bus_access.py`; download the matching archived inputs to an isolated directory. Current rolling downloads can differ, so do not substitute them for the pinned verification. The exact reviewed stop receipt is `pipeline/reviewed-bods-stops.json`. New feeds need a new review of source differences and dates, then regenerate the three assets and audit receipt together. The separate reproduction uses NumPy, Shapely and pyproj (install in an isolated environment).

```sh
python pipeline/bus_access.py raw site/data bus-active.json bus-active-audit.json
python pipeline/augment_reviewed_stops.py bus-active.json bus-active-audit.json pipeline/reviewed-bods-stops.json raw site/data bus-final.json bus-final-audit.json
python pipeline/pack_bus_assets.py bus-final.json raw site/data site/data
```

The mandatory static audit compares the released snapshot to the independently recounted source receipt and every published postcode's ward/area membership, coverage counts and distances. The exact source-derived aggregate is not duplicated in the repository. Source counts are for regular scheduled boarding opportunities (not live arrivals), and daytime is 07:00–19:00. Postcode distance is rounded up to an integer metre for exact threshold classification, while the place median uses the unrounded distances. Distance is shown in metres (kilometres above 1 km), so a stop just outside 400 metres is not rounded into the coverage threshold. The summary loads only when Local opens; only the appropriate borough shard loads when an exact postcode is known. The optional single-file offline bundle includes all assets.

### Borough fly-tipping history

Download the official Defra [local authority workbook](https://assets.publishing.service.gov.uk/media/699dbf7e3e672177d0bc75b0/Flytipping_incidents_and_actions_taken__reported_by_LAs_in_England__2012-13_to_2024-25v2.ods) as `raw/fly-tipping.ods`; run `.venv/bin/python pipeline/fly_tipping.py`. The standalone asset uses the six post-methodology-change years 2019/20–2024/25, published borough totals, denominators and rates. It does not change the existing data or source refresh schedule.

### Borough Winter Fuel Payment history

Download the official DWP workbooks for [2023/24](https://assets.publishing.service.gov.uk/media/66ec0d166d1800802a31e7a6/winter-fuel-payments-caseload-2023-to-2024.ods), [2024/25](https://assets.publishing.service.gov.uk/media/68c42545d65a1a2a5172aa7b/winter-fuel-payment-england-and-wales-winter-2024-to-2025.ods) and [2025/26](https://assets.publishing.service.gov.uk/media/6aa293b362ec7fe7bedf5321/Winter_Fuel_Payment_statistics_final.ods) as wfp-2023-24.ods, wfp-2024-25.ods and wfp-2025-26.ods under raw/. Run python pipeline/winter_fuel.py. The source hashes and table names are pinned; the independently extracted published rows are retained in tests/winter-fuel-source-audit.json. The standalone borough-only asset preserves each published total and payment-band count separately; it is not net expenditure, individual eligibility or current winter statistics. No changes to existing data or the source refresh schedule.
