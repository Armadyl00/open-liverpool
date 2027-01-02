/* The drawings: brick houses, the logo and the small charts. */

// A terraced house doorway with the door standing open.
const LOGO = `<svg viewBox="0 0 36 44" aria-hidden="true"><path d="M1 44V18a17 17 0 0 1 34 0v26z" fill="#a3452f"/><path d="M7 44V18.500a11 11 0 0 1 22 0V44z" fill="#f3e3c8"/><path d="M7 18.500a11 11 0 0 1 22 0z" fill="#fff"/><path d="M18 18.500v-11M18 18.500 10.200 10.700M18 18.500l7.800-7.800M7 18.500h22" stroke="#a3452f" stroke-width="1.600"/><path d="M7 19.300 18.500 23v21H7z" fill="#23303a"/><circle cx="15.700" cy="33.500" r="1.200" fill="#f3e3c8"/></svg>`;

const DOORS = ["#27483f", "#1f2d3d", "#7b2027", "#2b2b2b", "#c08a2c", "#3f6480", "#5c3b52"],
  BRICKS = ["#a3452f", "#96402c", "#ad4d35"];
function houseSymbol(id, on, brick, door) {
  const frame = on ? "#fff" : "#c3c9c9",
    glass = on ? "#cfdde2" : "#fff",
    stone = on ? "#e8d9c8" : "#dfe3e3",
    side = on ? "#7f3422" : "#c8cdcd";
  return `<symbol id="${id}" viewBox="0 0 24 44"><path d="M18 2h5v9h-5z" fill="${on ? "#83351f" : "#d3d8d8"}"/><path d="M18.600 0h1.400v2h-1.400zM21 0h1.400v2H21z" fill="${on ? "#c98a5c" : "#d3d8d8"}"/><path d="M0 7h24v8H0z" fill="${on ? "#46545d" : "#dfe3e3"}"/><path d="M0 15h24v27H0z" fill="${on ? brick : "#f3f4f3"}"/><path d="M0 14.600h24" stroke="${on ? "#2f3a41" : "#c8cdcd"}" stroke-width=".9"/><path d="M0 7v35" stroke="${side}" stroke-width=".7"/><g fill="${glass}" stroke="${frame}" stroke-width=".9"><path d="M3 18h6v7H3zM14 18h6v7h-6zM3 30h8v8H3z"/></g><path d="M3 21.500h6M14 21.500h6M7 30v8M3 33h8" stroke="${frame}" stroke-width=".8"/><path d="M2.300 25.500h7.400M13.300 25.500h7.400M2.300 38.600h9.400M13.500 28.600h7" stroke="${stone}" stroke-width="1.300"/><path d="M14.300 29.300h5.400V42h-5.400z" fill="${on ? door : "#e3e7e6"}"/><path d="M15.300 30.300h3.400v2h-3.400z" fill="${glass}"/></symbol>`;
}
const pane = (x, y, w, h, glass = "#cfdde2", frame = "#fff") =>
  `<path d="M${x} ${y}h${w}v${h}h-${w}z" fill="${glass}" stroke="${frame}" stroke-width=".9"/>`;
