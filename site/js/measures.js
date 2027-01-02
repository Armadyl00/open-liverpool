/* Every figure the site can show: how to read it, write it and colour it. */
const $ = (selector, el = document) => el.querySelector(selector);
const main = $("#main");
const BLUE = "#2b7393";
const ORANGE = "#b5531f";
const GREY = "#a9b2b5";

// The boroughs on the site. path starts a borough's addresses and names its folder in data/.
// lacking: what its sources leave out, as said on the sources page. tests/test_places.py counts them again.
const PLACES = {
  liverpool: {
    name: "Liverpool",
    path: "",
    region: "the city",
    council: "Liverpool City Council",
    bills: "https://liverpool.gov.uk/council-tax/how-much",
    profiles: "https://liverpool.gov.uk/council/key-statistics-and-data/ward-information/ward-profiles/",
    flood: [0.5, 1.5], // the flood maps differ between the boroughs, so the colours do too
    sewage: "Sewage spills into the Mersey",
    lacking: {
      flood: "379 of the 10,618",
    },
    profilesNote:
      "have their own ward figures for council tax bands (September 2024) and fuel poverty (2022 data). Ours are newer, so the two won’t match.",
    busy: "the city centre",
    tries: ["Aigburth Road", "Penny Lane", "Smithdown Road"],
  },
  sefton: {
    name: "Sefton",
    path: "sefton/",
    region: "the borough",
    council: "Sefton Council",
    bills: "https://www.sefton.gov.uk/council-tax/council-tax/my-bill/bands-and-charges",
    parishes: "Some places, such as Formby and Maghull, also pay a parish or town council charge, which isn’t included.",
    flood: [5, 7],
    sewage: "Sewage spills",
    lacking: { flood: "200 of the 6,713" },
    profiles:
      "https://www.sefton.gov.uk/your-council/plans-policies/business-intelligence-insight-performance/sefton-ward-profiles-local-insight/",
    profilesNote: "add up the small areas that fit each ward best. We don’t, so the two won’t always match.",
    busy: "the middle of Southport",
    tries: ["Lord Street", "South Road", "Chapel Lane"],
  },
};
const EVERYWHERE = Object.values(PLACES);

// The borough the page is about, and its main data files. use() in app.js changes them all together.
let borough = PLACES.liverpool;
let core;
let facts;
let about;

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const number = (v) => v.toLocaleString("en-GB");
const money = (v) => `£${number(v)}`;
const pounds = (v) => money(Math.round(v / 1000) * 1000);
const whole = (v) => `${v}%`;
const tenth = (v) => `${v.toFixed(1)}%`;
const claimantPercent = (v) => (Number.isFinite(v) ? (v > 0 && v < 0.1 ? "Under 0.1%" : tenth(v)) : "Not available");
const share = (v) => (v < 10 ? tenth(v) : `${Math.round(v)}%`);
const millions = (v) => `${(v / 1e6).toFixed(1)}m`;
const kwh = (v) => `${number(v)} kWh`;
const signed = (v) => `${v < 0 ? "−" : "+"}${Math.abs(v)}%`;
// Rounded to 50 metres, as a postcode covers several homes.
function displayedDistance(metres) {
  const near = Math.round(metres / 50) * 50;
  return near < 1000 ? near : Math.round(Number((metres / 1000).toFixed(1)) * 1000);
}
function distance(metres) {
  const near = displayedDistance(metres);
  return near < 50 ? "Under 50 m" : near < 1000 ? `${near} m` : `${(near / 1000).toFixed(1)} km`;
}
// The same homes sold in two periods. Each comparison has its own years, inflation and map colours.
const RESALES = WHEN.resales;
let resaleSpan = "decade";
const resold = (x) => x.twice[resaleSpan].all || [null, 0, 0]; // typical change, homes, homes sold for less
const RESALE_SPLITS = {
  decade: [
    [50, 70],
    ["Up less than 50%", "Up 50% to 70%", "Up more than 70%"],
  ],
  before: [
    [-10, 0],
    ["Down more than 10%", "Down 10% to no change", "Up"],
  ],
  whole: [
    [40, 55],
    ["Up less than 40%", "Up 40% to 55%", "Up more than 55%"],
  ],
};
const homesResold = (n) => (n === 1 ? "The 1 home" : `The ${number(n)} homes`);
// What is left of a change in price once prices in general have risen.
const afterInflation = (change, inflation) => Math.round(100 * ((100 + change) / (100 + inflation) - 1));
const riseWords = (v) => (v ? `${Math.abs(v)}% ${v > 0 ? "more" : "less"}` : "the same price");
const DEPRIVATION_SCALE =
  "England’s neighbourhoods are ranked and split into five equal levels, from very high to very low deprivation.";
const DEPRIVATION_LEVELS = ["Very high", "High", "Average", "Low", "Very low"];
// The published figure is a tenth of England, where 1 is the most deprived. Each level covers two.
const levelOf = (decile) => Math.ceil(decile / 2) - 1;
const deprivationLevel = (decile) => DEPRIVATION_LEVELS[levelOf(decile)];
const deprivationDescription = (decile) =>
  `Among the ${decile <= 5 ? `${decile * 10}% most` : `${(11 - decile) * 10}% least`} deprived neighbourhoods in England`;
