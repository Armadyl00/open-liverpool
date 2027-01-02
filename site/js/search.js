/* Street, postcode and ward search. It all happens in the browser. */
const SHORT = {
  st: "street",
  rd: "road",
  ave: "avenue",
  av: "avenue",
  ln: "lane",
  dr: "drive",
  cl: "close",
  pl: "place",
  sq: "square",
  gdns: "gardens",
  gr: "grove",
  cres: "crescent",
  tce: "terrace",
  pk: "park",
  saint: "st",
  "&": "and",
};
const plain = (s) => {
  const words = s
    .toLowerCase()
    .replace(/['’.]/g, "")
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .split(" ");
  return words.map((w, i) => (w === "st" && i === 0 ? w : SHORT[w] || w)).join(" ");
};

// The streets and postcodes of one borough. row is the street's place in onstreet.js.
async function loadStreets(place) {
  if (place.streets) return;
  const [s] = await Promise.all([OL.load(`${place.path}search`), ready(place)]);
  const { areas, wards } = place.core;
  // A postcode carries its own ward when that differs from most of its small area.
  place.codes = s.postcodes.split(" ").map((entry) => {
    const [code, area, ward] = entry.split(":");
    return [code, areas[area], ward === undefined ? areas[area].ward : wards[ward]];
  });
  const counts = new Map();
  for (const [name] of s.streets) counts.set(name, (counts.get(name) || 0) + 1);
  place.streets = s.streets.map(([n, at], row) => ({
    n,
    p: plain(n),
    areas: at.map((i) => areas[i]),
    row,
    section:
      counts.get(n) > 1
        ? at
            .map((i) => areas[i].c)
            .sort()
            .join(".")
        : undefined,
  }));
}
// Area codes survive reordering of the street index. Never guess between overlapping groups.
function streetGroup(a, street, section) {
  const matches = a.at.streets.filter((s) => s.n === street && s.areas.includes(a) && (!section || s.section === section));
  return matches.length === 1 ? matches[0] : null;
}
function streetUrl(a, street, section) {
  const url = areaUrl(a, street);
  return section ? url + (url.includes("?") ? "&" : "?") + "section=" + encodeURIComponent(section) : url;
}
// Count postcode coverage using the same area and ward assignments as the published flood statistics.
async function showFloodCoverage(el, place, includes) {
  if (!el) return;
  try {
    const [, risk] = await Promise.all([loadStreets(place), OL.load(`${place.path}floodrisk`)]);
    if (risk.length !== place.codes.length) throw new Error("Incomplete flood risk data");
    let total = 0;
    let listed = 0;
    place.codes.forEach((entry, i) => {
      if (!includes(entry)) return;
      total++;
      if (risk[i] !== null) listed++;
    });
    el.textContent = `EA coverage: ${number(listed)} of ${number(total)} postcodes.`;
  } catch {
    el.textContent = "EA postcode coverage could not be loaded.";
  }
}
// Search always covers every borough.
let index = null;
async function loadSearch() {
  await Promise.all(EVERYWHERE.map(loadStreets));
  if (index) return;
  const streets = EVERYWHERE.flatMap((place) => place.streets);
  const localities = EVERYWHERE.flatMap((b) => [
    { name: plain(b.name), council: b },
    ...[...b.about.names, ...b.core.wards].map((town) => ({ name: plain(town.n), town })),
  ]).sort((a, b) => b.name.length - a.name.length);
  const codes = EVERYWHERE.flatMap((place) => place.codes);
  // Area labels show only the main districts. Keep every published district for search.
  const districts = new Map();
  for (const [code, a] of codes) {
    if (!districts.has(a)) districts.set(a, new Set());
    districts.get(a).add(code.slice(0, -3));
  }
  index = { streets, codes, districts, localities, names: new Set(streets.map((s) => s.p)) };
}

// Shared links can only label the map with a street that actually crosses that area.
function streetIn(area, name) {
  if (!name || name === area.n) return area.n;
  return area.at.streets?.find((s) => s.n === name && s.areas.includes(area))?.n;
}

// How many letters are wrong, missing, extra or swapped with the next one.
function slips(a, b) {
  let [before, last] = [[], [...Array(b.length + 1).keys()]];
  for (let i = 1; i <= a.length; i++) {
    const now = [i];
    for (let j = 1; j <= b.length; j++) {
      now[j] = Math.min(last[j] + 1, now[j - 1] + 1, last[j - 1] + (a[i - 1] !== b[j - 1]));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) now[j] = Math.min(now[j], before[j - 2] + 1);
    }
    [before, last] = [last, now];
  }
  return last[b.length];
}
// Parse a partial address only after trying the complete name. A road can cross several
// wards or postcode districts. Keep the section the person asked for, even on the other borough's page.
function addressParts(text) {
  let street = text
    .replace(/^((flat|apartment|apt|unit)( \w+)?( |$))?(\d+[a-z]?( |$))*/, "")
    .replace(/( (merseyside|england|uk))+$/, "");
  const district = street.match(/ ((?:l|pr?)\d{0,2})$/)?.[1].toUpperCase();
  if (district) street = street.slice(0, -district.length - 1).replace(/( (merseyside|england|uk))+$/, "");
  const council = EVERYWHERE.find((b) => street.endsWith(" " + plain(b.name)));
  if (council) street = street.slice(0, -council.name.length - 1);

  const local = index.localities.find((p) => p.town && street.endsWith(" " + p.name));
  if (local) street = street.slice(0, -local.name.length - 1);
  const crosby = street.endsWith(" crosby");
  if (crosby) street = street.replace(/ crosby$/, "");

  // Keep the street visible while someone types e.g. "Lord Street, Southp".
  // A single matching suggestion still needs confirmation until the town is complete.
  let pending = false;
  let places = local ? [local] : [];
  if (!local && !crosby && !index.names.has(street)) {
    for (let cut = street.lastIndexOf(" "); cut > 0; cut = street.lastIndexOf(" ", cut - 1)) {
      if (!index.names.has(street.slice(0, cut))) continue;
      const prefix = street.slice(cut + 1);
      places = index.localities.filter((p) => p.name.startsWith(prefix));
      if (places.length) {
        street = street.slice(0, cut);
        pending = true;
      }
      break;
    }
  }
  const matches = (a) => {
    if (council && council !== a.at) return false;
    if (crosby && a.ward.n !== "Great Crosby") return false;
    if (!places.length) return true;
    return places.some(({ council, town }) => {
      if (council) return council === a.at;
      if (town.at !== a.at) return false;
      return town === a.ward || town.wards?.includes(a.w) || town.areas?.includes(a.at.core.areas.indexOf(a));
    });
  };
  return { street, matches, council, district, pending, streetOnly: !!(district || places.length || crosby) };
}
const spaced = (c) => `${c.slice(0, -3)} ${c.slice(-3)}`;
function find(text) {
  const within = text.toUpperCase().match(/\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\s*$/);
  const code = (within ? within[0] : text.toUpperCase()).replace(/[^A-Z0-9]/g, "");
  if (/^[A-Z]{1,2}\d/.test(code)) {
    // Keep a district like L1 separate from L10 through L19.
    const district = text
      .trim()
      .toUpperCase()
      .match(/^((?:L|PR)\d{1,2})(?:\s|$)/)?.[1];
    const hits = [];
    for (const entry of index.codes) {
      const [c] = entry;
      if (c === code) hits.unshift(entry);
      else if (c.startsWith(code) && (!district || c.slice(0, -3) === district) && hits.length < 8) hits.push(entry);
    }
    if (hits.length)
      return {
        partial: hits[0][0] !== code,
        list: hits
          .slice(0, 8)
          .map(([c, a, ward]) => ({ title: spaced(c), sub: `${ward.n} ward, ${a.at.name}`, code: c, a, codeWard: ward })),
      };
    return {
      none: /^[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}$/.test(code)
        ? `${spaced(code)} isn’t in our Liverpool or Sefton postcodes. It may be outside both council areas or very new.`
        : "No Liverpool or Sefton postcodes start with that.",
    };
  }
  let q = plain(text);
  if (q.length < 2) return { none: "" };
  const score = (p) => (p === q ? 0 : p.startsWith(q) ? 1 : p.includes(` ${q}`) ? 2 : q.length > 3 && p.includes(q) ? 3 : 9);
  // “Everton” more likely means the wards of that name than Everton Brow. A street typed in full still comes first.
  // Crosby spans several wards. Offer Great Crosby for confirmation before opening any road.
  const wardScore = (p) => (score(p) === 1 || (q === "crosby" && p === "great crosby") ? 0.6 : score(p) + 0.5);
  const places = (score, wardScore) =>
    [
      ...EVERYWHERE.flatMap(({ about }) => about.names).map((name) => ({
        title: name.n,
        sub: `${partsOf(name)} in ${name.at.name}`,
        name,
        at: name.at,
        s: wardScore(plain(name.n)) - 0.1,
      })),
      ...EVERYWHERE.flatMap(({ core }) => core.wards).map((ward) => ({
        title: ward.n,
        sub: `Ward in ${ward.at.name}`,
        ward,
        at: ward.at,
        s: wardScore(plain(ward.n)),
      })),
      ...index.streets.map(({ n, p, areas, section }) => ({
        title: n,
        sub: `${areas[0].ward.n}, ${areas[0].at.name}${areas.length > 1 ? `, ${areas.length} parts` : ""}`,
        areas,
        a: areas[0],
        street: n,
        section,
        at: areas[0].at,
        s: score(p),
      })),
    ]
      .filter((r) => r.s < 9)
      // Both boroughs have an Albert Road. The one in the borough on the page comes first.
      .sort(
        (a, b) =>
          a.s - b.s ||
          a.title.length - b.title.length ||
          a.title.localeCompare(b.title) ||
          (b.at === borough) - (a.at === borough),
      );
  let exact = places(score, wardScore);
  if (!exact.length) {
    const { street, matches, council, district, pending, streetOnly } = addressParts(q);
    if (street !== q) {
      q = street;
      if (q.length < 2) return { none: "" };
      exact = places(score, wardScore);
      if ((council || streetOnly) && exact.length) {
        const nearby = [];
        const prefixes = [];
        for (const r of exact) {
          if (!streetOnly && !r.street && r.at === council) nearby.push(r);
          const sections = r.areas?.filter(matches) || [];
          if (district) {
            for (const a of sections) {
              const districts = index.districts.get(a);
              if (!districts) continue;
              const hit = { ...r, a, sub: `${areaName(a)}, ${a.at.name}` };
              if (districts.has(district)) nearby.push(hit);
              else if ([...districts].some((d) => d.startsWith(district))) prefixes.push(hit);
            }
            continue;
          }
          const a = sections[0];
          if (a) nearby.push(a === r.a ? r : { ...r, a, sub: `${a.ward.n}, ${a.at.name}, ${r.areas.length} parts` });
        }
        // A district confirms area coverage only. Ask which section the person means.
        if (district && (nearby.length || prefixes.length)) {
          const choices = nearby.length ? nearby : prefixes;
          const named = choices.filter((r) => r.s === 0);
          return { list: named.length ? named : choices.slice(0, 8), unfinished: true, district: true };
        }
        if (pending) return { list: (nearby.length ? nearby : exact).slice(0, 8), unfinished: true };
        if (!nearby.length) return { list: exact.slice(0, 8), close: true };
        exact = nearby;
      }
    }
  }
  if (q === "crosby" && exact.length) return { list: exact.slice(0, 8), close: true };
  if (exact.length) return { list: exact.slice(0, 8) };
  // Nothing matches, so look for names spelled nearly the same, whole or as far as has been typed.
  const allowed = q.length < 4 ? 0 : q.length < 8 ? 1 : 2;
  const near = (p) => {
    const wrong = allowed ? Math.min(slips(q, p), slips(q, p.slice(0, q.length)) + 0.5) : 9;
    return wrong <= allowed + 0.5 ? wrong : 9;
  };
  const close = places(near, (p) => near(p) + 0.5);
  return close.length
    ? { list: close.slice(0, 5), close: true }
    : { none: `We can’t find “${text.trim()}” in Liverpool or Sefton. Try another spelling or a postcode.` };
}

let boxes = 0;
function addSearch(el, { pick, wards = true, value = "", label = "Street or postcode" }) {
  const id = `s${boxes++}`;
  el.innerHTML = `<form class="find" role="search" aria-label="${label}" autocomplete="off"><label class="hide" for="${id}">${label}</label>
    <input id="${id}" type="text" role="combobox" aria-expanded="false" aria-controls="${id}l" aria-autocomplete="list"
      placeholder="${label}" value="${esc(value)}" spellcheck="false" autocapitalize="words"><button>Search</button>
    <ul id="${id}l" role="listbox" aria-label="Results" hidden></ul><p class="none" role="status" hidden></p></form>`;
  const [form, input, list, none] = ["form", "input", "ul", ".none"].map((s) => $(s, el));
  let results = [];
  let at = -1;
  let needsChoice = false;
  const close = () => {
    list.hidden = none.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    at = -1;
  };
  const choose = (r) => {
    close();
    r.numberIgnored = !!r.street && /^(?:(?:flat|apartment|apt|unit) +)?\d/i.test(input.value.trim());
    input.value = r.title;
    input.blur();
    pick(r);
  };
  const mark = () => {
    [...list.children].forEach((li, i) => li.setAttribute("aria-selected", i === at));
    if (at >= 0) {
      input.setAttribute("aria-activedescendant", list.children[at].id);
      list.children[at].scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  };
  async function suggest() {
    // Editing the query cancels the old option, even if its ID is reused by the new list.
    at = -1;
    input.removeAttribute("aria-activedescendant");
    mark();
    const text = input.value;
    try {
      await loadSearch();
    } catch {
      none.textContent = "Search couldn’t load. Check your connection and try again.";
      none.hidden = false;
      return;
    }
    if (text !== input.value) return;
    const found = find(text);
    results = (found.list || []).filter((r) => wards || r.a);
    needsChoice = !!(found.close || found.partial || found.unfinished);
    list.classList.toggle("unfinished", !!found.unfinished);
    list.classList.toggle("district", !!found.district);
    list.classList.toggle("partial", !!found.partial);
    list.classList.toggle("guess", !!found.close);
    at = -1;
    list.innerHTML = results
      .map(
        (r, i) =>
          `<li role="option" id="${id}o${i}" aria-selected="false"><b>${esc(r.title)}</b> <span>${esc(r.sub)}</span></li>`,
      )
      .join("");
    list.hidden = !results.length;
    input.setAttribute("aria-expanded", String(!!results.length));
    none.textContent = found.none || "";
    none.hidden = !found.none;
  }
  input.addEventListener("focus", () => {
    loadSearch().catch(() => {});
    input.select();
  });
  input.addEventListener("input", suggest);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") close();
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && results.length && !list.hidden) {
      e.preventDefault();
      at = (at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1) + results.length) % results.length;
      mark();
    }
  });
  input.addEventListener("blur", () => setTimeout(() => document.activeElement !== input && close(), 150));
  list.addEventListener("mousedown", (e) => {
    // Keep focus in the input until the click can select the option.
    if (e.target.closest("li")) e.preventDefault();
  });
  list.addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (li) choose(results[[...list.children].indexOf(li)]);
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const chosen = at;
    if (list.hidden || !results.length) await suggest();
    if (needsChoice && chosen < 0) return input.focus(); // Require a choice for partial postcodes and spelling suggestions.
    const r = results[Math.max(0, chosen)];
    if (r) choose(r);
    else input.focus();
  });
}

// The two school maps share a local list. For banks and stations, local pages show distances.
const LOCAL_TOPIC = { ofsted: "schools", banks: "bank", stations: "rail" };

// The postcode stays in this tab. Copying the link only shares the surrounding area.
let note = null;
function openResult(r) {
  const requested = new URLSearchParams(address().split("?")[1]).get("show");
  const key = TOPICS.includes(requested) || CENSUS.includes(requested) ? LOCAL_TOPIC[requested] || requested : null;
  if (r.name) return go(nameUrl(r.name));
  if (r.ward) return go(key && (MEASURES[key].value || key === "schools") ? placeUrl(r.ward, key) : wardUrl(r.ward));
  let url = streetUrl(r.a, r.street, r.section);
  if (r.code) url += "?areaOnly=1";
  if (r.numberIgnored) url += (url.includes("?") ? "&" : "?") + "streetOnly=1";
  if (key) url += (url.includes("?") ? "&" : "?") + topicQuery(key);
  note = r.code ? { url, code: r.code, a: r.a, codeWard: r.codeWard } : null;
  go(url);
}
