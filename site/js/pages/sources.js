/* Sources, limits and the download. */
function sources() {
  header("sources");
  const link = (u, t) => `<a href="${u}">${t}</a>`;
  main.innerHTML = `<div class="w text"><h1 tabindex="-1">Sources and limits</h1>
    <h2>What the areas are</h2><p>Figures cover 302 small areas used by the Census, each with roughly 1,000 to 3,800 people. We name each one after a street that is mostly inside it. The official name for them is Lower Layer Super Output Areas.</p>
    <h2>What the figures can’t tell you</h2><ul><li>Most describe an area, not a single street or home. Only the figures under “On” a street’s name are for the street itself: homes sold, crimes mapped on or near it, and food businesses.</li><li>Ward prices, resold homes, landlord and company purchases, flood risk, takeaways, betting shops, stop and searches and schools use the official ward boundary. Other ward figures are approximate. We add up the small areas that mostly fall inside each ward, but some areas cross a ward boundary. Postcodes show their official ward.</li><li>The Census was in March 2021, during the pandemic. Some answers may be unusual, especially where many students live.</li><li>2011 figures appear only where the area has the same boundary and a similar number of households, so rebuilt places don’t look like change.</li></ul>
    <div class="limits">
    <details class="more"><summary>Ages, who shares a home, and religion</summary>
    <p>These come from the Census in March 2021. Student areas may look different, as some students had gone home during the pandemic. The Office for National Statistics makes small changes to the counts so nobody can be picked out, and we round to whole numbers that add up to 100.</p>
    <p>Shared or student homes are those where the people aren’t one family, such as housemates, homes where everyone is a full-time student, and unrelated people who are all 66 or over. They aren’t the same as licensed HMOs, and we found no list of those to use.</p>
    <p>The religion question is voluntary. We group the smallest religions together and don’t rank areas by religion.</p>
    </details>
    <details class="more"><summary>Home prices</summary>
    <p>Sold prices are the middle price of the homes that happened to sell. We leave out areas and types with fewer than 10 sales, and sales that weren’t of a single home at full price.</p>
    <p>The number of homes sold on a street also counts those bought by landlords or companies and repossessions. It leaves out shops, offices and whole buildings, and homes sold only through a company changing hands. New sales can take months to reach the records, so the latest months are incomplete.</p>
    <p>Prices are not adjusted for inflation.</p>
    <p>Repeat sales match the postcode, number and street of homes sold in 2005 to 2007 and again from ${WHEN.resoldTo}. The price can also change because a home was improved or run down. A ward needs at least 10 matched homes. For inflation we use the Consumer Prices Index, comparing its average for ${WHEN.resoldTo} with 2005 to 2007.</p>
    </details>
    <details class="more"><summary>Council tax</summary>
    <p>The average is for full bills, before any discount. Bills use what homes were worth in 1991. Many households pay less through discounts or support, and homes that sell may not be typical of all homes.</p>
    </details>
    <details class="more"><summary>Homes bought by landlords or companies</summary>
    <p>Buy-to-let and company sales are the group Land Registry records as buy-to-lets bought with a mortgage, sales to companies and other bodies, and repossessions. It doesn’t say which is which. Landlords who paid cash are missed. Areas need at least 30 sales.</p>
    </details>
    <details class="more"><summary>Broadband</summary>
    <p>Broadband figures are the homes where a company told Ofcom it could supply each speed in July 2026. They don’t show what people have, what it costs or how fast it runs. Gigabit broadband can download 1,000 megabits a second. Low figures are often in blocks of flats. Mobile broadband isn’t counted. Ward figures add up the small areas mostly inside each ward.</p>
    </details>
    <details class="more"><summary>Flood risk</summary>
    <p>The Environment Agency counts the addresses, including businesses, where the land around has a high, medium or low chance of flooding from rivers, the sea or heavy rain. If there is more than one kind of risk it uses the highest. It doesn’t say whether water would get inside a building, and it leaves out flooding from sewers and drains. We show how many addresses are at risk and not a share, as the file doesn’t give the total. It has no entry for 379 of the 10,618 Liverpool postcodes we use, so some addresses may be missing. ${link("https://www.gov.uk/check-long-term-flood-risk", "Check an address on GOV.UK")}.</p>
    </details>
    <details class="more"><summary>Crimes</summary>
    <p>Police move each crime to a nearby point on the map to protect people, so some fall in the wrong area. Many crimes with a known suspect also end without a charge. We count anti-social behaviour separately, as it has no recorded result. Areas with fewer than 50 crimes get no share. The share with no suspect depends a lot on the kinds of crime in an area: thefts are rarely solved and drug crimes usually come with a suspect. To allow for that, each area also shows the share its own mix of crimes would give at Liverpool’s average for each kind. “Sent to court” includes cases still waiting for a result and ones where the result isn’t published. It doesn’t mean anyone was convicted.</p>
    <p>Crimes on a street are those police mapped “on or near” it. They cover its whole length and leave out about a quarter of crimes, which police place at somewhere like a supermarket, nightclub or car park, or which don’t match one street in our search. Police use a fixed set of map points, and many main roads, such as Seel Street and Kensington, have none in their name. We show no figure for a street with no listed crimes, as it doesn’t mean there were none. A few streets show too few sales, crimes or food businesses because the records spell their name differently.</p>
    <p>Crimes for every 1,000 residents use the 2021 Census. Crimes against visitors and workers count too, so places with many shops, bars or offices look high.</p>
    </details>
    <details class="more"><summary>Stop and search</summary>
    <p>Stop and search results are what police recorded at the time. “No further action” doesn’t say whether anything was found. Figures count searches, not people. Police move each location to a nearby map point. We count the points inside each official ward, so searches close to a boundary can land in the ward next door. Wards with fewer than 50 searches get no percentage. We leave out ${number(facts.city.stopsNowhere)} Merseyside searches with no location, as we can’t tell which were in Liverpool.</p>
    </details>
    <details class="more"><summary>Outdoor fires</summary>
    <p>Outdoor fires are those attended by the fire service from April 2023 to March 2026. Deliberate is the lead officer’s judgement on the day, not a proven crime, and an unknown cause counts as accidental. The list includes small fires in buildings, such as derelict ones. Larger building fires and most vehicle fires are recorded elsewhere, so this isn’t all arson. Areas with parks or open land can have more fires whoever lives there. Another 89 Merseyside outdoor fires have no known area, so some may be missing.</p>
    </details>
    <details class="more"><summary>Takeaways and food hygiene</summary>
    <p>Takeaways include sandwich shops, as the Food Standards Agency groups them together. “Not rated yet” often means a business is new or has a new owner. It doesn’t mean it is unclean. The lists cover every food business with a published address rated 0, 1 or 2, and every one last rated over five years ago, on ${day(facts.city.foodDate)}. The <a href="${foodUrl()}">food hygiene search</a> covers every Liverpool business with a published address. It matches street names to the ends of address lines and uses postcodes for areas and wards. Businesses without a match still appear by name. An old rating doesn’t mean a check is late: lower-risk places are inspected less often. Unrated places are left out of the figures on how old ratings are. A rating can change after a new inspection, so follow the link for the latest. The council comparison covers 11 councils: Liverpool, its neighbours Sefton, Knowsley and Wirral, and seven large English cities.</p>
    </details>
    <details class="more"><summary>Betting shops</summary>
    <p>Betting shops come from a register the Gambling Commission keeps from council notices. It includes applications as well as granted licences, and the Commission can’t promise it is complete or up to date, so some shops may have closed or never opened. We count each address once, which turns ${facts.city.betEntries} entries into ${facts.city.bets}. Records vary too much between councils to compare them fairly.</p>
    </details>
    <details class="more"><summary>Schools</summary>
    <p>School figures cover state primary, secondary and all-through schools, not special schools, nurseries, pupil referral units, colleges or private schools. Four schools with no published pupil numbers are missing here, but are in the Ofsted results. A school’s official number of places can be out of date, so some have more pupils than places.</p>
    </details>
    <details class="more"><summary>Ofsted results</summary>
    <p>Ofsted’s list covers state schools, including special schools, nursery schools and alternative provision, which is for pupils who can’t be at a mainstream school. Private schools, colleges and childcare aren’t on it.</p>
    <p>We show each school’s latest result in Ofsted’s own words and don’t rank schools or turn results into a score. Since November 2025 Ofsted has graded several parts of a school separately, on a scale from “urgent improvement” to “exceptional”. Before that it used “inadequate” to “outstanding”, and until September 2024 it also gave one overall grade. “Remains good” and “standards maintained” come from shorter visits, which didn’t give new grades. The older and newer scales can’t be compared, and an old result may not describe the school today. Some results come from before a school became an academy or changed trust, and we say so. Ofsted explains the <a href="https://www.gov.uk/guidance/understanding-ofsted-report-cards-and-grades">new grades</a>.</p>
    </details>
    <details class="more"><summary>Patients per GP</summary>
    <p>Patients per GP divides registered patients by full-time GP posts of 37.5 hours a week. It leaves out GPs in training and most short-term locums, and doesn’t count nurses, pharmacists or other staff. Some people registered here live outside the city or have moved away. A surgery gets its own figure only if it reported hours for all its GPs and they add up to at least one full-time post. The Liverpool and England figures include every surgery that reported a GP. Surgeries are shown at their main address. Where an official name includes a doctor’s name, we use the building’s name. The figures say nothing about waiting times or the quality of care.</p>
    </details>
    <details class="more"><summary>Fuel poverty</summary>
    <p>Fuel poverty figures are estimates. The government advises against reading much into small differences between small areas.</p>
    </details>
    <details class="more"><summary>Deprivation</summary>
    <p>Deprivation groups compare areas across England. Not everyone in a deprived area is deprived.</p>
    </details>
    <details class="more"><summary>Sewage spills</summary>
    <p>Storm overflows release rainwater mixed with sewage when sewers are too full. We include the ones inside the city boundary that empty into the Mersey, as reported by United Utilities. A counted spill is a regulator’s measure: one long release can count several times, and several short ones can count once. Overflows can run at the same time, so their hours can’t be added up to say how long sewage was entering the river. The figures don’t show how much came out or whether the water is safe.</p>
    </details>
    <details class="more"><summary>Train stations</summary>
    <p>Station figures are estimated entries plus exits, not people or journeys. Most come from ticket sales. The source works out one total for Central, Lime Street, Moorfields and James Street, and has shared it between them in the same proportions since 2011/12, so we show them together. Local tickets are included from 2008/09, more Saveaway and Trio tickets from 2019/20, and the method for Merseyside changed again in 2024/25 and 2025/26. Small changes between years may come from the counting. The regulator says use of Sandhills went up in line with attendances at Everton in 2025/26.</p>
    </details>
    <details class="more"><summary>Buildings on the maps</summary>
    <p>Coloured buildings share their area’s figure. They say nothing about the people inside.</p>
    <p>Many buildings aren’t labelled as homes, so we include unnamed ones shaped like houses, terraces or flats. Some homes will be missing and some other buildings will be included.</p>
    </details>
    </div>
    <h2>Where it comes from</h2><table class="credits"><thead><tr><th>Used for</th><th>Source</th><th>Date</th></tr></thead><tbody>
    <tr><td>People, ages, religion, who shares a home, cars, tenure and overcrowding</td><td>${link("https://www.nomisweb.co.uk/sources/census_2021", "Census 2021, Office for National Statistics")}</td><td>March 2021</td></tr>
    <tr><td>Fuel poverty</td><td>${link("https://www.gov.uk/government/statistics/sub-regional-fuel-poverty-data-2026-2024-data", "Sub-regional fuel poverty statistics")}</td><td>2024</td></tr>
    <tr><td>Deprivation</td><td>${link("https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025", "English indices of deprivation 2025")}</td><td>2025</td></tr>
    <tr><td>Sold prices</td><td>${link("https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads", "HM Land Registry Price Paid Data")}</td><td>To ${WHEN.salesTo}</td></tr>
    <tr><td>Council tax bills</td><td>${link("https://liverpool.gov.uk/council-tax/how-much", "Liverpool City Council")}</td><td>2026/27</td></tr>
    <tr><td>Crimes and results</td><td>${link("https://data.police.uk/data/", "data.police.uk, Merseyside Police")}</td><td>${WHEN.crimes}</td></tr>
    <tr><td>Stop and search</td><td>${link("https://data.police.uk/data/", "data.police.uk, Merseyside Police")}</td><td>${WHEN.stops}</td></tr>
    <tr><td>Outdoor fires</td><td>${link("https://www.gov.uk/government/statistics/fire-statistics-incident-level-datasets", "Fire statistics incident level datasets, Ministry of Housing, Communities and Local Government")}</td><td>April 2023 to March 2026</td></tr>
    <tr><td>Takeaways and ratings</td><td>${link("https://ratings.food.gov.uk/open-data", "Food Standards Agency, Food Hygiene Rating Scheme")}</td><td>${day(facts.city.foodDate)}</td></tr>
    <tr><td>Schools</td><td>${link("https://get-information-schools.service.gov.uk/", "Department for Education, Get Information about Schools")}</td><td>January 2026</td></tr>
    <tr><td>Ofsted results</td><td>${link("https://www.gov.uk/government/statistical-data-sets/monthly-management-information-ofsteds-school-inspections-outcomes", "Ofsted, monthly management information on state-funded schools")}</td><td>${day(facts.city.ofstedDate)}</td></tr>
    <tr><td>Broadband</td><td>${link("https://www.ofcom.org.uk/phones-and-broadband/coverage-and-speeds/connected-nations-2026", "Ofcom, Connected Nations 2026")}</td><td>July 2026</td></tr>
    <tr><td>Flood risk</td><td>${link("https://www.data.gov.uk/dataset/87b9fa90-86c8-45f1-9211-9496d66b7168", "Environment Agency, Flood risk: Postcode search tool data")}</td><td>Downloaded ${FLOOD_DATE}</td></tr>
    <tr><td>GP patients</td><td>${link("https://digital.nhs.uk/data-and-information/publications/statistical/patients-registered-at-a-gp-practice/december-2026", "NHS England, Patients Registered at a GP Practice")}</td><td>1 December 2026</td></tr>
    <tr><td>GPs</td><td>${link("https://digital.nhs.uk/data-and-information/publications/statistical/general-and-personal-medical-services/30-november-2026", "NHS England, General Practice Workforce")}</td><td>30 November 2026</td></tr>
    <tr><td>Betting shops</td><td>${link("https://www.gamblingcommission.gov.uk/public-register/premises", "Gambling Commission, register of gambling premises")}</td><td>${WHEN.bettingMonth}</td></tr>
    <tr><td>Storm overflows</td><td>${link("https://www.data.gov.uk/dataset/19f6064d-7356-466f-844e-d20ea10ae9fd/event-duration-monitoring-storm-overflows-annual-returns", "Environment Agency, Event Duration Monitoring annual return")}</td><td>2025</td></tr>
    <tr><td>Train stations</td><td>${link("https://dataportal.orr.gov.uk/statistics/usage/estimates-of-station-usage", "Office of Rail and Road, Estimates of station usage")}</td><td>April 2025 to March 2026</td></tr>
    <tr><td>Council tax bands and when homes were built</td><td>${link("https://www.gov.uk/government/statistics/council-tax-stock-of-properties-2026", "Council Tax: stock of properties, Valuation Office Agency")}</td><td>March 2026</td></tr>
    <tr><td>Area and ward boundaries</td><td>${link("https://geoportal.statistics.gov.uk/", "ONS Open Geography Portal")}</td><td>2021 and May 2025</td></tr>
    <tr><td>Postcodes</td><td>${link("https://osdatahub.os.uk/downloads/open/CodePointOpen", "OS Code-Point Open")}</td><td>2026</td></tr>
    <tr><td>Streets, buildings, parks and place names</td><td>${link("https://www.openstreetmap.org/copyright", "© OpenStreetMap contributors")}, under the Open Database Licence</td><td>December 2026</td></tr>
    <tr><td>Homes missing from OpenStreetMap</td><td>${link("https://osdatahub.os.uk/downloads/open/OpenMapLocal", "OS OpenMap Local")}</td><td>October 2026</td></tr></tbody></table>
    <p>Contains public sector information licensed under the ${link("https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", "Open Government Licence v3.0")}. Source: Office for National Statistics. © Environment Agency copyright and/or database right 2025. All rights reserved. Contains HM Land Registry data © Crown copyright and database right 2021. This data is licensed under the Open Government Licence v3.0. Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026.</p>
    <h2>Download the figures</h2><p><button class="btn csv">Download all 302 areas (CSV)</button></p>
    <h2>Privacy</h2><p>Searches happen on your device. Postcodes aren’t sent anywhere or added to links. There are no cookies, adverts or tracking. The public site is hosted by GitHub, which ${link("https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection", "records visitors’ IP addresses for security")}.</p></div>`;
  $(".csv").addEventListener("click", download);
  return "Sources and limits | Open Liverpool";
}