// One house for each building period after 1900. The first period uses the brick terrace above.
const LATER = {
  e1: `<path d="M3 1h5v9H3z" fill="#8d4a2e"/><path d="M0 9h24v7H0z" fill="#7b4a3c"/><path d="M0 16h24v26H0z" fill="#c4714c"/><path d="M11 16 18 5l6 9.500V16z" fill="#efe6d8" stroke="#7b4a3c" stroke-width=".8"/><path d="M12 16h11v26H12z" fill="#cf8059"/>${pane(13.5, 18.5, 8, 6)}${pane(13.5, 30, 8, 8)}<path d="M17.500 18.500v6M17.500 30v8M12 27h11" stroke="#fff" stroke-width=".9"/>${pane(3, 19, 5, 6)}<path d="M3 29h5.500v13H3z" fill="#27483f"/>`,
  e2: `<path d="M19 0h3v7h-3z" fill="#9a6a50"/><path d="M0 16 5 5h19v11z" fill="#94543c"/><path d="M0 16h24v13H0z" fill="#ece3d3"/><path d="M0 29h24v13H0z" fill="#a9603f"/><path d="M2 17.500h11v23H2z" fill="#f6f0e6"/>${pane(3, 19, 9, 7)}${pane(3, 31, 9, 7)}<path d="M6 19v7M9 19v7M6 31v7M9 31v7" stroke="#fff" stroke-width=".8"/>${pane(16, 19, 5, 6)}<path d="M15.500 30h5.500v12h-5.500z" fill="#3f6480"/>`,
  e3: `<path d="M0 10h24v6H0z" fill="#5f554d"/><path d="M0 16h24v26H0z" fill="#b99f80"/><path d="M0 26.500h24v2.500H0z" fill="#e9e4da"/>${pane(2.5, 18.5, 11, 6)}${pane(16.5, 18.5, 5, 6)}${pane(2.5, 31, 11, 7)}<path d="M8 18.500v6M8 31v7" stroke="#fff" stroke-width=".9"/><path d="M16 30.500h5.500V42H16z" fill="#5c3b52"/>`,
  e4: `<path d="M0 6h24v3H0z" fill="#39474e"/><path d="M0 9h24v33H0z" fill="#71878f"/><path d="M14 9h10v33H14z" fill="#d9dddb"/>${pane(2.5, 12, 8, 9, "#33434c", "#e9eceb")}${pane(16, 12, 6, 6, "#33434c", "#fff")}${pane(2.5, 26, 8, 12, "#33434c", "#e9eceb")}${pane(16, 21.5, 6, 6, "#33434c", "#fff")}<path d="M16 31h6v11h-6z" fill="#2b3338"/>`,
};
const SYMBOLS =
  houseSymbol("h", false) +
  BRICKS.map((b, i) => DOORS.map((d, j) => houseSymbol(`h${i}${j}`, true, b, d)).join("")).join("") +
  Object.entries(LATER)
    .map(
      ([id, art]) => `<symbol id="${id}" viewBox="0 0 24 44">${art}<path d="M0 9v33" stroke="#0002" stroke-width=".7"/></symbol>`,
    )
    .join("");
document.body.insertAdjacentHTML(
  "beforeend",
  `<svg width="0" height="0" style="position:absolute" aria-hidden="true">${SYMBOLS}</svg>`,
);
const brick = (k) => `h${k % 7 === 3 ? 1 : k % 5 === 1 ? 2 : 0}${(k * 5 + (k >> 2)) % 7}`;
const houseRow = (count, start, id) =>
  Array.from({ length: count }, (_, i) => `<use href="#${id(start + i)}" x="${i * 24}" width="24" height="44"/>`).join("") +
  `<path d="M0 42.700h${count * 24}" stroke="#9aa3a6" stroke-width="1.300"/>`;
function hundredHouses(perRow, id) {
  const count = innerWidth < 760 ? 20 : perRow;
  const row = (_, r) => `<svg viewBox="0 0 ${count * 24} 44">${houseRow(count, r * count, id)}</svg>`;
  return Array.from({ length: 100 / count }, row).join("");
}
// 100 houses with v of them coloured in.
function terrace(v, perRow, caption = "") {
  const n = Math.round(v);
  return `<figure class="terrace">${caption && `<figcaption>${caption}</figcaption>`}
    <div role="img" aria-label="${n} of 100 houses coloured">${hundredHouses(perRow, (k) => (k < n ? brick(k) : "h"))}</div></figure>`;
}
// 100 houses in the style of each building period.
function houseAges(profile, perRow = 50) {
  const { icons: age, shares, counts, suppressed, known, unknown, total } = profile;
  const coverage = `<p class="cap">Published counts by age: ${number(known)}. Unknown age: ${unknown === null ? "suppressed" : number(unknown)}. Total homes: ${number(total)}. Counts are rounded independently to tens. Shares exclude unknown ages and suppressed counts.</p>`;
  if (!known) return coverage;
  const label = (i) =>
    shares[i] === null ? "Suppressed" : `${show("old", shares[i])} (${number(counts[i])}${suppressed[i] ? ", partial" : ""})`;
  const ends = age.map((_, i) => age.slice(0, i + 1).reduce((x, y) => x + y));
  const era = (k) => ends.findIndex((end) => k < end);
  const house = (i) => `<svg viewBox="0 0 24 44" aria-hidden="true"><use href="#${i ? `e${i}` : "h00"}"/></svg>`;
  return `<div class="terrace" role="img" aria-label="${age.map((_, i) => `${label(i)} ${ERAS[i].toLowerCase()}`).join(", ")}">
      ${hundredHouses(perRow, (k) => (era(k) ? `e${era(k)}` : brick(k)))}</div>
    <ul class="built">${age.map((_, i) => `<li>${house(i)}<b>${label(i)}</b> ${ERAS[i]}</li>`).join("")}</ul>${coverage}`;
}

