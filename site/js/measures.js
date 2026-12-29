/* Every figure the site can show: how to read it, write it and colour it. */
const $ = (selector, el = document) => el.querySelector(selector);
const main = $("#main");
const BLUE = "#2b7393";
const ORANGE = "#b5531f";
const GREY = "#a9b2b5";

// The two data files, set in app.js once they load.
let core;
let facts;

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const number = (v) => v.toLocaleString("en-GB");
const money = (v) => `£${number(v)}`;
const pounds = (v) => money(Math.round(v / 1000) * 1000);
const whole = (v) => `${v}%`;
const tenth = (v) => `${v.toFixed(1)}%`;
const share = (v) => (v < 10 ? tenth(v) : `${Math.round(v)}%`);
const millions = (v) => `${(v / 1e6).toFixed(1)}m`;
const signed = (v) => `${v < 0 ? "−" : "+"}${Math.abs(v)}%`;
const riseWords = (v) => (v ? `${Math.abs(v)}% ${v > 0 ? "more" : "less"}` : "the same price");
const depth = (d) => (d <= 5 ? `Most deprived ${d * 10}%` : `Least deprived ${(11 - d) * 10}%`);
const inHundred = (v, start) => (v > 0 && v < 1 ? `${start ? "Fewer" : "fewer"} than 1 in 100` : `${Math.round(v)} in 100`);
const day = (d) =>
  d ? new Date(`${d}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";

const CENSUS_SOURCE = "Census 2021";
// A share of homes, stored at a position in each place's list of figures.
const ofHomes = (at, more) => ({ value: (x) => x.v[at], city: () => core.city[at], write: share, homes: true, ...more });

// split: where the three map colours change. house: finishes "12% of homes ...". ward: too few cases for small areas.
const MEASURES = {
  tax: {
    name: "Council tax as a share of price",
    unit: "A year’s council tax as a share of the typical price",
    source: "Full 2026/27 bills without discounts, Council Tax records and HM Land Registry",
    value: (x) => x.x.tax,
    city: () => facts.city.tax,
    write: tenth,
    split: [1, 1.3],
  },
  price: {
    name: "Typical home price",
    unit: "Typical sold price, 2023 to 2026",
    explain: "“Typical” is the middle price: half sold for more and half for less.",
    source: "HM Land Registry, to September 2026, not adjusted for inflation",
    value: (x) => x.sold[0],
    city: () => core.citySold[0],
    write: pounds,
    split: [140000, 200000],
    legend: ["Under £140,000", "£140,000 to £200,000", "Over £200,000"],
  },
  resale: {
    name: "Price change since 2005–07",
    unit: "Typical price change, same homes sold in 2005–07 and 2024–26",
    source: "HM Land Registry, matched by address, not adjusted for inflation",
    value: (x) => x.x.resale,
    city: () => facts.city.resale,
    write: signed,
    split: [40, 55],
    legend: ["Up less than 40%", "Up 40% to 55%", "Up more than 55%"],
    ward: true,
  },
  btl: {
    name: "Bought by landlords or companies",
    unit: "Homes bought by landlords or companies",
    explain: "Includes repossessions, which the records don’t separate. Landlords who bought without a mortgage aren’t counted.",
    source: "HM Land Registry",
    value: (x) => x.x.btl,
    city: () => facts.city.btl,
    write: whole,
    split: [15, 30],
  },
  old: {
    name: "Homes built before 1900",
    unit: "Homes built before 1900",
    house: "were built before 1900",
    source: "Council Tax records, 2026",
    value: (x) => x.age[0],
    city: () => core.cityAge[0],
    write: (v) => (v > 95 ? "Over 95%" : v < 5 ? "Under 5%" : whole(v)),
    split: [10, 50],
  },
  crime: {
    name: "Crimes closed with no suspect",
    unit: "Crimes closed with no suspect",
    source: "Merseyside Police, May 2025 to April 2026, without anti-social behaviour",
    value: (x) => x.x.crime,
    city: () => facts.city.crime,
    write: whole,
    none: "Too few crimes",
    split: [26, 34],
  },
  stops: {
    name: "Stop and searches with no action taken",
    unit: "Searches where police took no action",
    source: "Merseyside Police, November 2025 to October 2026. One person can be searched more than once",
    value: (x) => x.x.stops,
    city: () => facts.city.stops,
    write: whole,
    none: "Too few searches",
    split: [72, 77],
    ward: true,
  },
  fires: {
    name: "Outdoor fires started on purpose",
    unit: "Fires started on purpose, April 2023 to March 2026",
    source: "MHCLG fire statistics, April 2023 to March 2026. “Deliberate” is the lead fire officer’s judgement",
    value: (x) => x.x.fires,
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
  bets: {
    name: "Betting shops",
    unit: "Betting shops in each ward",
    source: "Gambling Commission premises register, 29 December 2026. It can include shops that have closed or never opened",
    value: (x) => x.x.bets,
    city: () => facts.city.bets,
    write: String,
    split: [1, 3],
    legend: ["None", "1 to 3", "4 or more"],
    ward: true,
  },
  schools: {
    name: "Free school meals",
    unit: "Pupils who can get free school meals",
    explain: "Based on low family income. It doesn’t count the free lunches all infants get.",
    source: "Department for Education, January 2026",
    city: () => facts.city.fsm,
    write: whole,
    split: [25, 45],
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
    name: "Sewage spills into the Mersey",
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
    unit: "Compared with all areas in England",
    explain: "Deprivation is an official score covering income, jobs, health, education, crime, housing and surroundings.",
    source: "Indices of Deprivation, 2025",
    value: (x) => x.v[1] ?? x.tenth, // a ward has no group of its own, only its share of areas in the first
    write: depth,
    legend: ["Less deprived", "Most deprived 10% to 30%", "Most deprived 10%"],
  },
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
  ["Homes", ["price", "resale", "tax", "btl", "old"]],
  ["Crime and fires", ["crime", "stops", "fires"]],
  ["Food and shops", ["take", "bets"]],
  ["Schools, health and money", ["schools", "gps", "fuel", "decile"]],
  ["River and rail", ["sewage", "stations"]],
];
// Topics for the whole city. Council tax is only on the street and ward pages.
const CITY_GROUPS = GROUPS.map(([name, keys]) => [name, keys.filter((k) => k !== "tax")]);
const CITY_TOPICS = CITY_GROUPS.flatMap(([, keys]) => keys);
const TOPICS = GROUPS.flatMap(([, keys]) => keys);
const CENSUS = ["owned", "private", "social", "nocar", "crowded"];
const HOMES = ["nocar", "owned", "private", "social", "fuel", "crowded"];
const PICTURED = ["nocar", "owned", "private", "decile", "social", "fuel", "crowded"]; // can be compared and shared
const COMPARED = ["price", "tax", "btl", "old", "crime", "take", "fires", ...PICTURED]; // known for areas as well as wards
const COUNTED = ["price", "tax", "take", "fires"]; // drawn against the biggest nearby, as they have no natural top
const THEN = { nocar: 0, private: 1, social: 2, owned: 3 }; // position in the 2011 figures
const ERAS = ["Before 1900", "1900 to 1929", "1930 to 1964", "1965 to 1999", "2000 onwards"];

const get = (place, key) => MEASURES[key].value(place);
const cityGet = (key) => MEASURES[key].city();
const show = (key, v) => (v === null ? MEASURES[key].none || "Too few sales" : MEASURES[key].write(v));
const source = (key) => MEASURES[key].source || CENSUS_SOURCE;
const overflows = () => facts.overflows.flatMap((place) => place.pipes);
const mostDeprived = () => core.areas.filter((a) => get(a, "decile") === 1).length;
// A typical price from fewer than 30 sales is shown, but not ranked.
const steady = (place, key) => get(place, key) !== null && (!["price", "tax"].includes(key) || place.sold[1] >= 30);

const NO_FIGURE = "#d3d7d6";
// Which of the three map colours a figure gets.
const bandOf = (key, v, split = MEASURES[key].split) =>
  key === "decile" ? (v >= 4 ? 0 : v >= 2 ? 1 : 2) : v < split[0] ? 0 : v <= split[1] ? 1 : 2;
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
function legend(key, split) {
  const swatches = bandWords(key, split).map((text, i) => [OL.COLOURS.bands[i], text]);
  const places = MEASURES[key].ward ? core.wards : core.areas;
  const gaps = MEASURES[key].value ? places.some((a) => get(a, key) === null) : MEASURES[key].none;
  if (gaps) swatches.push([NO_FIGURE, show(key, null)]);
  return `<p class="keytitle">${MEASURES[key].unit}</p><ul class="key">${swatches.map(([fill, text]) => `<li><i style="background:${fill}"></i>${text}</li>`).join("")}</ul>`;
}

// Consumer Prices Index (ONS, D7BT): the average for 2024 to September 2026 against the average for 2005 to 2007.
const PRICES_ROSE = Math.round((137.73 / 79.93 - 1) * 100);

const wardOf = (area) => core.wards[area.w];
const areaName = (a) => `${a.n} area`; // named after one street, but covers several
// pipeline/pages.py gives every area and ward its own address, and marks its pages with data-root, the way back to the
// front page. Without it, such as when opened from disk, everything lives after the # of one page.
const ROOT = document.documentElement.dataset.root && new URL(document.documentElement.dataset.root, location.href).pathname;
const HOME = `${ROOT || ""}#/`;
const topicUrl = (key) => `${HOME}?show=${key}`;
const topicName = (key) => ({ decile: "Most deprived areas", stops: "Stop and search" })[key] || MEASURES[key].name;
const slug = (name) =>
  name
    .toLowerCase()
    .replace(/['’]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
const pageUrl = (kind, place) => (ROOT ? `${ROOT}${kind}/${slug(place.n)}/` : `#/${kind}/${place.c}`);
const areaUrl = (a, street) => pageUrl("area", a) + (street && street !== a.n ? `?street=${encodeURIComponent(street)}` : "");
const wardUrl = (w) => pageUrl("ward", w);
const placeUrl = (place, key) => `${place.c.startsWith("E01") ? areaUrl(place) : wardUrl(place)}?show=${key}`;
// An area lists the schools of its main ward, which isn’t always the ward the school is in.
const schoolUrl = (s) =>
  s.i === null || core.areas[s.i].w !== s.w ? wardUrl(core.wards[s.w]) : placeUrl(core.areas[s.i], "schools");

// The figure where an area is furthest from the middle of all areas, whether high or low. It decides what a street opens on.
// Crime is left out, as its figure mostly follows the kinds of crime: one shop with a lot of shoplifting can double it.
// So are fires and takeaways, as raw counts depend on the size and use of an area.
const mostUnusual = (a) => unusualFirst(a).find((k) => !["fires", "take"].includes(k));
function periodOf(k) {
  if (CENSUS.includes(k)) return "Census 2021";
  return {
    price: "Oct 2023 to Sep 2026",
    tax: "2026/27 bill · sales from Oct 2023 to Sep 2026",
    resale: "2005–07 to 2024–26 · before inflation",
    old: "Council tax records, 2026",
    btl: "Oct 2023 to Sep 2026",
    fires: "Apr 2023 to Mar 2026",
    crime: "May 2025 to Apr 2026",
    stops: "Nov 2025 to Oct 2026",
    gps: "December 2026",
    schools: "January 2026",
    bets: "December 2026",
    take: day(facts.city.foodDate),
    fuel: "2024 estimate",
    decile: "2025",
  }[k];
}
function unusualFirst(area) {
  const keys = [...TOPICS, ...CENSUS].filter((k) => k !== "crime" && MEASURES[k].value && !MEASURES[k].ward && steady(area, k));
  const distance = (key) => {
    const all = core.areas.map((a) => get(a, key)).filter((v) => v !== null);
    const v = get(area, key);
    const below = all.filter((x) => x < v).length + all.filter((x) => x === v).length / 2; // ties share the middle place
    return Math.abs(below / all.length - 0.5);
  };
  const order = keys.map((k) => [distance(k), k]).sort((a, b) => b[0] - a[0]);
  return order.map(([, k]) => k);
}

// Areas that share an edge, as pairs. A shared corner doesn't count.
let pairs = null;
function borders() {
  if (pairs) return pairs;
  const at = new Map();
  core.areas.forEach((a, i) => new Set(a.rings.flat().map(String)).forEach((p) => at.set(p, [...(at.get(p) || []), i])));
  const shared = new Map();
  at.forEach((l) => l.forEach((i) => l.forEach((j) => i < j && shared.set(`${i},${j}`, (shared.get(`${i},${j}`) || 0) + 1))));
  pairs = [...shared].filter(([, points]) => points > 2).map(([pair]) => pair.split(",").map((i) => core.areas[i]));
  return pairs;
}
function neighbours(area) {
  const corners = new Set(area.rings.flat().map(String));
  return core.areas.filter((a) => a !== area && a.rings.flat().some((p) => corners.has(String(p))));
}
// The five biggest differences between areas that share an edge, using each area once.
function divides(key) {
  const gap = ([a, b]) => Math.abs(get(a, key) - get(b, key));
  const used = new Set();
  const found = [];
  for (const pair of borders()
    .filter((p) => p.every((a) => steady(a, key)))
    .sort((p, q) => gap(q) - gap(p))) {
    if (pair.some((a) => used.has(a))) continue;
    pair.forEach((a) => used.add(a));
    found.push([...pair].sort((a, b) => get(b, key) - get(a, key)));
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
    .sort((a, b) => a[0] - b[0])
    .slice(0, 15)
    .map(([, v]) => v)
    .sort((a, b) => a - b);
  const split = [Math.round(values[5]), Math.round(values[10])];
  return split[0] > 0 && split[1] > split[0] ? split : undefined;
}
