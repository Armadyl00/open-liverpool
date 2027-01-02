// Companion metadata for the exported CSV headers, not a new dataset. Period labels
// come from the same published assets as the figures; unknown source dates stay null.
function csvMetadata(suffix) {
  const ogl = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/";
  const ncgl = "https://www.nationalarchives.gov.uk/doc/non-commercial-government-licence/version/2/";
  const odbl = "https://opendatacommons.org/licenses/odbl/1-0/";
  const sources = {};
  const source = (id, publisher, dataset, url, licence = ogl, attribution = null, extractDate = null) => {
    sources[id] = { publisher, dataset, url, licence, attribution, extractDate };
    return id;
  };
  const ons = "Office for National Statistics";
  const boundaries = source(
    "boundaries",
    ons,
    "2021 LSOAs and December 2026 ward boundaries; OA to ward best fit",
    "https://geoportal.statistics.gov.uk/",
    ogl,
    "Source: Office for National Statistics; contains OS data © Crown copyright and database right 2026.",
  );
  const osm = source(
    "osm",
    "OpenStreetMap contributors",
    "Street names and bank branch locations",
    "https://www.openstreetmap.org/copyright",
    odbl,
    "© OpenStreetMap contributors",
  );
  const pc = source(
    "postcodes",
    "Ordnance Survey",
    "Code-Point Open",
    "https://osdatahub.os.uk/downloads/open/CodePointOpen",
    ogl,
    "Contains OS, Royal Mail and National Statistics data © copyright and database right 2026.",
  );
  const census = (table) =>
    source(
      table,
      ons,
      `Census 2021 table ${table.toUpperCase()}`,
      "https://www.nomisweb.co.uk/sources/census_2021",
      ogl,
      "Source: Office for National Statistics",
    );
  const oldCensus = (table) =>
    source(
      table,
      ons,
      `Census 2011 table ${table.toUpperCase()}`,
      `https://www.nomisweb.co.uk/datasets/c2011${table}`,
      ogl,
      "Source: Office for National Statistics",
    );
  const pop = source(
    "population",
    ons,
    "Mid-year small-area and ward population estimates",
    "https://www.nomisweb.co.uk/datasets/pestoa2021",
    ogl,
    "Source: Office for National Statistics",
  );
  const life = source(
    "life",
    ons,
    "Health state life expectancy estimates for MSOAs",
    LIFE_SOURCE,
    ogl,
    "Source: Office for National Statistics, © Crown copyright 2026",
  );
  const imd = source(
    "imd",
    "Ministry of Housing, Communities and Local Government",
    "English indices of deprivation 2025",
    "https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025",
  );
  const fuel = source(
    "fuel",
    "Department for Energy Security and Net Zero",
    "Sub-regional fuel poverty statistics, 2024 data",
    "https://www.gov.uk/government/statistics/sub-regional-fuel-poverty-data-2026-2024-data",
  );
  const hmlr = source(
    "sales",
    "HM Land Registry",
    "Price Paid Data",
    "https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads",
    ogl,
    "Contains HM Land Registry data © Crown copyright and database right 2021. Address-use restrictions apply to original source files.",
  );
  // A source publication date is not a transaction-period endpoint or retrieval date.
  const publication = facts.salesPublication;
  if (
    typeof publication === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(publication) &&
    Number.isFinite(Date.parse(publication)) &&
    new Date(publication).toISOString().slice(0, 10) === publication
  ) {
    sources[hmlr].publicationDate = publication;
  }
  const cpi = source(
    "cpi",
    ons,
    "Consumer Prices Index, monthly all-items index D7BT (2015 = 100)",
    "https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7bt/mm23",
    ogl,
    "Source: Office for National Statistics",
  );
  const cpiPublication = facts.repeatCpiPublication;
  if (
    typeof cpiPublication === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(cpiPublication) &&
    Number.isFinite(Date.parse(cpiPublication)) &&
    new Date(cpiPublication).toISOString().slice(0, 10) === cpiPublication
  ) {
    sources[cpi].publicationDate = cpiPublication;
  }
  const voa = source(
    "voa",
    "Valuation Office Agency",
    "Council Tax: stock of properties 2026",
    "https://www.gov.uk/government/statistics/council-tax-stock-of-properties-2026",
  );
  const bills = source("bills", borough.council, "Council tax bills 2026/27", borough.bills, null);
  const electricity = source(
    "electricity",
    "Department for Energy Security and Net Zero",
    "Subnational electricity consumption statistics",
    "https://www.gov.uk/government/statistics/lower-and-middle-super-output-areas-electricity-consumption",
  );
  const gas = source(
    "gas",
    "Department for Energy Security and Net Zero",
    "Subnational gas consumption statistics",
    "https://www.gov.uk/government/statistics/lower-and-middle-super-output-areas-gas-consumption",
  );
  const broadband = source(
    "broadband",
    "Ofcom",
    "Connected Nations 2026, fixed broadband coverage",
    "https://www.ofcom.org.uk/phones-and-broadband/coverage-and-speeds/connected-nations-2026",
  );
  const flood = source(
    "flood",
    "Environment Agency",
    "Flood risk: postcode search tool data",
    "https://www.data.gov.uk/dataset/87b9fa90-86c8-45f1-9211-9496d66b7168/flood-risk-postcode-search-tool-data",
    ogl,
    "© Environment Agency copyright and/or database right 2025. All rights reserved.",
    FLOOD_DATE,
  );
  const police = source(
    "police",
    "Merseyside Police",
    "Recorded crime, outcomes and stop and search",
    "https://data.police.uk/data/",
  );
  const fires = source(
    "fires",
    "Ministry of Housing, Communities and Local Government",
    "Outdoor fires incident level data",
    "https://www.gov.uk/government/statistics/fire-statistics-incident-level-datasets",
  );
  const road = source(
    "road",
    "Department for Transport",
    "Road safety open data",
    "https://www.gov.uk/government/statistical-data-sets/road-safety-open-data",
  );
  const food = source(
    "food",
    "Food Standards Agency",
    "Food Hygiene Rating Scheme",
    "https://ratings.food.gov.uk/open-data",
    ogl,
    "Preserve extract date with every copy; https://ratings.food.gov.uk/terms-and-conditions",
    facts.city.foodDate,
  );
  const market = source(
    "markets",
    "Geolytix",
    "Retail Points",
    "https://geolytix.com/blog/supermarket-retail-points/",
    null,
    "Geolytix Open Data Licence, September 2021, in the source download. Contains Ordnance Survey, Royal Mail and National Statistics data © copyright and database right 2021.",
  );
  const post = source(
    "post",
    "Post Office",
    "Branch locations",
    "https://corporate.postoffice.co.uk/en/governance/key-reports-statements/network-report",
    ncgl,
    "Non-commercial use only, including derived distances.",
  );
  const pharmacy = source(
    "pharmacy",
    "NHS Business Services Authority",
    "Consolidated Pharmaceutical List and Contractor Details",
    "https://opendata.nhsbsa.net/dataset/consolidated-pharmaceutical-list",
  );
  const schools = source(
    "schools",
    "Department for Education",
    "Get Information about Schools",
    "https://get-information-schools.service.gov.uk/",
  );
  const rail = source(
    "rail",
    "Office of Rail and Road",
    "Station attributes and estimates of station usage",
    "https://dataportal.orr.gov.uk/statistics/usage/estimates-of-station-usage",
  );
  const libraries = source(
    "libraries",
    "Liverpool City Council and Sefton Council",
    "Council library lists",
    "https://liverpool.gov.uk/libraries/branch-libraries/",
    null,
    "Sefton list: https://www.sefton.gov.uk/libraries",
  );
  const claims = source("claims", ons, "Claimant Count", "https://www.nomisweb.co.uk/datasets/ucjsa");
  const bets = source(
    "bets",
    "Gambling Commission",
    "Register of gambling premises",
    "https://www.gamblingcommission.gov.uk/public-register/premises",
    ogl,
    null,
    WHEN.betting,
  );
  const result = {};
  const add = (
    name,
    definition,
    unit,
    period,
    sourceIds,
    denominator = null,
    missing = "Blank: unavailable or not applicable.",
    coverage = null,
  ) => {
    if (result[name]) throw new Error(`Duplicate CSV metadata: ${name}`);
    result[name] = { name, definition, unit, period, sourceIds, denominator, missing, coverage };
  };
  const day21 = "21 March 2021";
  const day11 = "27 March 2011";
  const censusCounts = (table, unit, entries) => {
    for (const [key, definition] of Object.entries(entries)) add(`census_${key}_2021`, definition, unit, day21, [census(table)]);
  };
  add("area_code", "Official Lower Layer Super Output Area code", "identifier", "2021", [boundaries]);
  add("named_after", "Representative street name, not an official area name", "text", "December 2026", [osm, boundaries]);
  add("ward_with_most_homes", "Ward with the largest share of the area's homes", "text", "2021 to 2026", [
    boundaries,
    census("ts003"),
  ]);
  add(
    "postcode_district",
    "Up to two most common postcode districts; each accounts for at least 10% of matched postcodes",
    "text",
    "2026",
    [pc],
    null,
    "Blank: unknown.",
  );
  add("ward_code", "Official electoral ward code", "identifier", "December 2026", [boundaries]);
  add("ward", "Official electoral ward name", "text", "December 2026", [boundaries]);
  add("residents_2021", "All usual residents", "people", day21, [census("ts001")]);
  censusCounts("ts003", "households", {
    households: "Total household composition table",
    older_alone: "One person household, aged 66 years and over",
    lone: "Single-family lone-parent households, including adult children",
    lone_kids: "Single-family lone-parent households with dependent children",
    children: "Households with dependent children",
  });
  censusCounts("ts045", "households", {
    cars_base: "Total car availability households",
    two_cars: "Households with two or more cars or vans",
  });
  add("census_no_car_2021", "Households with no car or van", "households", day21, [census("ts045")], "census_cars_base_2021");
  censusCounts("ts052", "households", {
    beds_base: "Total bedroom occupancy households",
    spare: "Households with at least one spare bedroom",
  });
  censusCounts("ts038", "people", {
    people: "Total disability table usual residents",
    disabled: "Disabled under the Equality Act",
  });
  censusCounts("ts039", "people", {
    over_five: "All usual residents aged 5 and over",
    carers: "Usual residents aged 5 and over providing unpaid care",
  });
  censusCounts("ts037", "people", {
    health_base: "Total general health table usual residents",
    health_very_good: "Self-reported very good health",
    health_good: "Self-reported good health",
    health_fair: "Self-reported fair health",
    health_bad: "Self-reported bad health",
    health_very_bad: "Self-reported very bad health",
  });
  censusCounts("ts030", "people", {
    religion_base: "All usual residents including non-respondents",
    christian: "Christian",
    muslim: "Muslim",
    buddhist: "Buddhist",
    hindu: "Hindu",
    jewish: "Jewish",
    sikh: "Sikh",
    other_religion: "Other religion",
    no_religion: "No religion",
    not_answered: "Did not answer voluntary religion question",
  });
  censusCounts("ts054", "households", { tenure_households: "Total housing tenure households" });
  for (const [name, definition] of [
    ["census_owned_2021", "Households owned outright or with a mortgage"],
    ["census_social_2021", "Social rented households"],
    [
      "census_private_landlord_or_agency_2021",
      "Households rented from a private landlord or letting agency (narrower than all private rented households)",
    ],
  ])
    add(name, definition, "households", day21, [census("ts054")], "census_tenure_households_2021");
  const pct = (n, d, period, src, denom, coverage = null) =>
    add(n, d, "percent", period, src, denom, "Blank: unavailable; zero is a reported zero or rounded zero.", coverage);
  for (const [age, description] of Object.entries({
    under_15: "Under 15",
    "15_24": "15–24",
    "25_44": "25–44",
    "45_64": "45–64",
    "65_over": "65 and over",
  }))
    pct(
      `aged_${age}_pct_2021`,
      `Residents aged ${description}`,
      day21,
      [census("ts007a")],
      "All usual residents in TS007A",
      "Whole-number shares rounded together.",
    );
  pct(
    "living_alone_pct_2021",
    "One-person households",
    day21,
    [census("ts003")],
    "All households in TS003",
    "Whole-number shares rounded together.",
  );
  pct(
    "other_households_without_dependent_children_pct_2021",
    "Other household types without dependent children; includes housemates, all-student and all-66+ households, not a count of student homes or HMOs",
    day21,
    [census("ts003")],
    "All households in TS003",
    "Whole-number shares rounded together.",
  );
  pct("no_car_pct_2021", "Households with no car or van", day21, [census("ts045")], "All households in TS045");
  for (const [k, d] of Object.entries({ private_rented: "Private rented", social_rented: "Social rented", owned: "Owned" }))
    pct(`${k}_pct_2021`, `${d} households`, day21, [census("ts054")], "All households in TS054");
  pct(
    "overcrowded_pct_2021",
    "Households with one or more fewer bedrooms than required by Census bedroom standard",
    day21,
    [census("ts052")],
    "All households in TS052",
  );
  for (const [name, d, table] of [
    ["cars_households", "Total car availability households", "ks404ew"],
    ["no_car", "No car or van", "ks404ew"],
    ["tenure_households", "Total housing tenure households", "ks402ew"],
    ["private_rented", "Private rented households", "ks402ew"],
    ["social_rented", "Social rented households", "ks402ew"],
    ["owned", "Owned households", "ks402ew"],
  ])
    add(
      `census_${name}_2011`,
      d,
      "households",
      day11,
      [oldCensus(table), boundaries],
      null,
      "Blank: 2011 geography split, no comparable value.",
      "Whole merged 2011 areas summed to comparable 2021 geography.",
    );
  add("residents_mid_year_estimate", "ONS estimate of all usual residents", "people", `Mid-${facts.city.residentsYear}`, [pop]);
  add("residents_estimate_year", "Reference year of population estimate", "year", `Mid-${facts.city.residentsYear}`, [pop]);
  for (const [key, desc] of [
    ["code", "code"],
    ["name", "name"],
  ])
    add(`life_expectancy_msoa_${key}`, `Wider neighbourhood (MSOA) ${desc}`, "text", "2021", [boundaries, life]);
  for (const sex of ["male", "female"]) {
    for (const [key, desc] of [
      ["years", "estimate"],
      ["lci", "lower 95% confidence limit"],
      ["uci", "upper 95% confidence limit"],
    ])
      add(
        `life_expectancy_${sex}_${key}_2019_2023`,
        `${sex} period life expectancy at birth: ${desc}`,
        "years",
        "2019 to 2023",
        [life, boundaries],
        null,
        "Blank: ONS withheld or implausible value.",
        "MSOA estimate assigned to the LSOA, not its own estimate.",
      );
    add(
      `life_expectancy_${sex}_imputed_age_groups_2019_2023`,
      `Number of age groups for which ONS imputed underlying population or deaths data in the ${sex} estimate`,
      "age groups",
      "2019 to 2023",
      [life, boundaries],
      null,
      "Blank: no available imputation count; zero: no imputed age groups.",
      "MSOA estimate assigned to the LSOA, not its own estimate.",
    );
    add(
      `life_expectancy_${sex}_status_2019_2023`,
      `Whether the ${sex} life expectancy estimate is available`,
      "status",
      "2019 to 2023",
      [life, boundaries],
      null,
      "Unavailable: no reliable estimate in the published data; Available: an estimate is present.",
      "MSOA estimate assigned to the LSOA, not its own estimate.",
    );
  }
  const wardAgeSources = [voa, census("ts003"), boundaries];
  const wardAgeMethod =
    "OpenLiverpool estimate, not official ward observations. March 2026 published small-area counts allocated to wards using 2021 output-area household shares. Suppressed cells excluded; allocated counts can be fractional.";
  add(
    "estimated_built_before_1900_pct_2026",
    "Estimated share of homes of known age built before 1900 in the ward",
    "percent",
    "March 2026",
    wardAgeSources,
    "estimated_built_known_age_homes_2026",
    "Suppressed: no publishable pre-1900 estimate; blank: unavailable.",
    wardAgeMethod,
  );
  add(
    "estimated_built_known_age_homes_2026",
    "Estimated ward homes with a published construction period",
    "estimated homes",
    "March 2026",
    wardAgeSources,
    null,
    "Blank: unavailable.",
    wardAgeMethod,
  );
  add(
    "estimated_built_unknown_age_homes_2026",
    "Estimated ward homes with unknown construction period, from available source cells",
    "estimated homes",
    "March 2026",
    wardAgeSources,
    null,
    "Suppressed: unknown-age count withheld and no available count; blank: unavailable; zero: available zero.",
    wardAgeMethod,
  );
  for (const [name, definition] of [
    ["estimated_built_age_suppression_2026", "At least one allocated construction-period source cell is suppressed"],
    ["estimated_built_before_1900_suppression_2026", "At least one allocated pre-1900 source count is suppressed"],
    ["estimated_built_unknown_age_suppression_2026", "At least one allocated unknown-age source count is suppressed"],
  ])
    add(
      name,
      definition,
      "boolean",
      "March 2026",
      wardAgeSources,
      null,
      "true: suppression present; false: no corresponding suppression; blank: unavailable.",
      wardAgeMethod,
    );
  add("deprivation_decile_2025", "National IMD decile: 1 most deprived, 10 least", "ordinal decile", "2025", [imd]);
  pct(
    "fuel_poverty_pct_2024",
    "Households modelled as fuel poor (Low Income Low Energy Efficiency)",
    "2024",
    [fuel],
    "Modelled households",
  );
  pct(
    "fuel_poverty_estimated_ward_pct_2024",
    "Estimated fuel-poor households allocated by 2021 household shares to 2026 wards",
    "2024",
    [fuel, census("ts003"), boundaries],
    "Allocated modelled households",
    "Not official ward-level data; assumes similar rates within split LSOAs.",
  );
  pct(
    "fuel_poverty_estimated_split_household_share_pct_2024",
    "Share of estimated ward households allocated from split LSOAs",
    "2024",
    [fuel, census("ts003"), boundaries],
    "Allocated modelled households",
  );
  const shift = (label, years) => label.replace(/\b\d{4}\b/g, (y) => String(Number(y) - years));
  for (const [columns, period] of [
    [WHEN.salesColumns, WHEN.sales],
    [WHEN.salesColumnsBefore, shift(WHEN.sales, 10)],
  ]) {
    add(
      `typical_sold_price_${columns}`,
      "Median nominal price of standard sales of detached, semi-detached, terraced homes and flats",
      "GBP",
      period,
      [hmlr, pc],
      `standard_sales_${columns}`,
      "Blank: no matching standard sales.",
    );
    add(
      `standard_sales_${columns}`,
      "Number of matching standard residential transactions (Category A)",
      "transactions",
      period,
      [hmlr, pc],
    );
  }
  add("residential_sales_all_kinds", "All matching D/S/T/F residential sales in Categories A and B", "transactions", WHEN.sales, [
    hmlr,
    pc,
  ]);
  pct(
    "buy_to_let_company_repossession_sales_pct",
    "Category B share, including mortgaged buy-to-let, company sales and repossessions; not a measure of all landlord purchases",
    WHEN.sales,
    [hmlr, pc],
    "residential_sales_all_kinds",
  );
  for (const { columns, from, to } of Object.values(RESALES)) {
    const p = `${from} to ${to}; latest sales through ${WHEN.salesTo}`;
    add(`repeat_sales_homes_${columns}`, "Homes matched across both sale periods", "homes", p, [hmlr, pc]);
    pct(
      `repeat_sales_price_change_pct_${columns}`,
      "Median nominal change from first sale in earlier period to last sale in later period",
      p,
      [hmlr, pc],
      `repeat_sales_homes_${columns}`,
    );
    pct(
      `repeat_sales_real_price_change_pct_${columns}`,
      "Median real price change across matched sale pairs, adjusting each pair using CPI in its actual transaction months",
      p,
      [hmlr, pc, cpi],
      `repeat_sales_real_sample_homes_${columns}`,
    );
    add(
      `repeat_sales_real_sample_homes_${columns}`,
      "Matched homes included in the transaction-month CPI-adjusted median",
      "homes",
      p,
      [hmlr, pc, cpi],
      null,
      "Zero: no transaction-month real estimate in the loaded data.",
    );
  }
  for (const [k, d] of Object.entries({
    before_1900: "Before 1900",
    "1900_1929": "1900–1929",
    "1930_1964": "1930–1964",
    "1965_1999": "1965–1999",
    "2000_on": "2000 onwards",
  }))
    add(
      `built_${k}_pct`,
      `Homes built ${d}`,
      "percent",
      "March 2026",
      [voa],
      "built_known_age_homes",
      "Suppressed: source cell withheld; blank: no available share.",
      "Known-age homes exclude unknown and suppressed counts.",
    );
  for (const [k, d] of [
    ["built_known_age_homes", "Homes with published known-age counts"],
    ["built_unknown_age_homes", "Homes of unknown age"],
    ["built_total_homes", "All properties"],
  ])
    add(k, d, "homes", "March 2026", [voa], null, "Suppressed: source cell withheld.");
  add(
    "built_suppressed_cells_by_period",
    "Pipe-delimited counts of suppressed source cells for the five construction periods in chronological order; counts may exceed 1",
    "suppressed source cell count list",
    "March 2026",
    [voa],
  );
  add("council_tax_total_properties", "VOA total properties, rounded independently of bands", "properties", "March 2026", [voa]);
  for (const band of "abcdefgh")
    add(
      `council_tax_band_${band}_homes`,
      `Properties in council tax band ${band.toUpperCase()}`,
      "properties",
      "March 2026",
      [voa],
      null,
      "Suppressed: source cell withheld; 0: published zero.",
    );
  add(
    "average_council_tax_bill_2026_27",
    "Weighted annual full council tax bill before discounts; excludes parish/town additional charges",
    "GBP/year",
    "2026/27",
    [voa, bills],
    "Sum of published non-suppressed band counts",
  );
  pct(
    "council_tax_pct_of_price",
    "Estimated full annual council tax bill as share of median standard sale price",
    `2026/27 bill and ${WHEN.sales} prices`,
    [voa, bills, hmlr],
    "Median standard sale price",
  );
  for (const [kind, columns, period, src] of [
    ["electricity", WHEN.electricityYear, String(WHEN.electricityYear), electricity],
    ["gas", WHEN.gasColumns, WHEN.gasPeriod, gas],
  ]) {
    add(
      `${kind}_median_kwh_${columns}`,
      `Median domestic ${kind} meter consumption`,
      "kWh",
      period,
      [src],
      `${kind}_meters_${columns}`,
      "Blank: no published figure (not necessarily zero or no connection).",
      "Excludes zero/missing consumption; gas weather-adjusted.",
    );
    add(`${kind}_meters_${columns}`, `Included domestic ${kind} meters`, "meters", period, [src]);
  }
  pct(
    "gigabit_broadband_pct_jul26",
    "Homes that could order gigabit fixed broadband",
    "July 2026",
    [broadband],
    "Homes in Ofcom coverage dataset",
  );
  add("homes_unable_to_get_30mbps_jul26", "Homes unable to order 30 Mbit/s fixed broadband", "homes", "July 2026", [broadband]);
  for (const level of ["high", "medium", "low"])
    add(
      `addresses_${level}_flood_risk`,
      `Addresses with ${level} risk of surrounding land flooding from rivers, sea or heavy rain`,
      "addresses",
      null,
      [flood, pc],
      null,
      "Zero: sum of available postcode records, not necessarily complete coverage.",
    );
  add(
    "addresses_medium_or_high_flood_risk_per_postcode",
    "Medium/high-risk addresses per listed postcode (not share of addresses)",
    "addresses/postcode",
    null,
    [flood, pc],
    "Matching postcodes present in flood source",
    "Blank: unavailable; unlisted postcodes excluded.",
  );
  for (const [n, p] of [
    [`crimes_${WHEN.crimesColumns}`, WHEN.crimes],
    ["crimes_one_year_earlier", shift(WHEN.crimes, 1)],
    ["crimes_two_years_earlier", shift(WHEN.crimes, 2)],
  ])
    add(n, "Recorded crimes excluding anti-social behaviour", "records", p, [police, boundaries]);
  add(`antisocial_behaviour_${WHEN.crimesColumns}`, "Recorded anti-social behaviour", "records", WHEN.crimes, [
    police,
    boundaries,
  ]);
  add(`outcome_base_crimes_${WHEN.outcomesColumns}`, "Crime records included in outcome analysis", "records", WHEN.outcomes, [
    police,
    boundaries,
  ]);
  for (const [n, d] of [
    ["no_suspect", "No suspect identified"],
    ["court_result_pending_or_unavailable", "Awaiting court outcome or court result unavailable"],
  ])
    pct(
      `crimes_${n}_pct_${WHEN.outcomesColumns}`,
      d,
      WHEN.outcomes,
      [police, boundaries],
      `outcome_base_crimes_${WHEN.outcomesColumns}`,
    );
  add(
    `stop_and_searches_${WHEN.stopsColumns}`,
    "Police searches with location in ward (not unique people)",
    "searches",
    WHEN.stops,
    [police, boundaries],
  );
  pct(
    `stop_and_searches_no_further_action_pct_${WHEN.stopsColumns}`,
    "Searches recorded as no further action",
    WHEN.stops,
    [police, boundaries],
    `stop_and_searches_${WHEN.stopsColumns}`,
  );
  add(
    "deliberate_outdoor_fires_apr23_mar26",
    "Outdoor fires attended and judged deliberate by lead officer",
    "incidents",
    "April 2023 to March 2026",
    [fires, boundaries],
  );
  for (const [n, d] of [
    ["injuries", "All recorded casualties"],
    ["killed_or_seriously_hurt", "Killed or seriously injured casualties"],
  ])
    add(
      `road_${n}_in_or_on_edge_2023_2025`,
      d,
      "people",
      "2023 to 2025",
      [road, boundaries],
      null,
      "Zero: no recorded casualties.",
      "Within area or 20 metres of boundary; can count in both adjacent areas.",
    );
  add(
    "takeaways",
    "Takeaways and sandwich shops with matched postcodes",
    "businesses",
    null,
    [food, pc],
    null,
    "Zero: no matched businesses.",
    "Snapshot count, not an annual total; exact source extract date is in takeaways_extract_date.",
  );
  add(
    "takeaways_extract_date",
    "Date of the Food Standards Agency extract used for the takeaway count",
    "date (ISO 8601)",
    null,
    [food],
    null,
    "Blank: source extract date unavailable.",
  );
  for (const [key, definition, period, src] of [
    ["supermarket", "Supermarket", facts.city.marketDate, market],
    ["aldi_or_lidl", "Aldi or Lidl", facts.city.marketDate, market],
    ["bank_or_building_society", "Bank or building society", "December 2026", osm],
    ["post_office", "Post Office", facts.city.postDate, post],
    ["pharmacy", "Pharmacy", facts.city.pharmacyDate, pharmacy],
    ["state_primary_school", "State primary school", facts.city.schoolDate, schools],
    ["state_secondary_school", "State secondary school", facts.city.schoolDate, schools],
    ["train_station", "Train station", "April 2025 to March 2026", rail],
    ["council_library", "Council library", "December 2026", libraries],
  ])
    add(
      `median_metres_to_${key}_straight_line${key === "post_office" ? "_non_commercial_use_only" : ""}`,
      `Median straight-line distance from included postcode centres to nearest ${definition}`,
      "metres",
      period,
      [src, pc],
      "Included postcodes, equally weighted",
      "Blank: unavailable.",
      "Not a walking/driving distance; no individual visitor postcode used.",
    );
  add(
    `unemployment_claimants_${WHEN.claimsColumns}`,
    "Total Claimant Count, all claimant ages, rounded to nearest five (not unemployment)",
    "people",
    WHEN.claims,
    [claims],
  );
  pct(
    `unemployment_claimants_pct_of_16_64_${WHEN.claimsColumns}`,
    "Total Claimant Count divided by residents aged 16–64; numerator includes all claimant ages",
    WHEN.claims,
    [claims, pop],
    "Residents aged 16–64 in population estimates",
    "Latest month provisional; the May 2024 Universal Credit earnings-threshold change increased the count. Not an unemployment rate.",
  );
  add(
    "registered_betting_shop_addresses",
    "Distinct registered betting shop addresses including applications",
    "addresses",
    WHEN.betting,
    [bets, pc],
    null,
    "Zero: no matched registered addresses.",
    "Register not guaranteed complete or current.",
  );

  const file = (places, columns, name, geography) => ({
    filename: `open-liverpool${suffix}${name}.csv`,
    rows: places.length,
    geography,
    columns: Object.keys(columns).map((name) => {
      if (!result[name]) throw new Error(`Missing CSV metadata: ${name}`);
      return result[name];
    }),
  });
  const release = document.documentElement.dataset.release;
  return {
    schemaVersion: 2,
    runtimeRelease: /^[0-9a-f]{64}$/.test(release || "") ? release : null,
    renamedColumns: {
      shared_or_student_homes_pct_2021: "other_households_without_dependent_children_pct_2021",
      takeaways_2026: "takeaways",
    },
    borough: borough.name,
    files: [
      file(core.areas, COLUMNS, "", {
        unit: "Lower Layer Super Output Area",
        boundaryVintage: "2021",
        note: "Police areas use published LSOA codes; life expectancy uses a wider neighbourhood (MSOA).",
      }),
      file(core.wards, WARD_COLUMNS, "-wards", {
        unit: "Electoral ward",
        boundaryVintage: "December 2026",
        note: "Census and broadband use ONS best-fit output areas; sales, flood and food use matched postcodes; crimes and searches use published map points.",
      }),
    ],
    sources,
    notes: [
      "Periods are reference periods unless a source extract or retrieval date is stated. Null means unavailable or not applicable.",
      "Blank is not zero; columns with suppressed values retain the word Suppressed. Census counts include ONS disclosure control.",
      "Keep the source credits and terms with exports. Post Office-derived distances are non-commercial only. The MIT licence covers code, not these data; a null licence is not permission to reuse.",
      "Full attribution and reuse terms: https://github.com/Armadyl00/open-liverpool/blob/main/DATA-LICENCES.md",
      "Schema 2 renames two misleading columns without changing their figures and adds exact source counts and reliability fields.",
      "runtimeRelease identifies the content-addressed runtime when supplied by the build; otherwise it is null. It is not a Git commit or source publication date.",
      "Source dates are those in the currently loaded published assets; source retrieval timestamps and file hashes are not supplied by all assets.",
    ],
  };
}