const bar = (width, fill, text) =>
  `<div class="bar"><i style="width:${width}%;background:${fill}${width ? "" : ";min-width:0"}"></i><b>${text}</b></div>`;
const labelledBar = (label, width, fill, text, note = "") =>
  `<div class="pricebar"><span>${label}</span>${bar(width, fill, text)}${note && `<small>${note}</small>`}</div>`;
const grid = (head, rows) =>
  `<table class="grid"><thead><tr>${head.map((h) => `<th scope="col">${h || '<span class="hide">Name</span>'}</th>`).join("")}</tr></thead><tbody>${rows
    .map(([first, ...rest]) => `<tr><th scope="row">${first}</th>${rest.map((c) => `<td>${c}</td>`).join("")}</tr>`)
    .join("")}</tbody></table>`;
// Upright bars. Each one is [value, label underneath].
function columns(bars, write, say, on = null) {
  const top = Math.max(...bars.map(([v]) => v));
  const draw = ([v, label], i) => {
    const pale = on === null || i === on ? "" : ";background:#cfd6d5";
    return `<div><b>${write(v)}</b><i style="height:${(v / (top || 1)) * 150}px${pale}${v ? "" : ";min-height:0"}"></i>${label ? `<span>${label}</span>` : ""}</div>`;
  };
  const words = bars.map(([v, label]) => `${label ? `${label} ` : ""}${write(v)}`).join(", ");
  return `<div class="columns" role="img" aria-label="${say}: ${words}">${bars.map(draw).join("")}</div>`;
}
const levelBoxes = (decile) =>
  `<div class="levels" aria-hidden="true">${DEPRIVATION_LEVELS.map((_, i) => `<i${i === levelOf(decile) ? ' class="on"' : ""}></i>`).join("")}</div>`;
const ends = (left, right) => `<div class="ends"><span>${left}</span><span>${right}</span></div>`;
// How many of the areas are at each level of deprivation.
function deprivationChart(on) {
  const bars = DEPRIVATION_LEVELS.map((level, i) => [core.areas.filter((a) => levelOf(get(a, "decile")) === i).length, level]);
  return columns(bars, String, `${borough.name} neighbourhoods by level of deprivation`, on ? levelOf(on) : null);
}
// Tables used on more than one page.
const business = ([name, , , id]) =>
  `<a href="https://ratings.food.gov.uk/business/${id}">${esc(name)}</a>${
    facts.city.pending.includes(id) ? " <small>New rating pending</small>" : ""
  }`;