const COLUMNS = {
  area_code: (a) => a.c,
  named_after: (a) => a.n,
  ward: (a) => wardOf(a).n,
  postcode_district: (a) => a.pc,
  residents_2021: (a) => a.v[0],
  aged_under_15_pct_2021: (a) => a.x.aged[0],
  aged_15_24_pct_2021: (a) => a.x.aged[1],
  aged_25_44_pct_2021: (a) => a.x.aged[2],
  aged_45_64_pct_2021: (a) => a.x.aged[3],
  aged_65_over_pct_2021: (a) => a.x.aged[4],
  living_alone_pct_2021: (a) => a.x.living[0],
  shared_or_student_homes_pct_2021: (a) => a.x.living[2],
  deprivation_decile_2025: (a) => get(a, "decile"),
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
  built_before_1900_pct: (a) => a.age[0],
  built_1900_1929_pct: (a) => a.age[1],
  built_1930_1964_pct: (a) => a.age[2],
  built_1965_1999_pct: (a) => a.age[3],
  built_2000_on_pct: (a) => a.age[4],
  average_council_tax_bill_2026_27: (a) => a.x.bill,
  council_tax_pct_of_price: (a) => a.x.tax,
  buy_to_let_company_repossession_sales_pct: (a) => a.x.btl,
  gigabit_broadband_pct_jul26: (a) => a.x.giga,
  homes_unable_to_get_30mbps_jul26: (a) => a.x.online[1],
  addresses_high_flood_risk: (a) => a.x.risk[0],
  addresses_medium_flood_risk: (a) => a.x.risk[1],
  addresses_low_flood_risk: (a) => a.x.risk[2],
  [`crimes_${WHEN.crimesColumns}`]: (a) => a.x.crimes,
  [`antisocial_behaviour_${WHEN.crimesColumns}`]: (a) => a.x.antisocial,
  crimes_no_suspect_pct: (a) => a.x.crime,
  crimes_court_pct: (a) => a.x.court,
  deliberate_outdoor_fires_apr23_mar26: (a) => a.x.fires,
  takeaways_2026: (a) => a.x.take,
};
function download() {
  const cell = (v) => (/[", ]/.test(v) ? `"${v.replace(/"/g, '""')}"` : (v ?? ""));
  const rows = core.areas.map((a) => Object.values(COLUMNS).map((value) => cell(value(a))));
  const text = [Object.keys(COLUMNS), ...rows].map((r) => `${r.join(",")}\r\n`).join("");
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  save(url, "open-liverpool.csv");
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
