/* Sources, limits and the download. */
const LIFE_SOURCE =
  "https://www.ons.gov.uk/peoplepopulationandcommunity/healthandsocialcare/" +
  "healthandlifeexpectancies/datasets/healthstatelifeexpectancyestimatesformiddlelayersuperoutputareasenglandandwales";
function sources() {
  header("sources");
  const link = (u, t) => `<a href="${u}">${t}</a>`;
  main.innerHTML = `<div class="w text"><h1 tabindex="-1">Sources and limits</h1>
    <p class="lead">For ${borough.name}. See ${EVERYWHERE.filter((place) => place !== borough).map((place) => link(`${sectionUrl("sources", "", place)}`, `the same page for ${place.name}`))}.</p>
    <h2>What the areas are</h2><p>Figures cover ${core.areas.length} small areas used by the Census, each with roughly 1,000 to 3,800 people. We name each one after a street that is mostly inside it. The official name for them is Lower Layer Super Output Areas.</p>
    <h2>What the figures can’t tell you</h2><ul>
      <li>Only sales and food businesses are matched by street name. Other figures cover the area on the map or a whole ward.</li>
      <li>Compare’s distance and percentage-point differences use the rounded figures shown. Where a figure is a bound, such as “Under 50 m”, the gap is approximate.</li>
      <li>Compare orders different measures by the absolute gap divided by the population standard deviation of valid small-area figures. It uses the pair’s borough for local comparisons and both boroughs pooled for cross-borough comparisons, counting each area once. Exact-postcode distances use the same small-area reference for ordering. Missing or zero-variation figures have no rank. This order is descriptive, not statistical significance.</li>
      <li>Postcodes use their official ward. For Census and broadband figures, we use the ONS best fit of Census output areas to wards. These are smaller than the areas on the map.</li>
      <li>Council tax, gas and electricity use, outdoor fires and deprivation figures show the range across a ward’s small areas.</li>
      <li>The 2024 fuel poverty ward estimate uses the DESNZ modelled small-area household and fuel-poor household counts. Both are allocated to 2026 wards using the 2021 Census household shares in the ONS output-area lookup. This assumes similar rates and household growth within each split small area. It is not official ward-level data or a count of individual households. We retain the published small-area figures and report how much of each estimate relies on split areas. DESNZ cautions that small-area modelled estimates have substantial uncertainty and are unsuitable for fine rankings, comparisons of similar rates or detailed time trends.</li>
      <li>The ward estimate for homes built before 1900 uses published 2026 Council Tax counts for homes of known age. Suppressed counts are excluded. We split each small area’s counts using the share of 2021 Census households matched to each ward. The estimate assumes homes of different ages are distributed in the same proportions within each small area.</li>
      <li>A ward page lists every small area with homes in that ward, using the same ONS lookup. “Partly in this ward” means some of its homes are matched to another ward. The lookup puts each Census output area in one ward, so edges are approximate.</li>
      <li>The council’s ${link(borough.profiles, "ward profiles")} ${borough.profilesNote}</li>
      <li>The Census was in March 2021, during the pandemic. Some answers may be unusual, especially where many students live.</li>
      <li>We compare the same land in both censuses. Where whole 2011 areas merged, we add their counts before calculating percentages. We leave 2011 blank where an area split. Household numbers can change even when boundaries stay the same. Each percentage uses the household total for that question.</li>
    </ul>
    <div class="limits">
    <details class="more"><summary>Ages, who shares a home, ethnic group and religion</summary>
    <p>These come from the Census in March 2021. Student areas may look different, as some students had gone home during the pandemic. The Office for National Statistics makes small changes to the counts so nobody can be picked out, and we round age and household shares to whole numbers that add up to 100. Religion percentages use the published counts, rounded independently to one decimal place.</p>
    <p>Other households without dependent children is a Census category. It includes, for example, housemates, all-student households and households of unrelated people who are all aged 66 or over. The Census category does not identify student accommodation or licensed HMOs.</p>
    <p>Ethnic group is how people described themselves. We show percentages for the Census’s five main groups, and all ${ETHNIC_GROUPS.length} detailed groups with the number of people in each.</p>
    <p>Household categories overlap. A lone-parent family here is a single-family household. Dependent children are under 16, or aged 16 to 18 in full-time education and living with a parent, excluding those with a partner or child in the household. Spare bedrooms use the Census bedroom standard.</p>
    <p>Disability covers people whose day-to-day activities are limited by a long-term condition. Unpaid care includes people aged 5 and over helping someone because of illness, disability or old age. These shares are not adjusted for age. Census totals can differ slightly between tables because of disclosure controls.</p>
    <p>The religion question is voluntary. Open the full table to see all nine responses, including people who did not answer.</p>
    </details>
    <details class="more"><summary>Life expectancy</summary>
    <p>These are the Office for National Statistics’ period estimates of male and female life expectancy at birth for 2019 to 2023, with their published 95% confidence intervals. They summarise mortality during those five years, including the pandemic; they don’t predict how long a baby born there will live.</p>
    <p>The figures are published for Middle Layer Super Output Areas, which we call wider neighbourhoods. Each small area shows the figure for its own wider neighbourhood, found through the ONS output-area lookup, and names it. They aren’t the small area’s own figures. We don’t add or average them into ward figures. Where ONS flags imputation, the page says so. Estimates ONS lists as implausible aren’t shown.</p>
    </details>
    <details class="more"><summary>General health</summary>
    <p>Census 2021 asked people to describe their own health as very good, good, fair, bad or very bad. These self-reported answers are not diagnoses. Older populations tend to report worse health, so the raw counts and shares reflect each place’s age profile as well as its health.</p>
    <p>The separate age-standardised percentages from table TS037ASP adjust for different age profiles. ONS publishes them for boroughs, not small areas or wards. They are percentages rather than counts, so we show them separately from the five answers in table TS037.</p>
    </details>
    <details class="more"><summary>Home prices</summary>
    <p>The separate UK House Price Index from HM Land Registry uses a model to adjust for the changing characteristics of the homes sold. It is not an average or median of transaction prices. We show the arithmetic mean of the published monthly index values from 2013 onwards for each borough only (January 2023 = 100). Calendar years have 12 months; 2026 covers January to October. Recent index values are provisional and may be revised. We do not estimate the index for individual homes, streets, wards or small areas. Contains HM Land Registry data © Crown copyright and database right 2026.</p>
    ${facts.salesPublication ? `<p class="cap">Land Registry extract published ${day(facts.salesPublication)}; current sale prices cover ${WHEN.sales}.</p>` : ""}
    <p>Sold prices are the middle price of the homes that happened to sell. We show a price however few homes sold, and give the number of sales on each street and area page. A price from a handful of sales says more about those homes than about the area. We show every figure, but the lists of highest and lowest leave out areas with fewer than 30 sales. We leave out sales that weren’t of a single home at full price.</p>
    <p>The median is the middle price when sales are ordered from cheapest to most expensive. For a street we count matching Land Registry sales of houses and flats. Each sale counts, so a property sold twice counts twice. This includes additional sales such as repossessions. Only standard sales count towards the median, unless a street had none. We then use the other sales and say so. If one sale is used, we show its price. In Compare, the area median covers standard sales in the surrounding small area; the separate street figure covers the whole matched street in that borough, including stretches outside the selected area. The property type selector changes only the area median and its number of standard sales; the street figure always uses all types. A property type with no sales has no median.</p>
    <p>Shops, transactions marked “Other” and missing postcodes are left out. When a street name and small area match several published sections, shared-area sales are shown separately, without assigning them to an individual section or adding them to its count. A building may be registered under a side street or another spelling. Recent sales can take months to appear.</p>
    <p>Prices are not adjusted for inflation.</p>
    <p>Repeat sales match the postcode, number and street of the same home sold in two periods: ${RESALES.whole.from}, ${RESALES.decade.from} and ${RESALES.decade.to}. We group three years because few homes sell in two exact years, and name each group by its middle year. The first group is just before the 2008 crash and the last runs to ${WHEN.salesTo}. The price can also change because a home was improved or run down. We show how many homes matched. With only a few, one unusual sale can change the figure a lot, so the lists of highest and lowest leave out wards with fewer than 10.</p>
    <p>Period CPI is the change in the average Consumer Prices Index between the two three-year periods, shown as a benchmark. “Median real change” adjusts each matched sale pair by ONS monthly CPI (D7BT) for the actual transaction months, then takes the median. Older snapshots may instead show “After inflation”, an approximate adjustment using period CPI. Negative values indicate a loss in real terms.</p>
    ${facts.repeatCpiPublication ? `<p class="cap">ONS monthly CPI release published ${day(facts.repeatCpiPublication)}.</p>` : ""}
    </details>
    <details class="more"><summary>Household income and housing affordability</summary>
    <p>ONS household income estimates cover 2021 Middle Layer Super Output Areas (MSOAs) for April 2022 to March 2023, not individual streets, small areas or wards. We use the same official wider neighbourhood lookup as life expectancy. These are mean annual household incomes, not wages or individual earnings. Equivalised estimates adjust for household size and composition. Disposable income is net of tax and other deductions; after-housing-cost income also deducts rent or mortgage interest and certain housing charges. The four estimates are modelled separately, so subtracting them does not reliably give housing costs. Confidence intervals illustrate uncertainty.</p>
    <p>ONS borough affordability estimates for 2024/25 compare the median sale price with median equivalised disposable household income before housing costs, and mean private rent with scaled median gross income of privately renting households (excluding Housing Benefit recipients). The latter uses September rents. Both local authority ratios model incomes using local earnings data; they are indicators, not personal payment or lending estimates. The 2025 purchase edition uses a different income source from earlier editions. We do not divide borough rents or prices by the older neighbourhood income estimates.</p>
    </details>
    <details class="more"><summary>Wider neighbourhood names</summary>
    <p>Household income and life expectancy use the official 2021 ONS wider neighbourhoods (MSOAs). We display descriptive names from the ${link("https://houseofcommonslibrary.github.io/msoanames/MSOA-Names-2.3.csv", "House of Commons Library MSOA Names v2.3, 13 February 2026")}. These are not ward or street boundaries. The official names and codes remain in the data downloads.</p>
    <p>Contains Parliamentary information licensed under the ${link("https://www.parliament.uk/site-information/copyright/open-parliament-licence/", "Open Parliament Licence v3.0")}.</p>
    <div class="wide" role="region" aria-label="Wider neighbourhood names and codes" tabindex="0">${grid(
      ["Local name", "ONS name", "ONS code"],
      Object.entries(MSOA_NAMES)
        .filter(([, [name]]) => name.startsWith(borough.name + " "))
        .sort(([, [, a]], [, [, b]]) => a.localeCompare(b))
        .map(([code, [name, local]]) => [esc(local), esc(name), esc(code)]),
    )}</div>
    </details>
    <details class="more"><summary>Local Housing Allowance</summary>
    <p>The Department for Work and Pensions publishes monthly Universal Credit Local Housing Allowance rates for each Broad Rental Market Area (BRMA), not each council. The table uses the rates for April 2026 to March 2027 and the official 1 April 2026 BRMA boundaries. The rates were held at their April 2024 levels. We join the middle of every published postcode from Code-Point Open to the matching boundary, and list all BRMAs represented by postcodes in an area or ward. For a searched postcode, we show its own rental market area. No postcode is sent to a server.</p>
    <p>These are published UC monthly rates, which are not the same as converting Housing Benefit weekly rates into monthly equivalents. The actual help depends on eligibility, household circumstances and rent charged.</p>
    <p>The optional weekly rent comparison uses VOA Table 2 (30th-percentile weekly net rent, 1 October 2024 to 30 September 2025), Table 4 (weekly Housing Benefit LHA, April 2026 to March 2027) and the official Shadow List of Rents. We independently count sample rents at or below the weekly allowance and divide by all observations in the same BRMA and accommodation category. The rent sample includes new and renewal rents in payment, not advertised or currently available homes. Services ineligible for Housing Benefit are excluded, and Housing Benefit-supported rents are removed where possible. The latest sample was not used when setting the frozen LHA rates. These are sample observations, not every rental property or a claimant's personal shortfall.</p>
    </details>
    <details class="more"><summary>Home energy efficiency (EPC)</summary>
    <p>MHCLG's 29 October 2026 annual release uses cleaned, deduplicated valid EPC records lodged between April 2016 and March 2026, normally retaining the most recent record per dwelling. It covers around 52% of dwellings in England; not every home has a certificate, and ratings describe the home when assessed rather than its actual fuel use or current condition. The median EPC score uses bands A (92 or above) to G (20 or below); the C-or-better share counts ratings of 69 or above. We use the published small-area and local-authority figures, not individual addresses or street-level estimates. These tables do not publish local sample counts, so we do not estimate ward rates or average area medians. The 2026 release changed the methodology compared with older ONS figures. ${link("https://www.gov.uk/government/publications/energy-performance-of-new-and-existing-dwellings-in-england-and-wales-annual-technical-notes", "MHCLG technical notes")}.</p>
    </details>
    <details class="more"><summary>Gas and electricity</summary>
    <p>These are government figures from meter-level consumption estimates. We show the middle consuming domestic meter in each area and the included meter count. Meters with zero or missing consumption are excluded for both fuels. Gas is adjusted for weather and its domestic classification includes some small businesses; the gas count is not the number of homes connected to the gas grid. A blank published figure may mean no allocated meters, including disclosure reallocation, not zero use or no gas connections. An area can use more electricity because its homes are heated by it. The ${WHEN.electricityYear} electricity reporting year is mostly February ${WHEN.electricityYear} to January ${WHEN.electricityYear + 1} for domestic meters; half-hourly data uses the calendar year.</p>
    <p>${borough.name}’s figure is the government’s own. It says not to add small areas up, so wards show the lowest and highest.</p>
    <p>Average bills are published for Merseyside and North Wales together, for ${kwh(facts.city.electricityBill[2])} of standard electricity (not Economy 7) and ${kwh(facts.city.gasBill[2])} of gas. They include VAT and standing charges. Provisional estimates can be revised. We don’t work out a bill for each area, as that would be a guess.</p>
    </details>
    <details class="more"><summary>Unemployment benefits</summary>
    <p>The Claimant Count is the number of people on Universal Credit who have to look for work, or on Jobseeker’s Allowance. Some of them have low-paid jobs, and many people without work claim nothing or get other benefits, so it isn’t the unemployment rate. Counts are rounded to the nearest 5 and are published for wards and boroughs, not small areas. Nomis publishes the total Claimant Count, including claimants aged 65 or over, divided by the resident population aged 16–64; this is not the percentage of that age group who claim. We show the same month each year from 2019, by when Universal Credit had replaced Jobseeker’s Allowance for most new claims. From May 2024, DWP raised the Universal Credit administrative earnings threshold for full work search requirements, increasing the count independently of changes in employment. The latest month is provisional and can be revised. ${link("https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/methodologies/claimantcountqmi", "ONS Claimant Count methodology")}.</p>
    </details>
    <details class="more"><summary>Council tax</summary>
    <p>We estimate the average before discounts by weighting each band’s full bill by its published count of homes. The VOA rounds counts independently to tens. We exclude suppressed counts. Bills use what homes were worth in 1991. Many households pay less through discounts or support, and homes that sell may not be typical of all homes.${borough.parishes ? ` ${borough.parishes}` : ""}</p>
    </details>
    <details class="more"><summary>Buy-to-let, company sales and repossessions</summary>
    <p>Buy-to-let and company sales are the group Land Registry records as buy-to-lets bought with a mortgage, sales to companies and other bodies, and repossessions. It doesn’t say which is which. Cash purchases by landlords are missing. Category B sales take longer to register, so the latest share can rise as more records arrive. Each area shows the number of sales behind its share. The lists of highest and lowest leave out areas with fewer than 30.</p>
    </details>
    <details class="more"><summary>Broadband</summary>
    <p>Broadband figures are the homes where a company told Ofcom it could supply each speed in July 2026. They don’t show what people have, what it costs or how fast it runs. Gigabit broadband can download 1,000 megabits a second. Low figures are often in blocks of flats. Mobile broadband isn’t counted. We group Census output areas using the ONS ward lookup.</p>
    </details>
    <details class="more"><summary>Flood risk</summary>
    <p>The Environment Agency counts the addresses, including businesses, where the land around has a high, medium or low chance of flooding from rivers, the sea or heavy rain. If there is more than one kind of risk it uses the highest. It doesn’t say whether water would get inside a building, and it leaves out flooding from sewers and drains. A postcode takes the highest risk any address in it has. For areas and wards (including the per-postcode CSV figures), we divide the addresses at medium or high risk by the number of postcodes listed in the Environment Agency file. An unlisted postcode is not counted as zero risk. We can’t show a share of addresses, as the file doesn’t give the total. Don’t compare Liverpool with Sefton: most of the difference at the border comes from Sefton having more detailed local flood maps. It has no entry for ${borough.lacking.flood} ${borough.name} postcodes we use, so some addresses may be missing. ${link("https://www.gov.uk/check-long-term-flood-risk", "Check an address on GOV.UK")}.</p>
    </details>
    <details class="more"><summary>Crimes</summary>
    <p>Police move each crime to a nearby point on the map to protect people, so some fall in the wrong area. Many crimes with a known suspect also end without a charge. We count anti-social behaviour separately, as it has no recorded result. Each area shows the number of crimes behind its share. The lists of highest and lowest leave out areas with fewer than 50. The share with no suspect depends a lot on the kinds of crime in an area: thefts are rarely solved and drug crimes usually come with a suspect. To allow for that, each area also shows the share its own mix of crimes would give at ${borough.name}’s average for each kind. Court results are unavailable from June 2019 onwards. We count “Awaiting court outcome” and “Court result unavailable” together in the crime-type table and separately in the status table.</p>
    <p>A police map label such as “on or near” a street cannot give a reliable street total. We show crimes for areas and wards only. Areas use the police LSOA code, which identifies the area of the anonymised map point. Wards use the published map points and the ward boundaries of December 2026, whatever the police area code. ${number(facts.city.crimesOutsideWards)} crime records count towards ${borough.region} and their small area but have a map point outside ${borough.name}’s wards. ${number(facts.city.crimesFromNextDoor)} with an area code in a neighbouring borough have a map point inside them, so they count in the ward only. The ward totals won’t add up to the total for ${borough.region}. We use Merseyside Police’s records only, so the few crimes here that other forces recorded aren’t counted.</p>
    <p>Crime and anti-social behaviour totals cover ${WHEN.crimes}. The yearly and monthly counts go back three years and leave out anti-social behaviour. Outcomes cover ${WHEN.outcomes} so each case has at least six months to progress. Results may still change.</p>
    <p>Crimes per 1,000 residents divide recorded crimes (excluding anti-social behaviour) by the ONS estimate of all usual residents in mid-${facts.city.residentsYear}, multiply by 1,000. Displayed rates and map bands use whole numbers; area rankings use the unrounded ratio. The ONS small-area population estimates used here are accredited official statistics; the ward estimates are official statistics in development. Both may be revised. In places many people visit or work in, such as ${borough.busy}, the rate is high partly because crimes against them are counted while only residents are in the population. It isn’t a visitor’s or a resident’s chance of being a victim.</p>
    </details>
    <details class="more"><summary>Stop and search</summary>
    <p>Stop and search results are what police recorded at the time. “No further action” doesn’t say whether anything was found. Figures count searches, not people. Police move each location to a nearby map point. We count the points inside each official ward, so searches close to a boundary can land in the ward next door. A percentage from only a few searches can change a lot from year to year. We leave out ${number(facts.city.stopsNowhere)} Merseyside searches with no location, as we can’t tell which were in ${borough.name}.</p>
    </details>
    <details class="more"><summary>Outdoor fires</summary>
    <p>Outdoor fires are those attended by the fire service from April 2023 to March 2026. Deliberate is the lead officer’s judgement on the day, not a proven crime, and an unknown cause counts as accidental. The list includes small fires in buildings, such as derelict ones. Larger building fires and most vehicle fires are recorded elsewhere, so this isn’t all arson. Areas with parks or open land can have more fires whoever lives there. Another 89 Merseyside outdoor fires have no known area, so some may be missing.</p>
    </details>
    <details class="more"><summary>Takeaways and food hygiene</summary>
    <p>Takeaways include sandwich shops, as the Food Standards Agency groups them together. “Not rated yet” often means a business is new or has a new owner. It doesn’t mean it is unclean. The lists cover every food business with a published address rated 0, 1 or 2, and every one last rated over five years ago, on ${day(facts.city.foodDate)}. The <a href="${foodUrl()}">food hygiene search</a> covers every ${borough.name} business with a published address. Where a postcode is supplied, it matches street names to the ends of address lines and uses postcodes for areas and wards. Public business addresses without a postcode are included after checking the FSA’s published record, but are not assigned to an area, ward or street total. Other businesses without a match still appear by name. Hidden addresses are left out. Nearest uses straight-line distances from the selected postcode centre, not walking or driving routes. It uses FSA’s published coordinates or, where missing, the published postcode centre. For businesses without a postcode, a mapped location is used only where the FSA explicitly displays it publicly. Businesses without either location appear last. Postcode search stays in your browser. An old rating doesn’t mean a check is late: lower-risk places are inspected less often. Unrated places are left out of the figures on how old ratings are. A rating can change after a new inspection, so follow the link for the latest. The council comparison covers 11 councils: Liverpool, Sefton, neighbouring Knowsley and Wirral, and seven large English cities.</p>
    </details>
    <details class="more"><summary>Betting shops</summary>
    <p>These are registered addresses. Betting shops come from a register the Gambling Commission keeps from council notices. It includes applications as well as granted licences, and the Commission can’t promise it is complete or up to date, so some shops may have closed or never opened. We count each address once, which turns ${facts.city.betEntries} entries into ${facts.city.bets}. Records vary too much between councils to compare them fairly.</p>
    </details>
    <details class="more"><summary>Road injuries</summary>
    <p>These are people hurt in collisions on public roads that police recorded, published by the Department for Transport. Many minor injuries are never reported. Someone counts as killed if they died within 30 days. Police judged how serious each injury was, and serious ranges from a broken bone to a life-changing injury.</p>
    <p>Many areas and wards meet in the middle of a main road. We count everyone hurt inside an area or within 20 metres of its edge, so someone hurt on a boundary road counts on both sides. The ${borough.name} total counts each person once, so don’t add areas or wards together.</p>
    <p>${number(facts.city.hurtNearSchool)} of the ${number(facts.city.hurt)} people were hurt within 200 metres of an open state primary, secondary or all-through school, measured in a straight line from its registered point. We use the ${day(facts.city.schoolDate)} register, including neighbouring districts and schools without pupil data. Each casualty counts once in the borough total, even near several schools. That covers every hour of every day, and doesn’t mean they were pupils or that the school had anything to do with it. A person’s age isn’t always recorded, so the number of children is a minimum.</p>
    <p>The figures aren’t adjusted for traffic, so they can’t say how risky a road is.</p>
    </details>
    <details class="more"><summary>Schools</summary>
    <p>School distances use straight lines from postcode centres to open state primary and secondary schools, including all-through schools and neighbouring districts. Areas and wards show the median postcode distance. Catchments, admission chances and vacancies can’t be inferred from distance.</p>
    <p>Independent schools are listed separately. Free school meal figures cover state primary, secondary and all-through schools, not special schools, nurseries, pupil referral units, colleges or private schools. The census matches ${facts.schools.length} of ${facts.schools.length + facts.otherSchools.filter((s) => ["Primary", "Secondary", "All-through"].includes(s.k)).length} open mainstream schools. We match the January 2026 census to the open register by school identifier and education authority. We divide the number eligible by all pupils at those schools. Eligibility includes transitional protection but excludes universal infant meals alone. Performance tables use a different pupil group. Eligibility extended to all Universal Credit households at the start of the 2026/27 school year.</p>
    <p>Across all ${facts.city.censusSchools} state-funded primary and secondary records in the January census, including sixth-form institutions and schools whose identifiers have changed, ${number(facts.city.censusEligible)} of ${number(facts.city.censusPupils)} pupils were eligible (${tenth((100 * facts.city.censusEligible) / facts.city.censusPupils)}).</p>
    <p>The DfE overall absence percentage is the proportion of possible sessions missed, not the percentage of pupils persistently absent. Persistent absence covers enrolments aged 5–15 at state-funded primary, secondary and special schools in autumn and spring terms 2025/26. A persistently absent enrolment missed at least 10% of its possible sessions. A pupil who moves school may be counted at more than one school. We match the published school identifier exactly; nursery and alternative provision are outside this dataset, and a new school identifier does not inherit a predecessor’s figures. It is not a measure of school quality or of residents of a ward.</p>
    <p>May 2025 capacity and roll cover reception upwards, including sixth forms and excluding nursery places. Unfilled places are the difference where capacity exceeds roll, not vacancies for admission. ${facts.schools.filter((s) => s.capacity).length} of ${facts.schools.length} schools match by school identifier. Register capacity is a separate figure from the later school register.</p>
    </details>
    <details class="more"><summary>Nearest supermarket</summary>
    <p>Geolytix lists the shops of the main grocery chains. We use the ones bigger than 280 square metres (3,013 square feet), the size above which Sunday opening hours are limited. That includes frozen food shops such as Iceland. It leaves out small branches such as Tesco Express, independent shops, market stalls, and warehouses that need a membership. An area with good local grocers can look worse served than it is.</p>
    <p>We measure a straight line from the middle of each postcode to each shop, including shops just outside ${borough.region} but not across the ${borough === PLACES.liverpool ? "Mersey" : "Mersey or the Ribble"}. Real walks are longer, above all where a railway, main road or park is in the way. The figure for an area, a ward or ${borough.name} is the middle one of all its postcodes, however many homes each has. Shops that opened or closed recently may be wrong.</p>
    </details>
    <details class="more"><summary>Bus services nearby</summary>
    <p>Scheduled local bus pickups (GTFS route type 3) on Tuesday 5, Saturday 9 and Sunday 10 January 2027, from the Department for Transport's North West Bus Open Data Service feed dated 1 January 2027. We apply the calendar and exceptional service dates, count regular boarding opportunities and exclude terminal stops with no onward journey. After-midnight trips count on the actual civil date. The displayed stops must be served on the selected day. Frequent services means a stop with at least 48 scheduled daytime pickups (7am to 7pm): four per hour on average, not a fixed interval or the same route or destination.</p>
    <p>Distances are straight lines from Code-Point Open postcode centres to served stop coordinates in NaPTAN, allowing nearby stops outside Liverpool and Sefton but excluding stops across the Mersey or Ribble. The typical distance is the median across published postcodes, and coverage figures count postcodes, not residents. Two independently checked timetable-listed stops use BODS coordinates where the NaPTAN register is missing or inactive: Park Avenue in Formby and Woodend Lane in Speke. Searches stay on your device. These figures describe the selected dates, not current departures or actual walking routes. ${link("https://jp.merseytravel.gov.uk/", "Merseytravel journey planner")}.</p>
    <p>The separate “Bus trips within 400 m” figure counts each distinct daily trip once, in either direction within 400 m in a straight line of a postcode centre, using only active Merseyside NaPTAN stops, and is the median across an area’s postcodes. These measures are not added together: a bus can provide boarding opportunities at several stops.</p>
    </details>
    <details class="more"><summary>Air quality</summary>
    <p>Defra 2025 modelled annual background concentrations of nitrogen dioxide (NO₂) and fine particles (PM₂.₅), in µg/m³. We average the 1 km grid values at postcode centres. Roadside levels can differ.</p>
    <p>NO₂ is a gas associated with burning fuels, often from road traffic. PM₂.₅ consists of airborne particles up to 2.5 micrometres across. Lower concentrations reduce health risks. The ${link("https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants", "WHO 2021 recommended annual levels")} recommend 10 µg/m³ for NO₂ and 5 µg/m³ for PM₂.₅. These are health-based references, not legal limits or a guarantee of no harm below those levels; they are annual averages, not current or daily readings.</p>
    </details>
    <details class="more"><summary>Banks, Post Offices, pharmacies and libraries</summary>
    <p>These distances work the same way as the ones to supermarkets. Post Offices, pharmacies and libraries are placed in the middle of their own postcode, so a distance can be out by a street or so. Any of them may have moved, opened or closed since the lists were made.</p>
    <p>Post Office’s list has every branch that was trading in ${facts.city.postDate}. We leave out its Drop + Collect counters, which handle parcels but not first or second class post. The information may not be entirely up to date. The latest is on ${link("https://www.postoffice.co.uk/branch-finder", "Post Office Branch Finder")}.</p>
    <p>Pharmacies come from the NHS list of open pharmacies for the three months to ${facts.city.pharmacyDate}. We leave out those the NHS records as selling at a distance, which means online or by post, and those that only supply dressings and appliances.</p>
    <p>Libraries are the ones Liverpool and Sefton councils run themselves. Community-run, university and school libraries aren’t included, and neither are those in Knowsley or West Lancashire, so people near the edge may have one closer.</p>
    <p>Banks and building societies are the named ones on OpenStreetMap, which volunteers update. We haven’t included cash machines, because the national list needs permission to use and the free maps are missing too many.</p>
    </details>
    <details class="more"><summary>Bank branches</summary>
    <p>The yearly count is of workplaces registered as banks each March, from the Office for National Statistics. It is rounded to the nearest 5. It can include offices as well as branches, and doesn’t include building societies, credit unions or Post Offices.</p>
    <p>We start in 2012 because the earlier figures have sudden drops we couldn’t explain. Sefton’s falls from 160 to 50 between 2010 and 2011, and England’s falls by a fifth between 2011 and 2012.</p>
    <p>The map and the list of branches come from OpenStreetMap, which volunteers update. They include building societies, but not credit unions. They won’t match the yearly count.</p>
    </details>
    <details class="more"><summary>Ofsted results</summary>
    <p>Ofsted’s list covers state schools, including special schools, nursery schools and alternative provision, which is for pupils who can’t be at a mainstream school. Private schools, colleges and childcare aren’t on it.</p>
    <p>New schools can appear on the register before Ofsted lists them. We match inspections by school identifier and show each school’s latest result in Ofsted’s own words and don’t rank schools or turn results into a score. Since November 2025 Ofsted has graded several parts of a school separately, on a scale from “urgent improvement” to “exceptional”. Before that it used “inadequate” to “outstanding”, and until September 2024 it also gave one overall grade. “Remains good” and “standards maintained” come from shorter visits, which didn’t give new grades. The older and newer scales can’t be compared, and an old result may not describe the school today. Some results come from before a school became an academy or changed trust, and we say so. Ofsted explains the <a href="https://www.gov.uk/guidance/understanding-ofsted-report-cards-and-grades">new grades</a>.</p>
    <p>Where available, school details show the published Key Stage 2 and Key Stage 4 attainment and overall absence figures. DfE persistent absence, autumn and spring 2025/26, counts enrolments aged 5–15 missing at least 10% of sessions; it is not the percentage of sessions missed. The persistent absence count and denominator use the current school's URN and may be unavailable. <a href="${SCHOOL_ATTENDANCE_SOURCE}">Source</a>.</p>
    </details>
    <details class="more"><summary>Patients per GP</summary>
    <p>Patients per GP divides registered patients by full-time GP posts of 37.5 hours a week. It leaves out GPs in training and most short-term locums, and doesn’t count nurses, pharmacists or other staff. Some people registered here live outside ${borough.region} or have moved away. A surgery gets its own figure only if it reported hours for all its GPs and they add up to at least one full-time post. The ${borough.name} and England figures include every surgery that reported a GP. Surgeries are shown at their main address. Where an official name includes a doctor’s name, we use the building’s name. The figures say nothing about waiting times or the quality of care.</p>
    <p>October 2026 recorded appointments come from NHS England Annex 1, Tables 1, 2a, 2d and 2e, matched by each practice's ODS code. Booking intervals are not waits from the first request and do not measure live availability or care quality. Clinically urgent means General Consultation Acute; non-urgent means General Consultation Routine and Care Home Visit. Unknown timing remains in each denominator, as in the NHS release; where a category has no records we show a dash. These records cover all staff, not just GPs, and reflect differences in booking, patient preferences, urgency and recording practices. Workforce and patient figures above are from November and December 2026 respectively.</p>
    </details>
    <details class="more"><summary>Winter Fuel Payments</summary>
    <p>DWP Winter Fuel Payment tables show the number of people receiving a payment and, for 2024/25 and 2025/26, the number of beneficiaries including eligible partners. These overlap; do not add them together. In winter 2024/25 eligibility was limited to recipients of qualifying means-tested benefits; in winter 2025/26 most pensioners were eligible again. The latest qualifying week was 15–21 September 2025; data extracted in July 2026 and published <span data-winter-fuel-date>on the release date</span>. The figures exclude people who opted out before payment and do not include any HMRC recovery from people with income over £35,000. Published payment bands are counts of recipients and may not sum to the separately published total due to disclosure control. They are not estimates of net benefit retained, poverty, or current winter payments.</p>
    <p>These figures cover the whole borough, using local authority definitions in the official tables. The 2023/24 source uses 2011 Census output areas with May 2023 postcode lookup; 2024/25 and 2025/26 use 2021 output areas and April 2023 council boundaries. No ward or street estimates are shown. The 2024/25 publication reported beneficiary shares of residents aged 66 and over; this measure was discontinued in 2025/26, so we do not compare across winters on that basis.</p>
    </details>
    <details class="more"><summary>Fuel poverty</summary>
    <p>Fuel poverty figures are estimates. The government advises against reading much into small differences between small areas.</p>
    </details>
    <details class="more"><summary>Deprivation</summary>
    <p>${DEPRIVATION_SCALE} Very high is the most deprived fifth. The ranking describes the neighbourhood as a whole. Rank 1 is most deprived; deciles are groups of 10% of England’s neighbourhoods. Compare uses the national rank, not only the broader level.</p>
    <p>The seven domain ranks and deciles are taken directly from the corrected 2025 File 7 (17 November 2025), matched by the 2021 small-area code. Income and employment rates are the official shares of the relevant resident and working-age populations. The combined ranking uses weighted, transformed domain scores, so it is not an average of the ranks or deciles. Nearby neighbourhoods may share facilities yet differ in income, employment, health or other domains. These are neighbourhood statistics, not measures of individual streets or households.</p>
    </details>
    <details class="more"><summary>Fly-tipping recorded by council</summary>
    <p>Defra's <a href="https://www.gov.uk/government/statistics/fly-tipping-statistics-for-england/fly-tipping-statistics-for-england-2024-to-2025">official figures</a> cover incidents recorded by local authorities in financial years, April to March. Both Liverpool and Sefton used the reporting basis covering staff and customer reports in every year shown. The published rates use Defra's own mid-year population estimates. Data from 2019/20 use the revised reporting basis; earlier figures are not directly comparable. The figures exclude large incidents dealt with by the Environment Agency and most incidents on private land. Recording systems and practices may differ or change; this is not a count of all fly-tipping or a measure of council performance.</p>
    </details>
    <details class="more"><summary>Sewage spills</summary>
    <p>Storm overflows release rainwater mixed with sewage when sewers are too full. We include the ones inside the ${borough === PLACES.liverpool ? "city boundary that empty into the Mersey" : `${borough.name} boundary, whichever water they empty into. The regulator treats one that was monitored for less than 90% of the year as incomplete, and we mark those`}, as reported by United Utilities. A counted spill is a regulator’s measure: one long release can count several times, and several short ones can count once. Overflows can run at the same time, so their hours can’t be added up to say how long sewage was entering the water. The figures don’t show how much came out or whether the water is safe.</p>
    </details>
    <details class="more"><summary>Train stations</summary>
    <p>We measure straight lines from postcode centres to stations with recorded entries or exits in 2025/26. We include nearby stations outside the borough, excluding those across the ${borough === PLACES.liverpool ? "Mersey" : "Mersey or Ribble"}. Areas and wards show the median postcode distance.</p>
    <p>Station figures are estimated entries plus exits, not people or journeys. Most come from ticket sales. The source works out one total for Liverpool’s Central, Lime Street, Moorfields and James Street, and has shared it between them in the same proportions since 2011/12, so we show them together. Local tickets are included from 2008/09, more Saveaway and Trio tickets from 2019/20, and the method for Merseyside changed again in 2024/25 and 2025/26. Small changes between years may come from the counting. The regulator says use of Sandhills went up in line with attendances at Everton in 2025/26.</p>
    </details>
    <details class="more"><summary>Councillors, MPs and mentions in Parliament</summary>
    <p>Councillors are those listed just after the elections in May 2026, so later by-elections and changes of party aren’t shown. A ward can be split between constituencies. We list each one with postcodes in the ward.</p>
    <p>For mentions, we searched what was said in the Commons and Lords since January 2016 for the names of places in each ward, then read the results. For names that are common elsewhere, such as Kensington, Vauxhall and Walton, we mostly read speeches that also mention the Liverpool area or were made by a local member. We left out football clubs, titles such as Lord Wood of Anfield, constituencies, hospital trusts, Aintree’s hospital and Edge Hill University, which are elsewhere, and other places with the same name. Where it wasn’t clear which was meant, we left it out, so some will be missing. A speech counts once however often it says the name. More mentions don’t make a place better or worse.</p>
    <p>We don’t count Bootle or Southport, as those names usually mean the whole constituency. Wards whose names are ordinary words, such as Church and County, have no count either.</p>
    </details>
    <details class="more"><summary>Buildings on the maps</summary>
    <p>Coloured buildings share their area’s figure. They say nothing about the people inside.</p>
    <p>Many buildings aren’t labelled as homes, so we include unnamed ones shaped like houses, terraces or flats. Some homes will be missing and some other buildings will be included.</p>
    </details>
    </div>
    <h2>Where it comes from</h2><table class="credits"><thead><tr><th>Used for</th><th>Source</th><th>Date</th></tr></thead><tbody>
    <tr><td>Cars and housing tenure</td><td>${link("https://www.nomisweb.co.uk/datasets/ks017", "ONS KS017")} and ${link("https://www.nomisweb.co.uk/datasets/ks018", "KS018")}</td><td>April 2001</td></tr>
    <tr><td>Cars and housing tenure</td><td>${link("https://www.nomisweb.co.uk/datasets/c2011ks404ew", "ONS KS404EW")} and ${link("https://www.nomisweb.co.uk/datasets/c2011ks402ew", "KS402EW")} · ${link("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/LSOA11_LSOA21_LAD22_EW_LU_v5/FeatureServer/0", "ONS 2011 to 2021 area lookup (2022 districts)")}</td><td>27 March 2011</td></tr>
    <tr><td>General health, disability, care, main language, people, ages, ethnic group, religion, who shares a home, cars, tenure and overcrowding</td><td>${link("https://www.nomisweb.co.uk/sources/census_2021", "Census 2021, Office for National Statistics")}</td><td>March 2021</td></tr>
    <tr><td>Private rents</td><td>${link("https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukmonthlypricestatistics", "ONS Price Index of Private Rents")}</td><td>November 2026</td></tr>
    <tr><td>Primary attainment</td><td>${link("https://explore-education-statistics.service.gov.uk/find-statistics/key-stage-2-attainment/2025-26-revised/explore", "DfE Key Stage 2 (revised)")}</td><td>2025/26</td></tr>
    <tr><td>Secondary attainment</td><td>${link("https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/bf138f04-daa2-4759-b950-937a17a4c675", "DfE Key Stage 4 (provisional)")}</td><td>2025/26</td></tr>
    <tr><td>School absence</td><td>${link("https://explore-education-statistics.service.gov.uk/find-statistics/pupil-absence-in-schools-in-england/2025-26-autumn-and-spring-term/explore", "DfE pupil absence")}</td><td>Autumn and spring 2025/26</td></tr>
    <tr><td>Bus trips</td><td>${link("https://data.bus-data.dft.gov.uk/timetable/download/gtfs-file/north_west/", "DfT North West bus timetable")}</td><td>1 January 2027</td></tr>
    <tr><td>Bus stops</td><td>${link("https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes=280&dataFormat=csv", "DfT NaPTAN Merseyside")}</td><td>1 January 2027</td></tr>
    <tr><td>Bus services nearby</td><td>${link("https://data.bus-data.dft.gov.uk/timetable/download/gtfs-file/north_west/", "DfT Bus Open Data Service, North West GTFS")} · ${link("https://naptan.api.dft.gov.uk/swagger/index.html", "NaPTAN stop register")}</td><td>5, 9 and 10 January 2027 (feed 1 January 2027)</td></tr>
    <tr><td>Air quality</td><td>${link("https://www.gov.uk/government/publications/air-quality-compliance-assessment-2025-modelled-data-and-reports", "Defra modelled background pollution")}</td><td>2025</td></tr>
    <tr><td>Life expectancy</td><td>${link(LIFE_SOURCE, "Health state life expectancy estimates for MSOAs, Office for National Statistics")}</td><td>2019 to 2023</td></tr>
    <tr><td>Residents, for crime rates</td><td>${link("https://www.nomisweb.co.uk/datasets/pestoa2021", "Population estimates, Office for National Statistics")}</td><td>Mid-${facts.city.residentsYear}</td></tr>
    <tr><td>Unemployment benefits</td><td>${link("https://www.nomisweb.co.uk/datasets/ucjsa", "Claimant Count, Office for National Statistics")}</td><td>${WHEN.claims}</td></tr>
    <tr><td>Energy performance certificates</td><td>${link("https://www.gov.uk/government/statistical-data-sets/live-tables-on-energy-performance-of-new-and-existing-dwellings-in-england-and-wales-annual", "MHCLG annual EPC tables LT1 and LT2")}</td><td>April 2016 to March 2026</td></tr>
    <tr><td>Electricity use</td><td>${link("https://www.gov.uk/government/statistics/lower-and-middle-super-output-areas-electricity-consumption", "Small areas")} and ${link("https://www.gov.uk/government/statistics/regional-and-local-authority-electricity-consumption-statistics", "boroughs, Department for Energy Security and Net Zero")}</td><td>${WHEN.electricityYear}</td></tr>
    <tr><td>Gas use</td><td>${link("https://www.gov.uk/government/statistics/lower-and-middle-super-output-areas-gas-consumption", "Small areas")} and ${link("https://www.gov.uk/government/statistics/regional-and-local-authority-gas-consumption-statistics", "boroughs, Department for Energy Security and Net Zero")}</td><td>${WHEN.gasPeriod}</td></tr>
    <tr><td>Average energy bills</td><td>${link("https://www.gov.uk/government/statistical-data-sets/annual-domestic-energy-price-statistics", "Annual domestic energy bills, Department for Energy Security and Net Zero")}</td><td>Standard electricity: ${energyBillYear(facts.city.electricityBill)}; gas: ${energyBillYear(facts.city.gasBill)}</td></tr>
    <tr><td>Fuel poverty</td><td>${link("https://www.gov.uk/government/statistics/sub-regional-fuel-poverty-data-2026-2024-data", "Sub-regional fuel poverty statistics")}</td><td>2024</td></tr>
    <tr><td>Deprivation</td><td>${link("https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025", "English indices of deprivation 2025")}</td><td>2025</td></tr>
    <tr><td>UK House Price Index</td><td>${link("https://www.gov.uk/government/statistical-data-sets/uk-house-price-index-data-downloads-october-2026", "HM Land Registry UK HPI, monthly index")}</td><td>October 2026, published 16 December 2026</td></tr>
    <tr><td>Sold prices</td><td>${link("https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads", "HM Land Registry Price Paid Data")}</td><td>Current comparison: ${WHEN.sales}</td></tr>
    <tr><td>Household income</td><td>${link("https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/earningsandworkinghours/datasets/smallareaincomeestimatesformiddlelayersuperoutputareasenglandandwales", "ONS income estimates for small areas")}</td><td>FYE March 2023</td></tr>
    <tr><td>Housing affordability</td><td>${link("https://www.ons.gov.uk/peoplepopulationandcommunity/housing/datasets/housingpurchaseaffordabilitylocalauthorityareasenglandandwales", "ONS purchase affordability")} · ${link("https://www.ons.gov.uk/peoplepopulationandcommunity/housing/datasets/privaterentalaffordabilityengland", "ONS private rental affordability")}</td><td>FYE March 2025</td></tr>
    <tr><td>Weekly Housing Benefit LHA and local rent sample</td><td>${link("https://www.gov.uk/government/publications/local-housing-allowance-lha-rates-applicable-from-april-2026-to-march-2027", "VOA LHA tables 2 and 4")} · ${link("https://www.gov.uk/government/publications/shadow-list-of-rents-april-2026-collated-1st-october-2024-30th-september-2025", "Shadow List of Rents")}</td><td>Rents Oct 2024 to Sep 2025; LHA 2026/27</td></tr>
    <tr><td>Local Housing Allowance</td><td>${link("https://www.gov.uk/government/publications/universal-credit-local-housing-allowance-rates-2026-to-2027", "DWP monthly UC LHA rates")} · ${link("https://www.gov.uk/government/publications/broad-rental-market-area-boundary-data", "BRMA boundary data")}</td><td>April 2026 to March 2027</td></tr>
    <tr><td>Council tax bills</td><td>${link(borough.bills, borough.council)}</td><td>2026/27</td></tr>
    <tr><td>Crimes and anti-social behaviour</td><td>${link("https://data.police.uk/data/", "data.police.uk, Merseyside Police")}</td><td>${WHEN.crimes}</td></tr>
    <tr><td>Crime outcomes</td><td>${link("https://data.police.uk/data/", "data.police.uk, Merseyside Police")}</td><td>${WHEN.outcomes}</td></tr>
    <tr><td>Stop and search</td><td>${link("https://data.police.uk/data/", "data.police.uk, Merseyside Police")}</td><td>${WHEN.stops}</td></tr>
    <tr><td>Outdoor fires</td><td>${link("https://www.gov.uk/government/statistics/fire-statistics-incident-level-datasets", "Fire statistics incident level datasets, Ministry of Housing, Communities and Local Government")}</td><td>April 2023 to March 2026</td></tr>
    <tr><td>Takeaways and ratings</td><td>${link("https://ratings.food.gov.uk/open-data", "Food Standards Agency, Food Hygiene Rating Scheme")}</td><td>${day(facts.city.foodDate)}</td></tr>
    <tr><td>Open schools and register capacity</td><td>${link("https://get-information-schools.service.gov.uk/", "DfE, Get Information about Schools")}</td><td>${day(facts.city.schoolDate)}</td></tr>
    <tr><td>Free school meals and pupils</td><td>${link("https://explore-education-statistics.service.gov.uk/find-statistics/school-pupils-and-their-characteristics/2025-26", "DfE school census")}</td><td>January 2026</td></tr>
    <tr><td>Capacity and matching roll</td><td>${link("https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/d99443e1-1258-4894-b705-5bfb51751a37", "DfE school capacity survey")}</td><td>May 2025</td></tr>
    <tr><td>Persistent absence in schools</td><td>${link(SCHOOL_ATTENDANCE_SOURCE, "DfE school absence census")}</td><td>Autumn and spring terms 2025/26, published 15 October 2026</td></tr>
    <tr><td>Ofsted results</td><td>${link("https://www.gov.uk/government/statistical-data-sets/monthly-management-information-ofsteds-school-inspections-outcomes", "Ofsted, monthly management information on state-funded schools")}</td><td>${day(facts.city.ofstedDate)}</td></tr>
    <tr><td>Broadband</td><td>${link("https://www.ofcom.org.uk/phones-and-broadband/coverage-and-speeds/connected-nations-2026", "Ofcom, Connected Nations 2026")}</td><td>July 2026</td></tr>
    <tr><td>Flood risk</td><td>${link("https://www.data.gov.uk/dataset/87b9fa90-86c8-45f1-9211-9496d66b7168/flood-risk-postcode-search-tool-data", "Environment Agency, Flood risk: Postcode search tool data")}</td><td>Downloaded ${FLOOD_DATE}</td></tr>
    <tr><td>GP patients</td><td>${link("https://digital.nhs.uk/data-and-information/publications/statistical/patients-registered-at-a-gp-practice/december-2026", "NHS England, Patients Registered at a GP Practice")}</td><td>1 December 2026</td></tr>
    <tr><td>GP appointment timing</td><td>${link("https://digital.nhs.uk/data-and-information/publications/statistical/appointments-in-general-practice/october-2026", "NHS England, Appointments in General Practice")}</td><td>October 2026</td></tr>
    <tr><td>GPs</td><td>${link("https://digital.nhs.uk/data-and-information/publications/statistical/general-and-personal-medical-services/30-november-2026", "NHS England, General Practice Workforce")}</td><td>30 November 2026</td></tr>
    <tr><td>Supermarkets</td><td>${link("https://geolytix.com/blog/supermarket-retail-points/", "Geolytix, Retail Points")}</td><td>${facts.city.marketDate}</td></tr>
    <tr><td>Post Offices</td><td>${link("https://corporate.postoffice.co.uk/en/governance/key-reports-statements/network-report", "Post Office, list of branches")}</td><td>${facts.city.postDate}</td></tr>
    <tr><td>Pharmacies</td><td>${link("https://opendata.nhsbsa.net/dataset/consolidated-pharmaceutical-list", "NHS Business Services Authority, Consolidated Pharmaceutical List")} and ${link("https://opendata.nhsbsa.net/dataset/contractor-details", "Contractor Details")}</td><td>${facts.city.pharmacyDate}</td></tr>
    <tr><td>Council libraries</td><td>${link("https://liverpool.gov.uk/libraries/branch-libraries/", "Liverpool City Council")} and ${link("https://www.sefton.gov.uk/libraries", "Sefton Council")}</td><td>December 2026</td></tr>
    <tr><td>Road injuries</td><td>${link("https://www.gov.uk/government/statistical-data-sets/road-safety-open-data", "Road safety open data, Department for Transport")}</td><td>${roadYears()}</td></tr>
    <tr><td>Bank branches, yearly count</td><td>${link("https://www.nomisweb.co.uk/datasets/idbrlu", "UK Business Counts, Office for National Statistics")}</td><td>March 2012 to ${bankYear()[0]}</td></tr>
    <tr><td>Betting shops</td><td>${link("https://www.gamblingcommission.gov.uk/public-register/premises", "Gambling Commission, register of gambling premises")}</td><td>${WHEN.bettingMonth}</td></tr>
    <tr><td>Fly-tipping recorded by council</td><td>${link("https://www.gov.uk/government/statistics/fly-tipping-statistics-for-england/fly-tipping-statistics-for-england-2024-to-2025", "Defra local authority fly-tipping figures")}</td><td>April 2019 to March 2025</td></tr>

    <tr><td>Winter Fuel Payments</td><td>${link("https://www.gov.uk/government/collections/winter-fuel-payment-statistics", "DWP Winter Fuel Payment statistics")}</td><td data-winter-fuel-period>Loading…</td></tr>
    <tr><td>Storm overflows</td><td>${link("https://www.data.gov.uk/dataset/19f6064d-7356-466f-844e-d20ea10ae9fd/event-duration-monitoring-storm-overflows-annual-returns", "Environment Agency, Event Duration Monitoring annual return")}</td><td>2025</td></tr>
    <tr><td>Train stations</td><td>${link("https://dataportal.orr.gov.uk/statistics/usage/estimates-of-station-usage", "Office of Rail and Road, Estimates of station usage")}</td><td>April 2025 to March 2026</td></tr>
    <tr><td>Council tax bands and when homes were built</td><td>${link("https://www.gov.uk/government/statistics/council-tax-stock-of-properties-2026", "Council Tax: stock of properties, Valuation Office Agency")}</td><td>March 2026</td></tr>
    <tr><td>Councillors</td><td>${link("https://opencouncildata.co.uk/productsAndDownloads.php", "Open Council Data UK")}</td><td>May 2026</td></tr>
    <tr><td>Speeches and MPs</td><td>${link("https://hansard.parliament.uk/", "Hansard")} and ${link("https://members.parliament.uk/", "UK Parliament")}</td><td>2016 to December 2026</td></tr>
    <tr><td>Area and ward boundaries</td><td>${link("https://geoportal.statistics.gov.uk/", "ONS Open Geography Portal")}</td><td>2021 and December 2026</td></tr>
    <tr><td>Output areas to wards</td><td>${link("https://www.arcgis.com/home/item.html?id=2f38a8a3773f4c4ca880807a9049c6b6", "ONS best fit lookup")}</td><td>2021 to 2026</td></tr>
    <tr><td>Output areas to wider neighbourhoods</td><td>${link("https://geoportal.statistics.gov.uk/", "ONS output area, small area and MSOA lookup")}</td><td>2021</td></tr>
    <tr><td>Postcodes</td><td>${link("https://osdatahub.os.uk/downloads/open/CodePointOpen", "OS Code-Point Open")}</td><td>2026</td></tr>
    <tr><td>Streets, buildings, parks, place names and named bank branches</td><td>${link("https://www.openstreetmap.org/copyright", "© OpenStreetMap contributors")}, under the ${link("https://opendatacommons.org/licenses/odbl/1-0/", "Open Database Licence")}</td><td>December 2026</td></tr>
    <tr><td>Homes missing from OpenStreetMap</td><td>${link("https://osdatahub.os.uk/downloads/open/OpenMapLocal", "OS OpenMap Local")}</td><td>October 2026</td></tr></tbody></table>
    <p>Contains public sector information licensed under the ${link("https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", "Open Government Licence v3.0")}. Source: Office for National Statistics. © Environment Agency copyright and/or database right 2025. All rights reserved. Contains HM Land Registry data © Crown copyright and database right 2021. This data is licensed under the Open Government Licence v3.0. Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Contains National Statistics data © Crown copyright and database right 2026.</p>
    <p>Our map files, which combine OpenStreetMap with Ordnance Survey buildings, are shared under the ${link("https://opendatacommons.org/licenses/odbl/1-0/", "Open Database Licence")}.</p>
    <p>© Environment Agency copyright and/or database right 2026. Copyright © 2026 NHS England. Contains information from NHS England, licenced under the current version of the Open Government Licence. © Crown copyright 2026. Contains Parliamentary information licensed under the ${link("https://spdx.org/licenses/OPL-UK-3.0.html", "Open Parliament Licence v3.0")}. Inspection results come from Ofsted. Supermarket locations come from Geolytix Retail Points. They contain Ordnance Survey data © Crown copyright and database right 2021, Royal Mail data © Royal Mail copyright and database right 2021 and National Statistics data © Crown copyright and database right 2021.</p>
    <p>Post Office locations contain information licensed under the ${link("https://www.nationalarchives.gov.uk/doc/non-commercial-government-licence/version/2/", "Non-Commercial Government Licence v2.0")}, so you can’t reuse them, or the distances worked out from them, to make money.</p>
    <div class="notices"></div>
    <h2>Download the figures</h2>
    <p class="cap">The Post Office distance column in both CSVs is for non-commercial use only.</p>
    <p><button class="btn csv">Download all ${core.areas.length} ${borough.name} areas (CSV)</button> <button class="btn csv-wards">Download all ${core.wards.length} ${borough.name} wards (CSV)</button></p>
    <p><button class="btn csv-metadata">Download the CSV data dictionary (JSON)</button></p>
    <p><button class="btn csv-claim-history">Download ${borough.name} Claimant Count history (CSV)</button></p>
    <p class="cap">Borough counts for all claimant ages and rates per 100 residents aged 16–64, in the same month each year. Blank historical counts are unavailable. Latest month provisional; source and licence included.</p>
    <p class="cap">Column definitions, units, periods, sources and reuse terms for both CSVs. Keep the dictionary with the files.</p>
    <p class="cap">The area CSV includes household counts from the 27 March 2011 Census (ONS KS404EW for cars and KS402EW for tenure). Blank 2011 cells mark split boundaries.</p>
    <p class="cap">The ward file leaves out figures that are only published for small areas.</p>
    <h2>Privacy</h2><p>Searches happen on your device. Postcodes aren’t sent anywhere or added to links. Opening a result loads the page or map for that area or street, so the web host can see which one you opened. If you open or refresh a link to a topic, filter or comparison, it can see that link too. There are no cookies or adverts. The public site is hosted by Cloudflare, which ${link("https://www.cloudflare.com/privacypolicy/", "handles visitors’ IP addresses")} to deliver and protect it. ${link("https://www.cloudflare.com/web-analytics/", "Cloudflare Web Analytics")} counts visits and page speed without cookies.</p></div>`;
  const fuelDate = $("[data-winter-fuel-date]");
  const fuelPeriod = $("[data-winter-fuel-period]");
  OL.load("winter-fuel").then(
    ({ winters, latestWinter, sources }) => {
      if (!fuelDate.isConnected) return;
      const published = day(sources.find((source) => source.winter === latestWinter).publication);
      fuelDate.textContent = published;
      fuelPeriod.textContent = `Winter ${winters[0].replace("-", "/")} to winter ${latestWinter.replace("-", "/")}; latest publication ${published}`;
    },
    () => {
      if (!fuelDate.isConnected) return;
      fuelDate.textContent = "the official release date";
      fuelPeriod.textContent = "Unavailable";
    },
  );
  const credits = $(".notices");
  const embedded = $("#licences");
  if (embedded) {
    credits.innerHTML = '<details class="more"><summary>Software licences and data credits</summary><pre></pre></details>';
    $("pre", credits).textContent = embedded.content.textContent;
  } else if (ROOT) {
    credits.innerHTML = `<p><a href="${esc(ROOT)}licences.txt">Software licences and data credits</a></p>`;
  } else {
    credits.innerHTML =
      '<p>Software licences for <a href="vendor/leaflet-LICENSE.txt">Leaflet</a> and <a href="vendor/cabin-OFL.txt">Cabin</a>.</p>';
  }
  const suffix = borough.path && `-${borough.path.slice(0, -1)}`;
  $(".csv").addEventListener("click", () => download(core.areas, COLUMNS, `open-liverpool${suffix}.csv`));
  $(".csv-wards").addEventListener("click", () => download(core.wards, WARD_COLUMNS, `open-liverpool${suffix}-wards.csv`));
  $(".csv-claim-history").addEventListener("click", () =>
    download(facts.city.claimYears, CLAIM_HISTORY_COLUMNS, `open-liverpool${suffix}-claimant-history.csv`),
  );
  $(".csv-metadata").addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(csvMetadata(suffix), null, 2)], { type: "application/json" }));
    save(url, `open-liverpool${suffix}-data-dictionary.json`);
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  });
  return `Sources and limits for ${borough.name} | Open Liverpool`;
}