// The three comparisons side by side, then houses and flats in each.
function resaleTables({ twice }) {
  const spans = Object.entries(RESALES);
  const hasReal = spans.every(([span]) => !twice[span].all || twice[span].all[3] != null);
  const headers = [
    "Same homes resold",
    "Typical change",
    hasReal ? "Period CPI" : "Inflation",
    hasReal ? "Median real change" : "After inflation",
    "Homes",
  ];
  const periods = grid(
    headers,
    spans.map(([span, { label, inflation }]) => {
      const [change, homes, , realPct] = twice[span].all || [null, 0];
      const real = change === null ? "" : signed(realPct ?? afterInflation(change, inflation));
      return [label, `<b>${show("resale", change)}</b>`, signed(inflation), real, number(homes)];
    }),
  );
  const kinds = ([span, { label, from, to }]) =>
    `<details${span === resaleSpan ? " open" : ""}><summary>Houses and flats, ${label}</summary>
      <p class="cap">Homes sold in ${from} and again in ${to}.</p>${resaleKinds(twice[span])}</details>`;
  const realNote = hasReal
    ? "“Median real change” is the median real change in matched homes, using each transaction’s own CPI month rather than the period-wide CPI benchmark; it summarises the group rather than any individual home. "
    : "“After inflation” applies the period-wide CPI benchmark to the typical change; it is not a transaction-month median. ";
  return `<div class="resales">${periods}<p class="cap">${realNote}The homes aren’t all the same in each row, so the two shorter periods don’t add up to the longest one.</p>
    ${spans.map(kinds).join("")}</div>`;
}
function resaleKinds(found) {
  const kinds = [
    ["house", "Houses"],
    ["flat", "Flats"],
    ["new", "Flats bought new"],
  ].filter(([k]) => found[k]);
  return grid(
    ["", "Typical change", "Homes", "Sold for less"],
    kinds.map(([k, label]) => {
      const [change, homes, less] = found[k];
      return [
        label,
        `<b>${signed(change)}</b>`,
        number(homes),
        bar((less / homes) * 65, BLUE, `${Math.round((100 * less) / homes)}%`),
      ];
    }),
  );
}
// New-build sales and their price premium, from the same three years as the sold prices above.
function newBuilds(x) {
  const [made, sales] = x.newBuild;
  if (!sales) return "";
  const pct = (100 * made) / sales;
  const share = made && pct < 0.1 ? "under 0.1%" : whole(Number(pct.toFixed(1)));
  const kinds = [
    ["T", "Terraced"],
    ["S", "Semi-detached"],
    ["D", "Detached"],
    ["F", "Flat"],
  ].filter(([k]) => x.newTypes[k][1]);
  const table = kinds.length
    ? grid(
        ["", "New build", "Existing home"],
        kinds.map(([k, name]) => {
          const [madePrice, madeN, oldPrice, oldN] = x.newTypes[k];
          return [
            name,
            `${pounds(madePrice)} <small>${number(madeN)} ${madeN === 1 ? "sale" : "sales"}</small>`,
            oldPrice === null
              ? "No sales"
              : `${pounds(oldPrice)} <small>${number(oldN)} ${oldN === 1 ? "sale" : "sales"}</small>`,
          ];
        }),
      )
    : "";
  return `<h3>New builds, ${WHEN.salesYears}</h3>
    <p class="cap">${number(made)} of ${number(sales)} standard sales ${made === 1 ? "was a new build" : "were new builds"} (${share}). These are sales, not the homes standing, and new-build sales register later with the Land Registry, so the latest share can look low.</p>${table}`;
}
// How badly people were hurt is only split this way for a whole borough.
const roadTable = ({ hurtWho, hurtBadlyWho: badly }) =>
  grid(
    ["Who was hurt", "People", ...(badly ? ["Killed or seriously hurt"] : [])],
    hurtWho.map((n, i) => [ROAD_USERS[i], number(n), ...(badly ? [number(badly[i])] : [])]).filter((_, i) => hurtWho[i]),
  );
const marketName = (j) => `${esc(facts.markets[j].n)}, ${esc(facts.markets[j].at)}`;
const marketTable = (list, from) =>
  grid(
    ["Supermarket", from],
    list.map(([j, metres]) => [marketName(j), distance(metres)]),
  );
const serviceName = (kind, j) => {
  const { n, at } = facts.services[kind][j];
  if (kind === "rail") return esc(n);
  return kind === "bank" ? `${esc(n)}, near ${spaced(at)}` : `${esc(n)}, ${spaced(at)}`;
};
const serviceTable = (kind, list, from) =>
  grid(
    [SERVICE_WORDS[kind][0], from],
    list.map(([j, metres]) => {
      const notes = facts.services[kind][j].notes;
      const extra = notes?.length ? `<small>${notes.map(esc).join(" · ")}</small>` : "";
      return [serviceName(kind, j) + extra, distance(metres)];
    }),
  );
const SERVICE_WORDS = {
  bank: ["Bank or building society", "bank or building society"],
  post: ["Post Office", "Post Office"],
  pharmacy: ["Pharmacy", "pharmacy"],
  primary: ["State primary school", "state primary school"],
  secondary: ["State secondary school", "state secondary school"],
  rail: ["Train station", "train station"],
  library: ["Library", "council library"],
};
const bettingTable = (shops) =>
  grid(
    ["", "Address"],
    shops.map(([name, address]) => [esc(name), esc(address)]),
  );
const stopTable = ({ stopResults, stopCount }) =>
  grid(
    ["How searches ended", "Searches", "Share"],
    stopResults.map(([name, n]) => [name, number(n), bar((n / stopCount) * 65, BLUE, whole(Math.round((100 * n) / stopCount)))]),
  );