const inHundred = (v, start) => (v > 0 && v < 1 ? `${start ? "Fewer" : "fewer"} than 1 in 100` : `${Math.round(v)} in 100`);
const day = (d) =>
  d
    ? new Date(`${d}T12:00`).toLocaleDateString("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "";

const FLOOD_DATE = "30 December 2026"; // the file has no date of its own
const CENSUS_SOURCE = "Census 2021";
// A share of homes, stored at a position in each place's list of figures.
const ofHomes = (at, more) => ({
  value: (x) => x.v[at],
  city: () => core.city[at],
  write: share,
  homes: true,
  ...more,
});

// A share of people or homes from the lists in facts.js, already rounded to whole numbers.
const outOf = (list, at, more) => ({
  value: (x) => x.x[list][at],
  city: () => facts.city[list][at],
  write: whole,
  year: 2021,
  ...more,
});

// split: where the three map colours change. house: finishes "12% of homes ...". ward: only counted by ward.
// How far away the nearest one is, for an area, a ward or the borough.
const nearestOf = (key, more) =>
  Object.defineProperties(
    { value: (x) => x.x[key], city: () => facts.city[key], write: distance },
    Object.getOwnPropertyDescriptors(more),
  );
const schoolDistance = (key) =>
  nearestOf(key, {
    name: `Nearest state ${key} school`,
    unit: `Straight-line distance to the nearest state ${key} school`,
    explain:
      "Includes all-through schools and nearby schools outside the borough. Distance doesn’t tell you the catchment, admission chances or available places.",
    source: "Department for Education, Get Information about Schools, and Ordnance Survey postcode locations",
    split: [500, 1000],
    legend: ["Under 500 m", "500 m to 1 km", "Over 1 km"],
  });
const LIFE = ["lifeMale", "lifeFemale"];
const lifeMeasure = (sex) => ({
  name: `${sex === "male" ? "Male" : "Female"} life expectancy`,
  unit: `${sex === "male" ? "Male" : "Female"} life expectancy at birth, wider neighbourhood · 2019 to 2023`,
  source: "Office for National Statistics, 2019 to 2023",
  value: (x) => x.x.life?.[sex]?.[0] ?? null,
  city: () => facts.city.life[sex][0],
  write: (v) => `${v.toFixed(1)} years`,
  none: "No reliable figure",
  noMap: true,
});
// Recorded events per 1,000 usually resident people (not a victim's probability).
const validCrimePopulation = (residents) => Number.isFinite(residents) && residents > 0;
const crimePopulation = ({ residents }) => (validCrimePopulation(residents) ? number(residents) : "Unavailable");
const exactCrimeRate = ({ crimes, residents }) =>
  Number.isFinite(crimes) && crimes >= 0 && validCrimePopulation(residents) ? (1000 * crimes) / residents : null;
const residentCrimeRate = (x) => {
  const rate = exactCrimeRate(x);
  return rate === null ? null : Math.round(rate);
};
const CRIME_MEASURES = ["crimes", "crimeRate"];
const MEASURES = {
  tax: {
    name: "Estimated average council tax bill",
    unit: "Estimated average council tax bill before discounts, 2026/27",
    source: "Full 2026/27 bills without discounts, and Council Tax records",
    value: (x) => x.x.bill ?? null,
    city: () => facts.city.bill,
    none: "No published weights",
    write: (v) => money(Math.round(v)),
    split: [1850, 2150],
    legend: ["Under £1,850", "£1,850 to £2,150", "Over £2,150"],
  },
  price: {
    name: "Typical home price",
    unit: `Typical sold price, ${WHEN.salesYears}`,
    explain: "“Typical” is the middle price: half sold for more and half for less.",
    source: `HM Land Registry, to ${WHEN.salesTo}, not adjusted for inflation. Standard sales only`,
    value: (x) => x.sold[0],
    city: () => core.citySold[0],
    write: pounds,
    split: [140000, 200000],
    legend: ["Under £140,000", "£140,000 to £200,000", "Over £200,000"],
  },
  resale: {
    name: "Price change when resold",
    get unit() {
      return `Typical price change, same homes sold in ${RESALES[resaleSpan].from} and ${RESALES[resaleSpan].to}`;
    },
    source:
      "HM Land Registry, matched by address. Typical change is before inflation, which is from the Office for National Statistics",
    value: (x) => resold(x.x)[0],
    city: () => resold(facts.city)[0],
    write: signed,
    get split() {
      return RESALE_SPLITS[resaleSpan][0];
    },
    get legend() {
      return RESALE_SPLITS[resaleSpan][1];
    },
    ward: true,
  },
  btl: {
    name: "Buy-to-let, company sales and repossessions",
    unit: "Share of sales recorded as buy-to-let, company purchases or repossessions",
    explain: "These sales share one Land Registry category. It misses cash purchases by individual landlords.",
    source: `HM Land Registry, ${WHEN.sales}. Category B sales of houses and flats`,
    value: (x) => x.x.btl,
    city: () => facts.city.btl,
    write: whole,
    split: [15, 30],
  },
  old: {
    name: "Homes built before 1900",
    unit: "Built before 1900, among homes of known age",
    house: "were built before 1900",
    source: "Council Tax records, 2026",
    value: (x) => (x.age ? x.age.shares[0] : (x.x.old ?? null)),
    city: () => core.cityAge.shares[0],
    none: "Suppressed",
    write: (v) => (v > 0 && v < 0.1 ? "Under 0.1%" : tenth(v)),
    split: [10, 50],
  },
  giga: {
    name: "Gigabit broadband",
    unit: "Homes that could get gigabit broadband",
    explain: "This is the fastest broadband most homes can buy. It shows what is available, not what people have or pay for.",
    house: "could get gigabit broadband",
    source: "Ofcom, July 2026",
    value: (x) => x.x.giga,
    city: () => facts.city.giga,
    write: (v) => (v > 99 && v < 100 ? "Over 99%" : share(v)),
    split: [90, 99],
  },
  flood: {
    name: "Addresses at risk of flooding",
    unit: "Addresses at medium or high risk of flooding per postcode with data",
    explain: "The risk is to the land around an address, not the building itself.",
    get source() {
      return `Environment Agency, risk from rivers, the sea and heavy rain, downloaded ${FLOOD_DATE}`;
    },
    value: (x) => x.x.floodEach,
    city: () => facts.city.floodEach,
    write: (v) => (v > 0 && v < 0.1 ? "Under 0.1" : v.toFixed(1)),
    get split() {
      return borough.flood;
    },
    get legend() {
      const [low, high] = borough.flood;
      return [`Under ${low}`, `${low} to ${high}`, `Over ${high}`];
    },
  },
  electricity: {
    name: "Electricity use",
    unit: "Typical annual electricity use per consuming domestic meter",
    explain: "“Typical” is the middle consuming domestic meter: half used more and half used less.",
    none: "No published figure",
    get source() {
      return `Department for Energy Security and Net Zero, electricity reporting year ${WHEN.electricityYear}`;
    },
    value: (x) => x.x.electricity?.[0] ?? null,
    city: () => facts.city.electricity,
    write: kwh,
    split: [2100, 2500],
    legend: ["Under 2,100 kWh", "2,100 to 2,500 kWh", "Over 2,500 kWh"],
  },
  gas: {
    name: "Gas use",
    unit: "Typical annual gas use per consuming domestic meter",
    explain:
      "“Typical” is the middle of the consuming domestic gas meters. Meters with zero or missing consumption are excluded.",
    none: "No published figure",
    get source() {
      return `Department for Energy Security and Net Zero, domestic gas meters from ${WHEN.gasPeriod}, adjusted for the weather`;
    },
    value: (x) => x.x.gas?.[0] ?? null,
    city: () => facts.city.gas,
    write: kwh,
    split: [8500, 11000],
    legend: ["Under 8,500 kWh", "8,500 to 11,000 kWh", "Over 11,000 kWh"],
  },
  lifeMale: lifeMeasure("male"),
  lifeFemale: lifeMeasure("female"),
  claims: {
    name: "Benefit claimants",
    unit: "Benefit claimants (%)",
    none: "Not available",
    explain:
      "This includes Universal Credit claimants required to look for work and Jobseeker’s Allowance claimants, including some in low-paid jobs. The count covers all claimant ages; it is not the unemployment rate.",
    source: `Claimant Count, Office for National Statistics, ${WHEN.claims}`,
    value: (x) => x.x.claims,
    city: () => facts.city.claims,
    write: claimantPercent,
    split: [3, 6],
    ward: true,
  },
  crimes: {
    name: "Crimes recorded",
    unit: "Crimes recorded in a year",
    explain: "Busy places such as city and town centres have more crime partly because so many people pass through.",
    source: `Merseyside Police, ${WHEN.crimes}, without anti-social behaviour`,
    value: (x) => x.x.crimes,
    city: () => facts.city.crimes,
    write: number,
    split: [90, 200],
    legend: ["Under 90", "90 to 200", "Over 200"],
  },
  crimeRate: {
    name: "Crimes per 1,000 residents",
    unit: "Crimes per 1,000 residents",
    source: `Merseyside Police, ${WHEN.crimes}, and ONS mid-year population estimates`,
    value: (x) => exactCrimeRate(x.x),
    city: () => exactCrimeRate(facts.city),
    write: (v) => number(Math.round(v)),
    none: "Unavailable",
    split: [50, 150],
    legend: ["Under 50", "50 to 150", "Over 150"],
    keyNote: "Recorded crimes excluding anti-social behaviour",
  },
  crime: {
    name: "Crimes closed with no suspect",
    unit: "Crimes closed with no suspect",
    source: `Merseyside Police, ${WHEN.outcomes}. Six months allowed for outcomes`,
    value: (x) => x.x.crime,
    city: () => facts.city.crime,
    write: whole,
    none: "No crimes",
    split: [26, 34],
  },
  stops: {
    name: "Stop and searches",
    unit: "Stop and searches in a year",
    source: `Merseyside Police, ${WHEN.stops}. One person can be searched more than once`,
    value: (x) => x.x.stopCount,
    city: () => facts.city.stopCount,
    write: number,
    split: [100, 400],
    legend: ["Under 100", "100 to 400", "Over 400"],
    ward: true,
  },
  fires: {
    name: "Outdoor fires started on purpose",
    unit: "Fires started on purpose, April 2023 to March 2026",
    source: "MHCLG fire statistics, April 2023 to March 2026. “Deliberate” is the lead fire officer’s judgement",
    value: (x) => x.x.fires ?? null,
    city: () => facts.city.fires,
    write: number,
    split: [4, 12],
    legend: ["Under 4", "4 to 12", "Over 12"],
  },
  take: {
    name: "Takeaways",
    unit: "Takeaways in each area",
    get source() {
      return `Food Standards Agency, ${day(facts.city.foodDate)}`;
    },
    value: (x) => x.x.take,
    city: () => facts.city.take,
    write: String,
    split: [1, 4],
    legend: ["None", "1 to 4", "5 or more"],
  },
  market: {
    name: "Nearest supermarket",
    unit: "Distance to the nearest supermarket",
    explain:
      "This counts the bigger shops run by chains, in a straight line from the middle of each postcode. The walk will be longer.",
    get source() {
      return `Geolytix, ${facts.city.marketDate}, and postcode locations from Ordnance Survey. Straight-line distances`;
    },
    value: (x) => x.x.market,
    city: () => facts.city.market,
    write: distance,
    split: [500, 1000],
    legend: ["Under 500 m", "500 m to 1 km", "Over 1 km"],
  },
  bank: nearestOf("bank", {
    name: "Nearest bank",
    unit: "Distance to the nearest bank or building society",
    explain: "This includes building societies and banking hubs. Volunteers keep the map up to date, so check before you go.",
    source: "© OpenStreetMap contributors, December 2026, and postcode locations from Ordnance Survey. Straight-line distances",
    split: [1000, 2000],
    legend: ["Under 1 km", "1 to 2 km", "Over 2 km"],
  }),
  post: nearestOf("post", {
    name: "Nearest Post Office",
    unit: "Distance to the nearest Post Office",
    explain: "This leaves out Drop + Collect counters, which handle parcels but not first or second class post.",
    get source() {
      return `Post Office branch list, ${facts.city.postDate}, and postcode locations from Ordnance Survey. Straight-line distances`;
    },
    split: [500, 1000],
    legend: ["Under 500 m", "500 m to 1 km", "Over 1 km"],
  }),
  pharmacy: nearestOf("pharmacy", {
    name: "Nearest pharmacy",
    unit: "Distance to the nearest pharmacy",
    explain: "This leaves out pharmacies that sell online only.",
    get source() {
      return `NHS Business Services Authority, ${facts.city.pharmacyDate}, and postcode locations from Ordnance Survey. Straight-line distances`;
    },
    split: [500, 1000],
    legend: ["Under 500 m", "500 m to 1 km", "Over 1 km"],
  }),
  primary: schoolDistance("primary"),
  secondary: schoolDistance("secondary"),
  rail: nearestOf("rail", {
    name: "Nearest train station",
    unit: "Straight-line distance to the nearest train station",
    explain: "Includes nearby stations outside the borough. Routes and step-free access vary.",
    source: "Office of Rail and Road, station locations and usage in 2025/26, and Ordnance Survey postcode locations",
    split: [1000, 2000],
    legend: ["Under 1 km", "1 to 2 km", "Over 2 km"],
  }),
  library: nearestOf("library", {
    name: "Nearest council library",
    unit: "Distance to the nearest library run by Liverpool or Sefton council",
    explain:
      "This covers libraries run by Liverpool and Sefton councils. Community-run libraries and those in other boroughs aren’t included.",
    source:
      "Library lists from Liverpool and Sefton councils, December 2026, and postcode locations from Ordnance Survey. Straight-line distances",
    split: [1000, 2000],
    legend: ["Under 1 km", "1 to 2 km", "Over 2 km"],
  }),
  hurt: {
    name: "Road injuries",
    get unit() {
      return `People hurt on the roads, ${roadYears()}`;
    },
    explain: "This counts people hurt in each area or on the roads around its edge, if police recorded it.",
    get source() {
      return `Department for Transport, from police records, ${roadYears()}`;
    },
    value: (x) => x.x.hurt,
    city: () => facts.city.hurt,
    write: number,
    split: [10, 20],
    legend: ["Under 10", "10 to 20", "Over 20"],
  },
  banks: {
    name: "Bank branches",
    unit: "Banks and building societies",
    get source() {
      return `Count from the Office for National Statistics, March ${bankYear()[0]}. Map and list © OpenStreetMap contributors, December 2026`;
    },
    city: () => bankYear()[1],
    write: (v) => `About ${number(v)}`,
    legend: ["One dot for each branch on OpenStreetMap"],
  },
  bets: {
    name: "Betting shop addresses",
    unit: "Betting shop addresses on the register in each ward",
    source: `Gambling Commission premises register, ${WHEN.betting}. It can include shops that have closed or never opened`,
    value: (x) => x.x.bets,
    city: () => facts.city.bets,
    write: String,
    split: [1, 3],
    legend: ["None", "1 to 3", "4 or more"],
    ward: true,
  },
  schools: {
    name: "Free school meals",
    unit: "Pupils eligible for free school meals in January 2026",
    explain:
      "All ages at state primary, secondary and all-through schools with a matching January 2026 census record. Excludes universal infant lunches. Eligibility widened from the start of the 2026/27 school year.",
    source: "Department for Education, January 2026",
    city: () => facts.city.fsm,
    write: tenth,
    split: [25, 45],
    keyNote: "Bigger dots are secondary schools",
  },
  ofsted: {
    name: "Ofsted results",
    unit: "State schools",
    explain: "We don’t rank schools or give them a score, as the kinds of result can’t be compared.",
    get source() {
      return `Ofsted, ${day(facts.city.ofstedDate)}`;
    },
    city: () => inspectedSchools().filter((s) => s.ofsted).length,
    write: number,
    legend: ["One dot for each school"],
    keyNote: "Bigger dots are secondary schools",
  },
  gps: {
    name: "Patients per GP",
    unit: "Patients for each full-time GP",
    explain: "A lower number means more GPs to go round.",
    source: "NHS England, patients on 1 December 2026 and GPs on 30 November 2026. Full-time posts, without trainees",
    city: () => facts.city.gps,
    write: number,
    none: "No reliable figure",
    split: [1500, 2500],
    legend: ["Under 1,500", "1,500 to 2,500", "Over 2,500"],
  },
  sewage: {
    get name() {
      return borough.sewage;
    },
    unit: "Hours spilling in 2025",
    explain: "Storm overflows are pipes that let out rainwater mixed with sewage when the sewers are full.",
    source: "Environment Agency, 2025. Spills are the Agency’s counted spills. Hours are for each overflow and can overlap",
    split: [10, 100],
    legend: ["Under 10 hours", "10 to 100 hours", "Over 100 hours"],
  },
  stations: {
    name: "Train stations",
    unit: "Times people went in or out in a year",
    source:
      "Office of Rail and Road, estimated mostly from ticket sales, April 2025 to March 2026. Changes to the counting affect some years, including 2019/20",
    city: () => facts.city.stations,
    write: millions,
    split: [500000, 1000000],
    legend: ["Under 500,000", "500,000 to 1 million", "Over 1 million"],
  },
  fuel: ofHomes(6, {
    name: "Homes in fuel poverty",
    unit: "Homes in fuel poverty",
    explain: "That means a hard-to-heat home where energy bills leave the household below the poverty line.",
    house: "were in fuel poverty",
    year: 2024,
    source: "DESNZ, 2024",
    split: [9, 14],
  }),
  decile: {
    name: "Deprivation",
    unit: "Deprivation compared with the rest of England · 2025",
    explain: "The ranking combines income, jobs, health, education, crime, housing and living conditions.",
    source: "Indices of Deprivation, 2025",
    value: (x) => x.v[1],
    write: deprivationLevel,
    legend: ["Average or lower", "High", "Very high"],
  },
  alone: outOf("living", 0, {
    name: "People living alone",
    unit: "Homes with one person",
    house: "had one person living alone",
    split: [30, 40],
  }),
  shared: outOf("living", 2, {
    name: "Other households without dependent children",
    unit: "Other households without dependent children",
    explain: "Includes groups of adults who live together, such as housemates or all-student households.",
    house: "were in the Census’s other households group and had no dependent children",
    split: [4, 10],
  }),
  young: outOf("aged", 1, {
    name: "Aged 15 to 24",
    unit: "People aged 15 to 24",
    split: [11, 20],
  }),
  older: outOf("aged", 4, {
    name: "Aged 65 and over",
    unit: "People aged 65 and over",
    split: [12, 20],
  }),
  owned: ofHomes(5, {
    name: "Owned by the people living there",
    unit: "Homes owned by the people living there",
    house: "were owned by the people living there",
    year: 2021,
    split: [35, 60],
  }),
  private: ofHomes(3, {
    name: "Rented privately",
    unit: "Homes rented privately",
    house: "were rented privately",
    year: 2021,
    split: [15, 30],
  }),
  social: ofHomes(4, {
    name: "Rented from the council or a housing association",
    unit: "Homes rented from the council or a housing association",
    house: "were rented from the council or a housing association",
    year: 2021,
    split: [15, 35],
  }),
  nocar: ofHomes(2, {
    name: "Homes without a car",
    unit: "Homes without a car",
    house: "had no car or van",
    year: 2021,
    split: [30, 50],
  }),
  crowded: ofHomes(7, {
    name: "Overcrowded homes",
    unit: "Homes short of a bedroom",
    house: "were short of a bedroom",
    year: 2021,
    split: [2, 5],
  }),
};
const GROUPS = [
  ["Homes", ["price", "resale", "btl", "old", "electricity", "gas", "giga", "flood"]],
  [
    "Local",
    [
      "ofsted",
      "schools",
      "market",
      "banks",
      "post",
      "pharmacy",
      "library",
      "rail",
      "hurt",
      "take",
      "bets",
      "gps",
      "stations",
      "sewage",
    ],
  ],
  ["Crime", ["crimes", "crimeRate", "crime", "stops", "fires"]],
  ["People", ["decile", "older", "young", "alone", "shared", "claims", "fuel"]],
];
const CITY_TOPICS = GROUPS.flatMap(([, keys]) => keys);
const TOPICS = [...CITY_TOPICS, "tax", "bank", "primary", "secondary"]; // these are only on the street and ward pages
const SERVICES = ["bank", "post", "pharmacy", "library", "rail", "primary", "secondary"];
const DISTANCES = ["market", ...SERVICES]; // a postcode has its own
const CENSUS = ["owned", "private", "social", "nocar", "crowded"];
const HOMES = ["nocar", "owned", "private", "social", "fuel", "crowded"];
const PICTURED = ["nocar", "owned", "private", "decile", "social", "fuel", "crowded"]; // can be compared and shared
const OUT_OF_100 = ["older", "young", "alone", "shared"];
const COMPARED = [
  "price",
  "tax",
  "btl",
  "old",
  "electricity",
  "gas",
  "giga",
  "flood",
  "crimes",
  "crimeRate",
  "crime",
  "hurt",
  "market",
  "bank",
  "post",
  "pharmacy",
  "library",
  "rail",
  "primary",
  "secondary",
  "take",
  "fires",
  ...LIFE,
  ...OUT_OF_100,
  ...PICTURED,
]; // known for areas as well as wards
const AREA_ONLY = ["fuel", "decile", "tax", "electricity", "gas", "fires"]; // published for small areas and not for wards, so a ward shows its range
const COUNTED = [
  "price",
  "tax",
  "electricity",
  "gas",
  "flood",
  "crimes",
  "crimeRate",
  "hurt",
  "market",
  ...SERVICES,
  "take",
  "fires",
]; // drawn against the biggest nearby, as they have no natural top
const HISTORY_BASE = { nocar: "carsBase", private: "tenureBase", social: "tenureBase", owned: "tenureBase" };
const ERAS = ["Before 1900", "1900 to 1929", "1930 to 1964", "1965 to 1999", "2000 onwards"];

const get = (place, key) => MEASURES[key].value(place);
const cityGet = (key) => MEASURES[key].city();
const show = (key, v) => (v === null ? MEASURES[key].none || "No sales" : MEASURES[key].write(v));
const source = (key) => MEASURES[key].source || CENSUS_SOURCE;
// Descriptive local names for the 2021 ONS MSOAs, House of Commons Library v2.3 (13 February 2026).
// The source and licence are linked in Sources; retain the ONS identity to guard against a different vintage.
const MSOA_NAMES = {
  E02001347: ["Liverpool 001", "Fazakerley North"],
  E02001348: ["Liverpool 002", "Walton Vale"],
  E02001349: ["Liverpool 003", "Orrell Park"],
  E02001350: ["Liverpool 004", "Croxteth West & Gillmoss"],
  E02001351: ["Liverpool 005", "Fazakerley South"],
  E02001352: ["Liverpool 006", "Walton North"],
  E02001353: ["Liverpool 007", "Croxteth East"],
  E02001354: ["Liverpool 008", "Walton East"],
  E02001355: ["Liverpool 009", "Walton Hall"],
  E02001356: ["Liverpool 010", "Norris Green East"],
  E02001357: ["Liverpool 011", "Norris Green West"],
  E02001358: ["Liverpool 012", "Walton South"],
  E02001359: ["Liverpool 013", "Croxteth Park"],
  E02001360: ["Liverpool 014", "Kirkdale North"],
  E02001361: ["Liverpool 015", "Anfield North"],
  E02001362: ["Liverpool 016", "Muirhead Avenue"],
  E02001363: ["Liverpool 017", "Yewtree"],
  E02001364: ["Liverpool 018", "Anfield West"],
  E02001365: ["Liverpool 019", "Anfield East"],
  E02001366: ["Liverpool 020", "Tuebrook"],
  E02001367: ["Liverpool 021", "Sandfield Park & Holly Lodge"],
  E02001368: ["Liverpool 022", "Kirkdale South & Vauxhall"],
  E02001369: ["Liverpool 023", "Everton West"],
  E02001370: ["Liverpool 024", "Everton East"],
  E02001371: ["Liverpool 025", "Knotty Ash"],
  E02001372: ["Liverpool 026", "Dovecot"],
  E02001373: ["Liverpool 027", "Fairfield East"],
  E02001374: ["Liverpool 028", "Fairfield West & Newsham Park"],
  E02001375: ["Liverpool 029", "Stoneycroft"],
  E02001376: ["Liverpool 030", "Kensington"],
  E02001377: ["Liverpool 031", "Edge Hill"],
  E02001378: ["Liverpool 032", "Wavertree East"],
  E02001380: ["Liverpool 034", "Broad Green"],
  E02001381: ["Liverpool 035", "Wavertree West"],
  E02001382: ["Liverpool 036", "Childwall East"],
  E02001383: ["Liverpool 037", "Chinatown, St James & Georgian Quarter"],
  E02001384: ["Liverpool 038", "Wavertree South"],
  E02001385: ["Liverpool 039", "Toxteth Park"],
  E02001386: ["Liverpool 040", "Belle Vale"],
  E02001387: ["Liverpool 041", "Childwall West & Wavertree Green"],
  E02001388: ["Liverpool 042", "Wavertree Penny Lane"],
  E02001389: ["Liverpool 043", "Princes Park"],
  E02001390: ["Liverpool 044", "Toxteth"],
  E02001391: ["Liverpool 045", "Netherley"],
  E02001392: ["Liverpool 046", "Gateacre"],
  E02001393: ["Liverpool 047", "Calderstones"],
  E02001394: ["Liverpool 048", "Mossley Hill West & Sefton Park"],
  E02001395: ["Liverpool 049", "Mossley Hill East"],
  E02001396: ["Liverpool 050", "Dingle"],
  E02001397: ["Liverpool 051", "Woolton"],
  E02001398: ["Liverpool 052", "St Michael's & Otterspool"],
  E02001399: ["Liverpool 053", "West Allerton"],
  E02001400: ["Liverpool 054", "Allerton"],
  E02001401: ["Liverpool 055", "Hunts Cross"],
  E02001402: ["Liverpool 056", "Aigburth & Grassendale"],
  E02001403: ["Liverpool 057", "Garston"],
  E02001404: ["Liverpool 058", "Speke West & Airport"],
  E02001405: ["Liverpool 059", "Speke East"],
  E02001429: ["Sefton 001", "Crossens"],
  E02001430: ["Sefton 002", "Marshside"],
  E02001431: ["Sefton 003", "Hesketh Park"],
  E02001432: ["Sefton 004", "Southport Waterfront"],
  E02001433: ["Sefton 005", "Southport High Park"],
  E02001434: ["Sefton 006", "Meols Cop"],
  E02001435: ["Sefton 007", "Southport South"],
  E02001436: ["Sefton 008", "Southport Kew"],
  E02001437: ["Sefton 009", "Birkdale"],
  E02001438: ["Sefton 010", "Hillside"],
  E02001439: ["Sefton 011", "Ainsdale East"],
  E02001440: ["Sefton 012", "Ainsdale West"],
  E02001441: ["Sefton 013", "Formby West & Freshfield North"],
  E02001442: ["Sefton 014", "Formby Central & Freshfield South"],
  E02001443: ["Sefton 015", "Formby South West"],
  E02001444: ["Sefton 016", "Formby South East & Ince Blundell"],
  E02001445: ["Sefton 017", "Maghull North West & Lydiate"],
  E02001446: ["Sefton 018", "Maghull North East"],
  E02001447: ["Sefton 019", "Maghull South East"],
  E02001448: ["Sefton 020", "Maghull South West"],
  E02001449: ["Sefton 021", "Hightown & Thornton"],
  E02001450: ["Sefton 022", "Blundellsands"],
  E02001451: ["Sefton 023", "Netherton North"],
  E02001452: ["Sefton 024", "Ford"],
  E02001453: ["Sefton 025", "Crosby East"],
  E02001454: ["Sefton 026", "Aintree East & Waddicar"],
  E02001455: ["Sefton 027", "Aintree West & Old Roan"],
  E02001456: ["Sefton 028", "Brighton le Sands & Crosby West"],
  E02001457: ["Sefton 029", "Netherton South"],
  E02001458: ["Sefton 030", "Waterloo"],
  E02001459: ["Sefton 031", "Litherland North"],
  E02001460: ["Sefton 032", "Seaforth North"],
  E02001461: ["Sefton 033", "Litherland South"],
  E02001462: ["Sefton 034", "Seaforth South"],
  E02001463: ["Sefton 035", "Orrell"],
  E02001464: ["Sefton 036", "Bootle North"],
  E02001465: ["Sefton 037", "Bootle South"],
  E02001466: ["Sefton 038", "Bootle East"],
  E02006932: ["Liverpool 060", "Central & Islington"],
  E02006933: ["Liverpool 061", "Albert Dock & Queen's Dock"],
  E02006934: ["Liverpool 062", "Pier Head"],
};
function msoaDisplayName(msoa) {
  const match = msoa && Object.hasOwn(MSOA_NAMES, msoa[0]) ? MSOA_NAMES[msoa[0]] : null;
  return match && match[0] === msoa[1] ? match[1] : msoa?.[1];
}
const lifeInterval = (f) => `${f[1].toFixed(1)} to ${f[2].toFixed(1)} years`;
function lifePanel(a, key) {
  const sex = key === "lifeMale" ? "male" : "female";
  const name = msoaDisplayName(a.x.life?.m) || "unknown neighbourhood";
  const own = a.x.life?.[sex];
  const city = a.at.facts.city.life[sex];
  const england = a.at.facts.city.lifeEngland[sex];
  const line = (label, f, fill) =>
    f
      ? `<div class="pricebar lifebar"><span>${esc(label)}</span>${bar((f[0] / 100) * 70, fill, show(key, f[0]))}<small>95% confidence interval: ${lifeInterval(f)}</small></div>`
      : `<p>${esc(label)}: No reliable figure</p>`;
  const imputed = own?.[3]
    ? `<p class="cap">ONS imputed underlying population or deaths data for ${own[3]} age ${own[3] === 1 ? "group" : "groups"} in this ${sex} estimate.</p>`
    : "";
  return `<p class="value"><b>${show(key, own?.[0] ?? null)}</b></p>
    <p>For the wider neighbourhood of ${esc(name)}, not the small area on the map.</p>
    ${line(name, own, BLUE)}${line(a.at.name, city, GREY)}${line("England", england, GREY)}
    <p class="cap">At birth, 2019 to 2023. These are period estimates, not a prediction for a baby born there.</p>${imputed}`;
}
const roadYears = () => `${facts.city.hurtYears[0][0]} to ${facts.city.hurtYears.at(-1)[0]}`;
const ROAD_USERS = [
  "In a car or taxi",
  "Walking",
  "Cycling",
  "On a motorbike or moped",
  "On an e-scooter",
  "On a bus or minibus",
  "In a van or lorry",
  "Other or not known",
];
const bankYear = () => facts.city.banks.at(-1); // [year, banks, building societies]
const overflows = () => facts.overflows.flatMap((place) => place.pipes);
const mostDeprived = () => core.areas.filter((a) => levelOf(get(a, "decile")) === 0).length;
// Every figure is shown, however few cases are behind it. The lists of highest and lowest need this many.
const RANKED_FROM = {
  price: [30, (place) => place.sold[1]],
  btl: [30, (place) => place.x.sales],
  resale: [10, (place) => resold(place.x)[1]],
  crime: [50, (place) => place.x.outcomeCrimes],
};
const steady = (place, key) => {
  if (get(place, key) === null) return false;
  const [enough, cases] = RANKED_FROM[key] || [];
  return !cases || cases(place) >= enough;
};

const NO_FIGURE = "#d3d7d6";
// Which of the three map colours a figure gets.
const bandOf = (key, v, split = MEASURES[key].split) => {
  // The crime-rate legend uses the same whole-number rates as the labels.
  if (key === "crimeRate") v = Math.round(v);
  return key === "decile" ? Math.max(0, 2 - levelOf(v)) : v < split[0] ? 0 : v <= split[1] ? 1 : 2;
};
function colour(key, split) {
  return (place) => {
    const v = get(place, key);
    return v === null ? NO_FIGURE : OL.COLOURS.bands[bandOf(key, v, split)];
  };
}
function bandWords(key, split) {
  const [low, high] = split || MEASURES[key].split || [];
  return (!split && MEASURES[key].legend) || [`Under ${low}%`, `${low}% to ${high}%`, `Over ${high}%`];
}
const TOTALS = ["flood", "crimes", "stops", "fires", "take", "bets"]; // the borough's figure adds up its areas
// What the two ends of the key mean, so the colours make sense before the numbers do.
const ENDS = {
  price: ["Cheaper", "Dearer"],
  resale: ["Rose less", "Rose more"],
  market: ["Closer", "Further"],
  stations: ["Quieter", "Busier"],
  sewage: ["Shorter", "Longer"],
  decile: null, // its bands already say so
  ...Object.fromEntries([...TOTALS, "gps"].map((key) => [key, ["Fewer", "More"]])),
};
const hasGaps = (key) =>
  MEASURES[key].value ? (MEASURES[key].ward ? core.wards : core.areas).some((a) => get(a, key) === null) : MEASURES[key].none;
const swatch = (fill) => `<i style="background:${fill}"></i>`;
// The key above a borough's map: one bar of the three colours.
function scaleKey(key, note) {
  if (["ofsted", "banks"].includes(key)) return legend(key);
  const { unit, keyNote } = MEASURES[key];
  const { [key]: ends = ["Lower", "Higher"] } = ENDS;
  const bands = bandWords(key).map((text, i) => `<li>${swatch(OL.COLOURS.bands[i])}${text}</li>`);
  const notes = [note, keyNote, hasGaps(key) && swatch(NO_FIGURE) + show(key, null)].filter(Boolean);
  return `<p class="keytitle">${unit}</p>
    ${ends ? `<p class="ends-of"><span>${ends[0]}</span><span>${ends[1]}</span></p>` : ""}
    <ul class="scale">${bands.join("")}</ul>
    ${notes.map((text) => `<p class="keynote">${text}</p>`).join("")}`;
}
function legend(key, split) {
  const swatches = ["ofsted", "banks"].includes(key)
    ? [[BLUE, MEASURES[key].legend[0]]]
    : bandWords(key, split).map((text, i) => [OL.COLOURS.bands[i], text]);
  const { unit, keyNote } = MEASURES[key];
  if (hasGaps(key)) swatches.push([NO_FIGURE, show(key, null)]);
  return `<p class="keytitle">${unit}</p><ul class="key">${swatches.map(([fill, text]) => `<li>${swatch(fill)}${text}</li>`).join("")}</ul>${keyNote ? `<p class="keynote">${keyNote}</p>` : ""}`;
}

const wardOf = (area) => area.ward;
const areaName = (a) => `${a.n} area`; // named after one street, but covers several
// pipeline/pages.py gives every page its own address, and marks it with data-root, the way back to the front page.
// Without it, such as when opened from disk, everything lives after the # of one page.
const ROOT = document.documentElement.dataset.root && new URL(document.documentElement.dataset.root, location.href).pathname;
const homeOf = (place) => `${ROOT || "#/"}${place.path}`;
let HOME = homeOf(borough);
// The food, compare and sources pages.
const sectionUrl = (name, query, place = borough) => `${homeOf(place)}${name}${ROOT ? "/" : ""}${query ? `?${query}` : ""}`;
const topicQuery = (key) => `show=${key}` + (key === "resale" ? `&period=${resaleSpan}` : "");
const topicUrl = (key, place = borough) => `${homeOf(place)}?${topicQuery(key)}`;
const topicName = (key) =>
  ({
    decile: "Most deprived areas",
    stops: "Stop and search",
    flood: "Flood risk",
  })[key] || MEASURES[key].name;
const slug = (name) =>
  name
    .toLowerCase()
    .replace(/['’]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
const pageUrl = (kind, place) =>
  ROOT ? `${ROOT}${place.at.path}${kind}/${slug(place.n)}/` : `#/${place.at.path}${kind}/${place.c}`;
const areaUrl = (a, street) => pageUrl("area", a) + (street && street !== a.n ? `?street=${encodeURIComponent(street)}` : "");
const wardUrl = (w) => pageUrl("ward", w);
const nameUrl = (name) => pageUrl("place", name); // an everyday name made of several wards or small areas
const partsOf = ({ wards, areas = [] }) =>
  wards ? `${wards.length} wards` : `${areas.length} small area${areas.length === 1 ? "" : "s"}`;
const placeUrl = (place, key) => `${place.c.startsWith("E01") ? areaUrl(place) : wardUrl(place)}?${topicQuery(key)}`;
// An area lists the schools of its main ward, which isn’t always the ward the school is in.
const schoolUrl = (s) =>
  s.i === null || core.areas[s.i].w !== s.w ? placeUrl(core.wards[s.w], "schools") : placeUrl(core.areas[s.i], "schools");

// Those in the free school meals figures, and the special schools, nurseries and others that Ofsted also inspects.
const inspectedSchools = () => [...facts.schools, ...facts.otherSchools];

// Areas that share an edge, as pairs. A shared corner doesn't count.
function sharedBorders(areas) {
  const lines = new Map();
  const pairs = new Map();
  const gcd = (a, b) => (b ? gcd(b, a % b) : a);
  areas.forEach((area, i) => {
    for (const ring of area.rings) {
      for (let j = 0; j < ring.length; j++) {
        const [x, y] = ring[j];
        const [u, v] = ring[(j + 1) % ring.length];
        if (x === u && y === v) continue;
        // Map coordinates are integers. Reduce the direction to identify the same line
        // even when the other polygon splits its edge or walks it in reverse.
        const step = gcd(Math.abs(u - x), Math.abs(v - y)) * (u < x || (u === x && v < y) ? -1 : 1);
        const dx = (u - x) / step;
        const dy = (v - y) / step;
        const key = `${dx},${dy},${dx * y - dy * x}`;
        const start = dx ? Math.min(x, u) : Math.min(y, v);
        const end = dx ? Math.max(x, u) : Math.max(y, v);
        if (!lines.has(key)) lines.set(key, []);
        const segments = lines.get(key);
        for (const [other, low, high] of segments) {
          if (other !== i && low < end && start < high) pairs.set(`${other},${i}`, [areas[other], area]);
        }
        segments.push([i, start, end]);
      }
    }
  });
  return [...pairs.values()];
}
function borders() {
  return (borough.pairs ||= sharedBorders(core.areas));
}
function neighbours(area) {
  const corners = new Set(area.rings.flat().map(String));
  return core.areas.filter((a) => a !== area && a.rings.flat().some((p) => corners.has(String(p))));
}
// The five biggest differences between areas that share an edge, using each area once.
function divides(key, value = (a) => get(a, key)) {
  const gap = ([a, b]) => Math.abs(value(a) - value(b));
  const used = new Set();
  const found = [];
  for (const pair of borders()
    .filter((p) => p.every((a) => steady(a, key)))
    .sort((p, q) => gap(q) - gap(p))) {
    if (pair.some((a) => used.has(a))) continue;
    pair.forEach((a) => used.add(a));
    found.push([...pair].sort((a, b) => value(b) - value(a)));
    if (found.length === 5) break;
  }
  return found;
}
// Where to change colour so the differences between an area and the 14 nearest show up.
function nearbySplit(area, key) {
  const middle = ({ box }) => [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2];
  const [x, y] = middle(area);
  const values = core.areas
    .map((a) => [Math.hypot(middle(a)[0] - x, middle(a)[1] - y), get(a, key)])
    .filter(([, v]) => v !== null)
    .sort((a, b) => a[0] - b[0])
    .slice(0, 15)
    .map(([, v]) => v)
    .sort((a, b) => a - b);
  const split = [Math.round(values[5]), Math.round(values[10])];
  return split[0] > 0 && split[1] > split[0] ? split : undefined;
}
