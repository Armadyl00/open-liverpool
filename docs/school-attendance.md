# School persistent absence

The school attendance sidecar uses the DfE [school-level absence data for autumn and spring terms combined](https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/b01feede-e832-43ce-a806-8e70ec0a9d0a), published 15 October 2026. It is pinned to 2025/26 autumn and spring, not the full academic year. The [methodology](https://explore-education-statistics.service.gov.uk/methodology/pupil-absence-statistics-methodology) defines persistent absence as an enrolment aged 5–15 missing at least 10% of possible sessions. These are enrolments, not necessarily distinct pupils, and not pupils living in the mapped ward.

The source contains 162 Liverpool and 98 Sefton school records, including historical school identifiers. The current directory is joined only by exact URN at display. Do not attach a predecessor's results to a successor by name. A school without a matching published figure is not reported as zero. Independent schools, nursery schools and alternative provision are outside this release.

This dataset is separate from FSM, school capacity, Ofsted and the overall absence percentage of sessions missed in the neighbourhood indicators. The two attendance measures have different denominators and are displayed separately. Its explicit refresh is independent of the existing school registration and census updates.

## Reproducing the sidecars

Download the official CSV from the link above. It should have SHA-256 `e670dbc0f4e13d25094930477c4f5d667d3f81daaad21b43fd53632e607a1bac` (81,676,850 bytes). Keep the original CSV out of the repository. Use a fresh output directory:

```sh
python pipeline/school_attendance.py raw/school-absence-2025-26.csv /tmp/attendance-stage
```

Review staging output, then compare both sidecars with the published assets. The script refuses an unpinned source or a nonempty output directory. A future edition requires an explicit new source receipt and independent source tests; there is no automatic refresh schedule.

The committed public aggregate fixture `tests/school-attendance-source-2025-26.json` includes all school rows and the separate [local authority aggregate](https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/b452323a-9c6c-4d24-929e-200b5a368116) (SHA-256 `41ac4dc6227db79c03ff71404b893e38d82195bf05dd25c55ecd4cd3c5af9680`). The mandatory source test checks every school and authority/phase total. The snapshot audit compares each school by URN and requires a reviewed manifest for changed counts, metadata or records.