const claimTable = ({ claims, claimants }) =>
  grid(
    ["", MEASURES.claims.unit],
    [
      [`Here <small>${number(claimants)} people</small>`, claims, BLUE],
      [`${borough.name} <small>${number(facts.city.claimants)} people</small>`, facts.city.claims, GREY],
      ["England", facts.city.claimsEngland, GREY],
    ].map(([name, v, fill]) => [
      name,
      Number.isFinite(v)
        ? bar((v / Math.max(claims, facts.city.claims, facts.city.claimsEngland, 0.1)) * 65, fill, show("claims", v))
        : show("claims", v),
    ]),
  );
// Figures that are only counted by ward, shown on ward and street pages.
const WARD_TABLES = {
  resale: ({ x }) => resaleTables(x),
  stops: ({ x }) => stopTable(x),
  hurt: ({ x }) => roadTable(x),
  claims: ({ x }) => claimTable(x),
  bets: ({ x }) => (x.bets ? bettingTable(x.betting) : ""),
};
const burnedTable = (burned) =>
  grid(
    ["What burned", "Deliberate fires"],
    burned.map(([name, n]) => [name, bar((n / burned[0][1]) * 70, BLUE, number(n))]),
  );
const gpTable = (list) =>
  grid(
    ["GP surgery", "Patients", "Full-time GPs", "Patients per GP"],
    list.map((s) => [
      `${esc(s.n)} <small class="postcode">${s.p}</small>`,
      number(s.patients),
      typeof s.gps === "number" ? s.gps.toFixed(1) : s.gps,
      show("gps", s.each),
    ]),
  );
// Separate historical activity from the current workforce table; load only when opened.
function gpAppointments(list, local = false) {
  if (!list.length || !list.some((s) => s.ods)) return "";
  return `<details class="more gp-appointments${local ? " gp-local" : ""}"><summary>Recorded appointments (October 2026)</summary><div class="gp-appointment-data"></div></details>`;
}

// On local pages, keep the same table and its headers, but label each cell for the narrow stacked layout.
function gpAppointmentTable(rows, local) {
  const head = [
    "GP surgery",
    "Recorded appointments",
    "Booked same day",
    "Clinically urgent: same day",
    "Non-urgent: within 7 days",
    "Non-urgent: within 14 days",
  ];
  if (!local) return grid(head, rows);
  const labels = ["Recorded appointments", "Booked same day", "Urgent: same day", ...head.slice(4)];
  return `<table class="grid gp-local-table" role="table"><thead role="rowgroup"><tr role="row">${head
    .map((name) => `<th scope="col" role="columnheader">${name}</th>`)
    .join("")}</tr></thead><tbody role="rowgroup">${rows
    .map(
      ([name, ...values]) =>
        `<tr role="row"><th scope="row" role="rowheader">${name}</th>${values
          .map(
            (value, i) =>
              `<td role="cell"><span class="gp-mobile-label" aria-hidden="true">${labels[i]}</span><span class="gp-reading">${value}</span></td>`,
          )
          .join("")}</tr>`,
    )
    .join("")}</tbody></table>`;
}

function bindGpAppointments(into, list, place) {
  const details = $(".gp-appointments", into);
  if (!details) return;
  let loaded = false;
  details.addEventListener("toggle", async () => {
    if (!details.open || loaded) return;
    const box = $(".gp-appointment-data", details);
    box.textContent = "Loading recorded appointments…";
    try {
      const data = await OL.load(place.path + "gpappointments");
      if (!details.isConnected) return;
      const total = (a) => a.reduce((n, count) => n + count, 0);
      const share = (part, all) =>
        all ? `${((100 * part) / all).toFixed(1)}% <small>(${number(part)} / ${number(all)})</small>` : "—";
      const rows = list.map((s) => {
        const a = data.practices[s.ods];
        return [
          `${esc(s.n)} <small class="postcode">${esc(s.ods || "")}</small>`,
          a ? number(total(a.all)) : "—",
          a ? share(a.all[0], total(a.all)) : "—",
          a ? share(a.urgent[0], total(a.urgent)) : "—",
          a ? share(total(a.nonurgent.slice(0, 3)), total(a.nonurgent)) : "—",
          a ? share(total(a.nonurgent.slice(0, 4)), total(a.nonurgent)) : "—",
        ];
      });
      box.innerHTML = `<p>October 2026 · time from booking to appointment, not live availability.</p><div class="wide" role="region" tabindex="0" aria-label="Recorded appointment statistics">${gpAppointmentTable(rows, details.classList.contains("gp-local"))}</div><p class="src">NHS England, Appointments in General Practice, October 2026 · <a href="${sectionUrl("sources", undefined, place)}">Sources and limits</a></p>`;
      loaded = true;
    } catch {
      box.textContent = "Recorded appointment data unavailable.";
    }
  });
}
// DfE attendance is a separate school-level cohort, matched only by the published URN.
const SCHOOL_ATTENDANCE_SOURCE =
  "https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/b01feede-e832-43ce-a806-8e70ec0a9d0a";