const COLUMNS = {
  area_code: (a) => a.c,
  named_after: (a) => a.n,
  ward_with_most_homes: (a) => wardOf(a).n,
  postcode_district: (a) => a.pc,
  residents_2021: (a) => a.v[0],
  ...Object.fromEntries(
    [
      "households",
      "olderAlone",
      "lone",
      "loneKids",
      "children",
      "bedsBase",
      "spare",
      "carsBase",
      "noCar",
      "twoCars",
      "disabled",
      "people",
      "overFive",
      "carers",
      "healthBase",
      ...GENERAL_HEALTH_ROWS.map(([k]) => k),
      "religionBase",
      ...FAITH_ROWS.map(([k]) => k),
    ].map((k) => [
      "census_" +
        k
          .replace(/([a-z])([A-Z])/g, "$1_$2")
          .replaceAll(" ", "_")
          .toLowerCase() +
        "_2021",
      (a) => a.x.census[k],
    ]),
  ),
  residents_mid_year_estimate: (a) => a.x.residents,
  residents_estimate_year: () => facts.city.residentsYear,
  aged_under_15_pct_2021: (a) => a.x.aged[0],
  aged_15_24_pct_2021: (a) => a.x.aged[1],
  aged_25_44_pct_2021: (a) => a.x.aged[2],
  aged_45_64_pct_2021: (a) => a.x.aged[3],
  aged_65_over_pct_2021: (a) => a.x.aged[4],
  life_expectancy_msoa_code: (a) => a.x.life.m[0],
  life_expectancy_msoa_name: (a) => a.x.life.m[1],
  life_expectancy_male_years_2019_2023: (a) => a.x.life.male?.[0],
  life_expectancy_male_lci_2019_2023: (a) => a.x.life.male?.[1],
  life_expectancy_male_uci_2019_2023: (a) => a.x.life.male?.[2],
  life_expectancy_male_imputed_age_groups_2019_2023: (a) => a.x.life.male?.[3],
  life_expectancy_male_status_2019_2023: (a) => (a.x.life.male?.[0] == null ? "Unavailable" : "Available"),
  life_expectancy_female_years_2019_2023: (a) => a.x.life.female?.[0],
  life_expectancy_female_lci_2019_2023: (a) => a.x.life.female?.[1],
  life_expectancy_female_uci_2019_2023: (a) => a.x.life.female?.[2],
  life_expectancy_female_imputed_age_groups_2019_2023: (a) => a.x.life.female?.[3],
  life_expectancy_female_status_2019_2023: (a) => (a.x.life.female?.[0] == null ? "Unavailable" : "Available"),
  living_alone_pct_2021: (a) => a.x.living[0],
  other_households_without_dependent_children_pct_2021: (a) => a.x.living[2],
  deprivation_decile_2025: (a) => get(a, "decile"),
  census_cars_households_2011: (a) => a.x.census2011?.carsBase,
  census_no_car_2011: (a) => a.x.census2011?.nocar,
  census_tenure_households_2011: (a) => a.x.census2011?.tenureBase,
  census_private_rented_2011: (a) => a.x.census2011?.private,
  census_social_rented_2011: (a) => a.x.census2011?.social,
  census_owned_2011: (a) => a.x.census2011?.owned,
  census_tenure_households_2021: (a) => a.x.census.tenureBase,
  census_owned_2021: (a) => a.x.census.owned,
  census_social_2021: (a) => a.x.census.social,
  census_private_landlord_or_agency_2021: (a) => a.x.census.landlord,
  no_car_pct_2021: (a) => get(a, "nocar"),
  private_rented_pct_2021: (a) => get(a, "private"),
  social_rented_pct_2021: (a) => get(a, "social"),
  owned_pct_2021: (a) => get(a, "owned"),
  fuel_poverty_pct_2024: (a) => get(a, "fuel"),
  overcrowded_pct_2021: (a) => get(a, "crowded"),
  [`typical_sold_price_${WHEN.salesColumns}`]: (a) => a.sold[0],
  [`standard_sales_${WHEN.salesColumns}`]: (a) => a.sold[1],
  [`typical_sold_price_${WHEN.salesColumnsBefore}`]: (a) => a.sold[2],
  [`standard_sales_${WHEN.salesColumnsBefore}`]: (a) => a.sold[3],
  built_before_1900_pct: (a) => a.age.shares[0] ?? (a.age.suppressed[0] ? "Suppressed" : ""),
  built_1900_1929_pct: (a) => a.age.shares[1] ?? (a.age.suppressed[1] ? "Suppressed" : ""),
  built_1930_1964_pct: (a) => a.age.shares[2] ?? (a.age.suppressed[2] ? "Suppressed" : ""),
  built_1965_1999_pct: (a) => a.age.shares[3] ?? (a.age.suppressed[3] ? "Suppressed" : ""),
  built_2000_on_pct: (a) => a.age.shares[4] ?? (a.age.suppressed[4] ? "Suppressed" : ""),
  built_known_age_homes: (a) => a.age.known,
  built_unknown_age_homes: (a) => a.age.unknown ?? "Suppressed",
  built_total_homes: (a) => a.age.total,
  built_suppressed_cells_by_period: (a) => a.age.suppressed.join("|"),
  average_council_tax_bill_2026_27: (a) => a.x.bill,
  council_tax_total_properties: (a) => a.x.bandTotal,
  ...Object.fromEntries(
    Array.from("abcdefgh", (band, i) => [`council_tax_band_${band}_homes`, (a) => a.x.bandCounts[i] ?? "Suppressed"]),
  ),
  council_tax_pct_of_price: (a) => a.x.tax,
  residential_sales_all_kinds: (a) => a.x.sales,
  buy_to_let_company_repossession_sales_pct: (a) => a.x.btl,
  [`electricity_median_kwh_${WHEN.electricityYear}`]: (a) => a.x.electricity?.[0],
  [`electricity_meters_${WHEN.electricityYear}`]: (a) => a.x.electricity?.[1],
  [`gas_median_kwh_${WHEN.gasColumns}`]: (a) => a.x.gas?.[0],
  [`gas_meters_${WHEN.gasColumns}`]: (a) => a.x.gas?.[1],
  gigabit_broadband_pct_jul26: (a) => a.x.giga,
  homes_unable_to_get_30mbps_jul26: (a) => a.x.online[1],
  addresses_high_flood_risk: (a) => a.x.risk[0],
  addresses_medium_flood_risk: (a) => a.x.risk[1],
  addresses_low_flood_risk: (a) => a.x.risk[2],
  addresses_medium_or_high_flood_risk_per_postcode: (a) => a.x.floodEach,
  [`crimes_${WHEN.crimesColumns}`]: (a) => a.x.crimes,
  crimes_one_year_earlier: (a) => a.x.crimeYears[1],
  crimes_two_years_earlier: (a) => a.x.crimeYears[0],
  [`antisocial_behaviour_${WHEN.crimesColumns}`]: (a) => a.x.antisocial,
  [`outcome_base_crimes_${WHEN.outcomesColumns}`]: (a) => a.x.outcomeCrimes,
  [`crimes_no_suspect_pct_${WHEN.outcomesColumns}`]: (a) => a.x.crime,
  [`crimes_court_result_pending_or_unavailable_pct_${WHEN.outcomesColumns}`]: (a) => a.x.court,
  deliberate_outdoor_fires_apr23_mar26: (a) => a.x.fires,
  road_injuries_in_or_on_edge_2023_2025: (a) => a.x.hurt,
  road_killed_or_seriously_hurt_in_or_on_edge_2023_2025: (a) => a.x.hurtBadly,
  takeaways: (a) => a.x.take,
  takeaways_extract_date: () => facts.city.foodDate,
  median_metres_to_supermarket_straight_line: (a) => a.x.market,
  median_metres_to_aldi_or_lidl_straight_line: (a) => a.x.discount,
  median_metres_to_bank_or_building_society_straight_line: (a) => a.x.bank,
  median_metres_to_post_office_straight_line_non_commercial_use_only: (a) => a.x.post,
  median_metres_to_pharmacy_straight_line: (a) => a.x.pharmacy,
  median_metres_to_state_primary_school_straight_line: (a) => a.x.primary,
  median_metres_to_state_secondary_school_straight_line: (a) => a.x.secondary,
  median_metres_to_train_station_straight_line: (a) => a.x.rail,
  median_metres_to_council_library_straight_line: (a) => a.x.library,
};
// The same columns, without those that describe an area or have no figure for a whole ward.
const NOT_FOR_WARDS =
  /^(census_.*_2011$|area_code|named_after|ward_with|postcode_district|deprivation|fuel_poverty|life_expectancy|built_|average_council_tax|council_tax|electricity|gas_|deliberate_outdoor_fires)/;
