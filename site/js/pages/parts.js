/* The four parts of every street and ward page: People, Homes, Crime and Local. */
// The first figure in each part is the one the map starts on. People and Crime open with charts, so theirs has no row.
const PARTS = {
  people: ["People", ["alone", "young", "older", "shared", "nocar", "fuel", "crowded", "decile"]],
  homes: ["Homes", ["price", "owned", "private", "social", "old", "tax", "giga", "flood", "btl", "resale"]],
  crime: ["Crime", ["crimes", "crime", "stops", "fires"]],
  local: ["Local", ["take", "gps", "schools", "bets"]],
};
const CHARTED = ["alone", "young", "older", "shared", "crimes"]; // drawn in the charts, so not repeated in the table
const partOf = (key) => Object.keys(PARTS).find((p) => PARTS[p][1].includes(key));

const AGES = ["Under 15", "15 to 24", "25 to 44", "45 to 64", "65 and over"];
const LIVING = ["Living alone", "Couples and families", "Shared or student homes", "Other homes with children"];
const RELIGIONS = ["No religion", "Christian", "Muslim", "Other religions", "Didn’t answer"];

const middle = (values) => {
  const v = [...values].sort((a, b) => a - b);
  return (v[Math.floor((v.length - 1) / 2)] + v[Math.ceil((v.length - 1) / 2)]) / 2;
};

const typicalStops = () => Math.round(middle(core.wards.map((w) => get(w, "stops"))));

// Bars for one place, each with a line and a number for Liverpool.
function mix(title, names, here, city) {
  const top = Math.max(...here, ...(city || []), 1) * 1.05;
  const row = (name, i) => `<tr><th scope="row">${name}</th><td class="here">${city ? whole(here[i]) : number(here[i])}</td>
    <td class="meter"><div><i style="width:${(here[i] / top) * 100}%"></i>${city ? `<u style="left:${(city[i] / top) * 100}%"></u>` : ""}</div></td>
    ${city ? `<td class="city">${whole(city[i])}</td>` : ""}</tr>`;
  const head = city ? "" : ' class="hide"';
  return `<section><h2>${title}</h2><table class="mix"><thead${head}><tr><th><span class="hide">Group</span></th>
    <th>${city ? "Here" : "Crimes"}</th><td class="meter"></td>${city ? '<th><span class="mark">Liverpool</span></th>' : ""}</tr></thead>
    <tbody>${names.map(row).join("")}</tbody></table></section>`;
}
const agesOf = (x, city) => mix("Ages", AGES, x.aged, city && city.aged);

const CHARTS_OF = {
  people: ({ x }) => `<div class="mixes">${agesOf(x, facts.city)}
      ${mix("Who shares a home", LIVING, x.living, facts.city.living)}
      ${mix("Religion", RELIGIONS, x.religion, facts.city.religion)}</div>
    <p class="src">Census 2021. Ages and religion are out of 100 people, and homes are out of 100 homes.</p>`,
  crime(place) {
    const { x } = place;
    const kinds = [...x.kinds].sort((a, b) => b[1] - a[1]).map(([k, n]) => [facts.city.crimeTypes[k][0], n]);
    const rest = sum([0, ...kinds.slice(6).map(([, n]) => n)]);
    const rows = [...kinds.slice(0, 6), ...(rest ? [["Everything else", rest]] : [])];
    const [places, name] = place.w === undefined ? [core.wards, "ward"] : [core.areas, "area"];
    const reports = `${number(x.antisocial)} report${x.antisocial === 1 ? "" : "s"}`;
    return `<section><h2>Crimes recorded in a year</h2><p class="figure"><b>${number(x.crimes)}</b>
        <span>${number(Math.round(middle(places.map((p) => p.x.crimes))))} in a typical Liverpool ${name}</span></p>
        <p class="cap">There were also ${reports} of anti-social behaviour, which police count separately.</p></section>
      ${mix(
        "What they were",
        rows.map(([kind]) => kind),
        rows.map(([, n]) => n),
      )}
      <p class="src">Merseyside Police, ${WHEN.crimes}. Locations are approximate.</p>`;
  },
};

// Two plain sentences: the age group that stands out most, and what homes sell for.
function summary(place) {
  const here = place.w === undefined ? "in this ward" : "in this area";
  const words = ["under 15", "aged 15 to 24", "aged 25 to 44", "aged 45 to 64", "65 or over"];
  const { aged } = facts.city;
  const ratio = (i) => place.x.aged[i] / aged[i];
  const most = words.map((_, i) => i).sort((a, b) => ratio(b) - ratio(a))[0];
  const people =
    ratio(most) >= 1.25
      ? `${place.x.aged[most]}% of people ${here} are ${words[most]}, compared with ${aged[most]}% across Liverpool.`
      : `People ${here} are a similar mix of ages to Liverpool as a whole.`;
  if (place.w === undefined) return people; // a ward's price is in "What is it like to live in?"
  const [v, city] = [get(place, "price"), cityGet("price")];
  if (v === null) return `${people} Too few homes sold to give a typical price.`;
  const gap = v / city - 1;
  const homes =
    Math.abs(gap) < 0.05
      ? `about the same as the ${pounds(city)} across the city`
      : `${gap > 0 ? "more" : "less"} than the ${pounds(city)} across the city`;
  return `${people} Homes typically sell for ${pounds(v)}, ${homes}.`;
}

const partTabs = () =>
  `<div class="w tabs" role="tablist" aria-label="Figures">${Object.entries(PARTS)
    .map(([p, [name]]) => `<button role="tab" id="tab-${p}" data-part="${p}" aria-controls="part">${name}</button>`)
    .join("")}</div>`;
// Left and right arrows move between the tabs, as people using a keyboard expect.
function bindTabs(open) {
  const tabs = [...main.querySelectorAll("[role=tab]")];
  tabs.forEach((b, i) => {
    b.addEventListener("click", () => open(b.dataset.part));
    b.addEventListener("keydown", (e) => {
      const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
      if (next === undefined) return;
      e.preventDefault();
      const to = tabs[(next + tabs.length) % tabs.length];
      open(to.dataset.part);
      to.focus();
    });
  });
}
function markTab(part) {
  main.querySelectorAll("[role=tab]").forEach((b) => {
    b.setAttribute("aria-selected", b.dataset.part === part);
    b.tabIndex = b.dataset.part === part ? 0 : -1;
  });
  $("#part").setAttribute("aria-labelledby", `tab-${part}`);
}