function schoolAttendanceText(data, urn) {
  if (!data) return "DfE persistent absence: loading…";
  const row = data.schools[urn];
  if (!row || row.enrolments === null || row.persistent === null || !row.enrolments)
    return "DfE persistent absence: no figure for this school identifier.";
  return `DfE persistent absence: ${tenth((100 * row.persistent) / row.enrolments)} (${number(row.persistent)} of ${number(row.enrolments)} enrolments)`;
}
function showSchoolAttendance(place) {
  const name = `${place.path}attendance`;
  if (OL.store[name]) return;
  function fill(data) {
    if (borough !== place) return;
    document.querySelectorAll(".school-attendance[data-urn]").forEach((el) => {
      el.textContent = data ? schoolAttendanceText(data, el.dataset.urn) : "DfE persistent absence: figures couldn’t load.";
    });
  }
  OL.load(name).then(fill, () => fill(null));
}
// Canonical report categories verified against Ofsted's live URN registry; unknown phases use its URN search.
const OFSTED_PROVIDER_TYPES = {
  Nursery: "20",
  Primary: "21",
  "Alternative provision": "22",
  Secondary: "23",
  Special: "25",
  "All-through": "28",
};
function ofstedReportUrl({ urn, k }) {
  const id = String(urn ?? "");
  if (!/^\d{6}$/.test(id)) return "https://reports.ofsted.gov.uk/";
  const type = Object.hasOwn(OFSTED_PROVIDER_TYPES, k) ? OFSTED_PROVIDER_TYPES[k] : null;
  return type ? `https://reports.ofsted.gov.uk/provider/${type}/${id}` : `https://reports.ofsted.gov.uk/search?q=${id}`;
}

// Each school's latest inspection in Ofsted's own words. The kinds of result can't be compared, so it runs from A to Z.
function ofstedSummary(o) {
  if (!o) return "No result listed";
  const overall = o.r.find(([, areas]) => areas === "overall");
  if (overall) return `${overall[0]} overall`;
  // Report cards and later legacy inspections grade individual categories, not the whole school.
  if (o.r.every(([, areas]) => areas)) {
    return `Graded areas: ${o.r.map(([grade, areas]) => `${areas.split(", ").length} ${grade.toLowerCase()}`).join(" · ")}`;
  }
  return o.r.map(([grade]) => grade).join(" · ");
}
function ofstedEntry(s) {
  const { ofsted: o } = s;
  const lines = o
    ? o.r.map(([grade, areas]) =>
        areas === "overall" ? `<b>${esc(grade)}</b> overall` : `<b>${esc(grade)}</b>${areas && `: ${esc(areas)}`}`,
      )
    : ["No result listed"];
  const result = borough.indicators?.schools[s.urn];
  if (result?.ks2 != null)
    lines.push(`Year 6 meeting the expected standard in reading, writing and maths, 2025/26: ${result.ks2}%`);
  if (result?.ks4 != null) lines.push(`Average Attainment 8 score, 2025/26 (provisional): ${result.ks4}`);
  if (result?.absence != null) lines.push(`Sessions missed, autumn and spring 2025/26: ${result.absence}%`);
  return `<li><h3><a href="${esc(ofstedReportUrl(s))}">${esc(s.n)}</a></h3>
    <p class="mute">${esc(s.k)}${o ? `, ${o.k === 2 ? "short visit" : "inspected"} ${day(o.d)}` : ""}</p>
    <p class="ofsted-result">${esc(ofstedSummary(o))}</p>
    ${o?.c ? `<p><b>${esc(o.c)}</b></p>` : ""}
    ${o && !o.same ? '<p class="mute">From before the school became an academy or changed trust</p>' : ""}
    <details class="school-details"><summary aria-label="More details for ${esc(s.n)}">More details</summary>
      ${lines.map((line) => `<p>${line}</p>`).join("")}
      <p class="school-attendance" data-urn="${esc(s.urn)}">${esc(schoolAttendanceText(OL.store[`${borough.path}attendance`], s.urn))}</p>
    </details></li>`;
}
function ofstedList(list) {
  if (list.length) showSchoolAttendance(borough);
  return `<p class="cap">Results up to ${day(facts.city.ofstedDate)}. Older and newer inspection scales differ.
    <a href="${sectionUrl("sources")}">Sources and definitions</a>.</p>
  <ul class="ofsted">${[...list]
    .sort((a, b) => a.n.localeCompare(b.n))
    .map(ofstedEntry)
    .join("")}</ul>`;
}
const ofsted = (list) =>
  list.length ? `<section><h2>Ofsted results</h2>${ofstedList(list)}</section>` : "<p>No schools are listed for this ward.</p>";