const WARD_COLUMNS = {
  ward_code: (w) => w.c,
  ward: (w) => w.n,
  estimated_built_before_1900_pct_2026: (w) => w.x.old ?? (w.x.ageCoverage?.pre1900Suppressed ? "Suppressed" : ""),
  estimated_built_known_age_homes_2026: (w) => w.x.ageCoverage?.known,
  estimated_built_unknown_age_homes_2026: (w) =>
    w.x.ageCoverage?.unknownSuppressed && !w.x.ageCoverage.unknown ? "Suppressed" : w.x.ageCoverage?.unknown,
  estimated_built_age_suppression_2026: (w) => w.x.ageCoverage?.suppressed,
  estimated_built_before_1900_suppression_2026: (w) => w.x.ageCoverage?.pre1900Suppressed,
  estimated_built_unknown_age_suppression_2026: (w) => w.x.ageCoverage?.unknownSuppressed,
  fuel_poverty_estimated_ward_pct_2024: (w) => wardFuelRate(w),
  fuel_poverty_estimated_split_household_share_pct_2024: (w) => wardFuelSplit(w),
  ...Object.fromEntries(Object.entries(COLUMNS).filter(([name]) => !NOT_FOR_WARDS.test(name))),
  [`stop_and_searches_${WHEN.stopsColumns}`]: (w) => w.x.stopCount,
  [`stop_and_searches_no_further_action_pct_${WHEN.stopsColumns}`]: (w) => w.x.stops,
  ...Object.fromEntries(
    Object.entries(RESALES).flatMap(([span, { columns }]) => [
      [`repeat_sales_homes_${columns}`, (w) => w.x.twice[span].all?.[1] ?? 0],
      [`repeat_sales_price_change_pct_${columns}`, (w) => w.x.twice[span].all?.[0]],
      [`repeat_sales_real_price_change_pct_${columns}`, (w) => w.x.twice[span].all?.[3]],
      [`repeat_sales_real_sample_homes_${columns}`, (w) => (w.x.twice[span].all?.[3] == null ? 0 : w.x.twice[span].all[1])],
    ]),
  ),
  [`unemployment_claimants_${WHEN.claimsColumns}`]: (w) => w.x.claimants,
  [`unemployment_claimants_pct_of_16_64_${WHEN.claimsColumns}`]: (w) => w.x.claims,
  registered_betting_shop_addresses: (w) => w.x.bets,
};
// Separate from the area and ward CSVs: this is a borough-level historical series.
const CLAIM_HISTORY_COLUMNS = {
  borough: () => borough.name,
  reference_period: ([year]) => `${WHEN.claims.split(" ")[0]} ${year}`,
  claimant_count_all_ages: ([, , count]) => count,
  claimants_per_100_residents_aged_16_64: ([, rate]) => rate,
  period_status: ([year]) => (String(year) === WHEN.claims.split(" ").at(-1) ? "Provisional" : ""),
  source: () => "Office for National Statistics, Claimant Count (Nomis NM_162_1): https://www.nomisweb.co.uk/datasets/ucjsa",
  licence: () => "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
};
function download(places, columns, file) {
  const cell = (v) => (/[", ]/.test(v) ? `"${v.replace(/"/g, '""')}"` : (v ?? ""));
  const rows = places.map((p) => Object.values(columns).map((value) => cell(value(p))));
  const text = [Object.keys(columns), ...rows].map((r) => `${r.join(",")}\r\n`).join("");
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  save(url, file);
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