// How likely the land around an address is to flood in any year, and how many addresses that covers.
const floodTable = ({ risk }) => {
  const top = Math.max(...risk, 1);
  return grid(
    ["Chance of flooding in a year", "Addresses"],
    [
      ["High <small>1 in 30 or more</small>", BLUE],
      ["Medium <small>1 in 100 to 1 in 30</small>", BLUE],
      ["Low <small>1 in 1,000 to 1 in 100</small>", GREY],
    ].map(([name, fill], i) => [name, bar((risk[i] / top) * (innerWidth < 760 ? 45 : 70), fill, number(risk[i]))]),
  );
};
// The highest risk any address in a postcode has, in the Environment Agency's words.
const floodLevel = (risk) => ["High", "Medium", "Low"].find((_, i) => risk[i]) || "Very low";
// Average bills are published for the region and for a fixed amount of energy, so they are the same for every area.
const energyBillYear = ([year, , , provisional]) => `${year}${provisional ? " (provisional)" : ""}`;
const energyBills = () => {
  const { electricityBill, gasBill } = facts.city;
  return `<h2>Average bills in Merseyside and North Wales</h2>${grid(
    ["", "Bill for a year", "If a home used"],
    [
      ["Standard electricity", electricityBill],
      ["Gas", gasBill],
    ].map(([name, bill]) => [`${name}<small>${energyBillYear(bill)}</small>`, `<b>${money(bill[1])}</b>`, kwh(bill[2])]),
  )}<p class="cap">The government works these out for a set amount of energy, with VAT and standing charges. The electricity figure covers standard electricity, not Economy 7. Provisional figures may be revised. They aren’t what homes here paid.</p>`;
};
const FLOOD_LINK = `<a href="https://www.gov.uk/check-long-term-flood-risk">Check an address on GOV.UK</a>`;
const slowHomes = ({ online: [homes, under30, under10] }) =>
  grid(
    ["Homes that couldn’t get", `Out of ${number(homes)}`],
    [
      ["30 megabits a second", number(under30)],
      ["10 megabits a second", number(under10)],
    ],
  );
// The pupils and places of the schools that publish them.
function schoolMeals(list, wardName = "") {
  if (!list.length) return "";
  const counted = list.filter((s) => s.pupils);
  if (!counted.length) return "<p>No free school meal figures for schools in this ward.</p>";
  return `<h2>Schools with free school meal figures${wardName ? ` in ${esc(wardName)}` : ""}</h2>
    ${schoolTable(counted)}<p class="src">${source("schools")}</p>`;
}
const schoolTable = (list) =>
  grid(
    ["School", "Free school meals · Jan 2026", "Roll / places · May 2025"],
    [...list]
      .sort((a, b) => b.fsm - a.fsm)
      .map((s) => [
        `${esc(s.n)} <small>${s.k}${s.places === null ? "" : ` · Register capacity: ${number(s.places)}`}</small>`,
        `${tenth(s.fsm)} <small>${number(s.eligible)} of ${number(s.pupils)}</small>
          ${s.performance ? `<details><summary>Performance tables</summary>${tenth((100 * s.performance[0]) / s.performance[1])} · ${number(s.performance[0])} of ${number(s.performance[1])}</details>` : ""}`,
        s.capacity ? `${number(s.capacity[1])} / ${number(s.capacity[0])}` : "Not available",
      ]),
  );
