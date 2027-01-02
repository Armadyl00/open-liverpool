/* Loads the data and shows the page named in the address. */
let maps = [];
let turn = 0; // counts page changes, so late answers for an old page can be dropped

// ---------- parts used by several pages ----------
function header(on, value) {
  const link = (name, text) => `<a href="${sectionUrl(name)}"${on === name ? ' aria-current="page"' : ""}>${text}</a>`;
  $("#top").innerHTML = `<a class="logo" href="${HOME}" aria-label="Open Liverpool">${LOGO}<span>Open<br>Liverpool</span></a>
    <div class="slot"></div><nav>${link("compare", "Compare")}${link("sources", "Sources")}<button type="button" class="saved-open" aria-label="Saved places">Saved</button></nav>`;
  $(".saved-open").addEventListener("click", openSavedPlaces);
  if (value !== undefined) addSearch($("#top .slot"), { pick: openResult, value });
}
function addMap(el, view, options) {
  view.at ||= borough;
  const m = OL.create(el, view, options);
  maps.push(m);
  return m;
}
const redrawAfter = (m, loading) =>
  loading.then(
    () => m.layer.redraw(),
    () => {}, // the map still works without this layer
  );
const addStreets = (m) => redrawAfter(m, OL.load(`${m.layer.view.at.path}streets`));
const addHomes = (m, a) => redrawAfter(m, OL.load(a.c, "homes/"));
// Lets people click a shape on the map, and names the one under the mouse.
function pickable(m, choices, open, label = (c) => esc(c.n)) {
  let outline = null,
    last = null;
  const hit = (e) => {
    const [x, y] = OL.toLocal(e.latlng);
    return choices().find((c) => OL.contains(c, x, y));
  };
  m.map.on("click", (e) => {
    const c = hit(e);
    if (c) open(c, e);
  });
  if (L.Browser.mobile) return;
  m.map.on("mousemove", (e) => {
    const c = hit(e);
    if (c === last) return;
    last = c;
    if (outline) outline.remove();
    outline = null;
    m.map.getContainer().style.cursor = c ? "pointer" : "";
    if (c)
      outline = L.polygon(
        c.rings.map((r) => r.map(([x, y]) => OL.toLatLng(x, y))),
        { color: "#22282c", weight: 2, fill: false, interactive: false, renderer: (m.svg = m.svg || L.svg()) },
      )
        .addTo(m.map)
        .bindTooltip(label(c), { permanent: true, direction: "top", className: "tip", opacity: 1 })
        .openTooltip(e.latlng);
  });
  m.map.on("mouseout", () => {
    if (outline) outline.remove();
    outline = last = null;
  });
}
// Links to the other areas a long street runs through.
function showParts(el, a, street, section, url) {
  const mine = turn;
  const fill = () => {
    const found = streetGroup(a, street, section);
    if (mine !== turn || !found || found.areas.length < 2) return;
    const links = found.areas
      .filter((x) => x !== a)
      .map((x) => `<a href="${esc(url(x, found.section))}">by ${x.n === street ? "its main stretch" : esc(x.n)}</a>`);
    el.innerHTML = `More of ${esc(street)}: ${links.join(", ")}`;
    el.hidden = false;
  };
  loadStreets(a.at).then(fill, () => {});
}
// Every street that runs through this area.
function showStreets(el, a) {
  const mine = turn;
  const fill = () => {
    const found = a.at.streets.filter((s) => s.areas.includes(a));
    if (mine !== turn || !found.length) return;
    const groups = new Map();
    for (const s of found) {
      const identity = `${s.n}\0${s.section || ""}`;
      if (!groups.has(identity)) groups.set(identity, []);
      groups.get(identity).push(s);
    }
    const counts = new Map();
    for (const [s] of groups.values()) counts.set(s.n, (counts.get(s.n) || 0) + 1);
    const links = [...groups.values()].map((group) => {
      const [s] = group;
      const other = s.areas.filter((x) => x !== a).map(areaName);
      const label = counts.get(s.n) > 1 ? ` · ${other.length ? "Also covers " + other.join(", ") : "This area only"}` : "";
      const shared = group.length > 1 ? ` (${group.length} published sections share these areas)` : "";
      return `<li><a href="${esc(streetUrl(a, s.n, s.section))}">${esc(s.n + label + shared)}</a></li>`;
    });
    el.innerHTML = `<summary>${found.length === 1 ? "The street" : `The ${found.length} streets`} these figures cover</summary><ul>${links.join("")}</ul>`;
    el.hidden = false;
  };
  loadStreets(a.at).then(fill, () => {});
}
// A small outline of the borough with a dot on this area.
function locator(svg, a) {
  const [left, top, right, bottom] = core.box;
  const scale = 96 / (bottom - top);
  const x = (v) => ((v - left) * scale + 2).toFixed(1);
  const y = (v) => ((v - top) * scale + 2).toFixed(1);
  const outline = core.wards
    .flatMap((w) => w.rings)
    .map((ring) => `M${ring.map((p) => `${x(p[0])} ${y(p[1])}`).join("L")}Z`)
    .join("");
  svg.setAttribute("viewBox", `0 0 ${(right - left) * scale + 4} 100`);
  svg.innerHTML = `<path d="${outline}" fill="#d5dbd9" stroke="#d5dbd9" stroke-width=".6"/>
    <circle cx="${x((a.box[0] + a.box[2]) / 2)}" cy="${y((a.box[1] + a.box[3]) / 2)}" r="4.500" fill="${BLUE}" stroke="#fff" stroke-width="1.500"/>`;
}
function copyButton(b) {
  b.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      b.textContent = "Link copied";
    } catch {
      prompt("Copy this link", location.href);
    }
    setTimeout(() => (b.textContent = "Copy link"), 2500);
  });
}
function missing() {
  header("missing", "");
  main.innerHTML = `<div class="w text"><h1 tabindex="-1">We can’t find that page</h1>
    <p>The link may be incomplete. Search for a street above, or <a href="${HOME}">start from the map</a>.</p></div>`;
  return "Not found | Open Liverpool";
}

// ---------- start ----------
const isHere = (url) => new URL(url, location.href).href === location.href;
function go(url, state = null) {
  if (isHere(url) && !state) {
    history.replaceState(null, "", location.href);
    return route();
  }
  if (!ROOT && !state) return (location.hash = url);
  // Two postcodes can resolve to the same area URL but be distinct comparisons.
  history.pushState(state, "", url);
  route();
}
// The part of the address that names the page: the path, or what follows the # when there is only one page.
function address() {
  if (!ROOT || location.hash.startsWith("#/")) return location.hash.replace(/^#\/?/, "");
  return location.pathname.replace(/\/index\.html$/, "/").slice(ROOT.length) + location.search;
}
// Pages used to live after the # on the web too. Swap such a link for the page's own address.
function modernise(page, codes, query) {
  if (!ROOT || !location.hash.startsWith("#/")) return;
  const list = { area: core?.areas, ward: core?.wards, place: about?.names }[page];
  const found = list?.find((x) => x.c === codes[0] || slug(x.n) === codes[0]);
  let url;
  if (found) url = pageUrl(page, found);
  else if (!page) url = HOME;
  else if (page === "compare") {
    url = sectionUrl(page);
    if (codes.length) query = `areas=${codes.join(",")}${query ? `&${query}` : ""}`;
  } else if (page === "contact") url = sectionUrl(page, "", PLACES.liverpool);
  else if (page === "food" || page === "sources" || page === "census") url = sectionUrl(page);
  else return;
  history.replaceState(history.state, "", url + (query ? `?${query}` : ""));
}
const byCode = (list, name) => (list.find((x) => slug(x.n) === name) || { c: name }).c;

// Each page in the history remembers how far down it was, so Back returns to the same place.
history.scrollRestoration = "manual";
let scrolled;
addEventListener("scroll", () => {
  clearTimeout(scrolled);
  const page = location.href;
  scrolled = setTimeout(() => {
    const y = Math.round(scrollY);
    // Safari can already be going back by now, and would save this page's place as the other one's.
    if (location.href === page && y !== (history.state?.y || 0)) history.replaceState({ ...history.state, y }, "", page);
  }, 150);
});

// Loads a borough's main data the first time it is needed.
async function ready(place) {
  if (place.core) return;
  const [core, facts, about, indicators] = await Promise.all([
    ...["core", "facts", "about"].map((name) => OL.load(place.path + name)),
    OL.load(place.path + "indicators").catch(() => null),
  ]);
  if (place.core) return; // two pages asked for it at once
  const valid = (rows, code) =>
    Array.isArray(rows) &&
    rows.length > 0 &&
    rows.every((row) => code.test(row.c)) &&
    new Set(rows.map((row) => row.c)).size === rows.length;
  const aligned = (rows, extras) =>
    Array.isArray(extras) && rows.length === extras.length && extras.every((row) => row && typeof row === "object");
  if (
    !valid(core.areas, /^E010\d{5}$/) ||
    !valid(core.wards, /^E050\d{5}$/) ||
    !aligned(core.areas, facts.areas) ||
    !aligned(core.wards, facts.wards) ||
    !aligned(core.wards, about.wards) ||
    core.areas.some((a) => !Number.isInteger(a.w) || !core.wards[a.w])
  ) {
    throw new Error("Data tables do not match the geography.");
  }
  core.areas.forEach((a, i) => Object.assign(a, { x: facts.areas[i], ward: core.wards[a.w], at: place }));
  core.wards.forEach((w, i) => Object.assign(w, { x: facts.wards[i], about: about.wards[i], at: place }));
  about.names.forEach((name) => Object.assign(name, { c: slug(name.n), at: place }));
  [...core.areas, ...core.wards].forEach(OL.prepare);
  core.box = OL.bounds(core.wards.flatMap((w) => w.rings));
  Object.assign(place, { core, facts, about, indicators });
}
// Makes this borough the one every figure, average and link is about.
function use(place) {
  borough = place;
  ({ core, facts, about } = place);
  HOME = homeOf(place);
  $("footer a").href = sectionUrl("sources");
}
// The ward of a postcode someone searched for. It stays in this tab's history, never in the address, so a refresh keeps it.
const wardKept = (a, code) => a.at.core.wards.find((w) => w.c === code) || a.ward;
const areaIn = (code) => EVERYWHERE.flatMap((place) => place.core?.areas || []).find((a) => a.c === code);

let started = false;
async function route() {
  if (started && location.hash === "#main") return;
  $("dialog.saved-places")?.close();
  const mine = ++turn;
  // A new route may wait for an uncached postcode. The old comparison controls
  // would still act on the previous pair and could discard the new selection.
  if ($(".compare", main))
    main.innerHTML =
      '<div class="w"><h1 tabindex="-1">Compare two streets in Liverpool or Sefton</h1><p role="status">Loading comparison…</p></div>';
  const [path, query] = address().split("?");
  const parts = path.split("/").filter(Boolean);
  const place = parts[0] === "sefton" ? PLACES.sefton : PLACES.liverpool;
  if (place.path) parts.shift();
  let [page = "", ...codes] = parts;
  if (page === "compare" && new URLSearchParams(query).get("view") === "census") page = "census";
  if (page === "compare" && !codes.length) codes = (new URLSearchParams(query).get("areas") || "").split(",").filter(Boolean);
  try {
    // Contact must still work when the data fails to load.
    if (page !== "contact") await ready(place);
    // Two compared streets can be in different boroughs.
    if (page === "census" || (page === "compare" && codes.some((c) => c !== "-" && !areaIn(c))))
      await Promise.all(EVERYWHERE.map(ready));
  } catch (e) {
    if (mine === turn) failed(e);
    return;
  }
  if (mine !== turn) return;
  try {
    use(place);
    modernise(page, codes, query);
    draw(page, codes, query);
  } catch (e) {
    if (mine === turn) failed(e);
  }
}
// The same private search result can be restored by Back/Forward before its
// first distance lookup has finished. Wait for that lookup rather than treating
// the initially empty nearest-place object as completed data.
const pendingNearest = new WeakMap();
function waitForNearest(n) {
  if (!pendingNearest.has(n))
    pendingNearest.set(
      n,
      findNearest(n).finally(() => pendingNearest.delete(n)),
    );
  return pendingNearest.get(n);
}
function draw(page, codes, query) {
  maps.forEach((m) => m.map.remove());
  maps = [];
  const params = new URLSearchParams(query || "");
  // Older resale links had no period and always described the longest comparison.
  const period = params.get("period");
  resaleSpan = params.get("show") === "resale" ? (Object.hasOwn(RESALES, period) ? period : "whole") : "decade";
  // Only links with a custom street label need the search index before rendering.
  if (!index && ((page === "area" && params.has("street")) || (page === "compare" && (params.has("a") || params.has("b"))))) {
    const current = turn;
    loadSearch().then(
      () => {
        if (turn === current) route();
      },
      () => {
        if (turn !== current) return;
        header("missing", "");
        main.innerHTML =
          '<div class="w text"><h1 tabindex="-1">Street names couldn’t load</h1><p>Check your connection and reload the page.</p></div>';
      },
    );
    return;
  }
  // Restore the history entry's private comparison choices before measuring distances.
  if (page === "compare") restoreComparison();
  // A postcode has its own distances to supermarkets and other services, so work them out before showing the page.
  const near = (page === "area" ? [note] : page === "compare" ? comparisonNotes : []).filter(
    (n) => n?.code && (!n.near || pendingNearest.has(n)),
  );
  if (near.length) {
    const current = turn;
    Promise.all(near.map(waitForNearest)).then(
      () => turn === current && route(),
      (e) => turn === current && failed(e),
    );
    return;
  }
  const pages = {
    "": () => (params.has("show") ? home(params) : front()),
    area: () => area(byCode(core.areas, codes[0]), params),
    ward: () => ward(byCode(core.wards, codes[0]), params),
    place: () => sharedName(codes[0]),
    compare: () => compare(codes, params),
    census: () => compareCensus(params),
    food: () => food(params),
    sources,
    contact: () => {
      header("contact");
      main.replaceChildren($("#contact-content").content.cloneNode(true));
      return "Contact Open Liverpool";
    },
  };
  document.title = (Object.hasOwn(pages, page) ? pages[page] : missing)();
  clearTimeout(scrolled);
  scrollTo(0, history.state?.y || 0);
  if (started) $("h1", main).focus({ preventScroll: true });
  started = true;
  OL.releaseReady();
}
const releaseLink = document.querySelector("#release-status a");
if (releaseLink)
  releaseLink.addEventListener("click", (e) => {
    e.preventDefault();
    location.reload();
  });
$("#contact-link").href = sectionUrl("contact", "", PLACES.liverpool);
// A hash-mode comparison can have two history entries with exactly the same URL.
// Popstate covers those entries; avoid drawing twice when a hash also changes.
let poppedUrl;
addEventListener("popstate", () => {
  poppedUrl = location.href;
  route();
});
if (!ROOT)
  addEventListener("hashchange", (event) => {
    const alreadyRouted = poppedUrl === event.newURL;
    poppedUrl = null;
    if (!alreadyRouted) route();
  });
// Do not replace the current route with #main when skipping navigation on a keyboard.
$(".skip").addEventListener("click", (e) => {
  e.preventDefault();
  main.focus();
  main.scrollIntoView();
});
// Links between pages change the page in place instead of loading it all again.
if (ROOT)
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[href]");
    if (!a || a.target || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (a.origin !== location.origin || a.hash === "#main") return;
    const path = a.pathname.startsWith(ROOT) ? a.pathname.slice(ROOT.length) : null;
    if (path === null || !/^(contact\/$|(sefton\/)?((area|ward|place)\/|(compare|census|food|sources)\/$|$))/.test(path)) return;
    e.preventDefault();
    go(a.href);
  });

// Redraw the page when the window crosses one of the layout widths.
const layout = () => [innerWidth < 760, innerWidth <= 1000].join();
let drawn = layout();
let timer;
addEventListener("resize", () => {
  clearTimeout(timer);
  timer = setTimeout(() => {
    if (layout() !== drawn) route();
    drawn = layout();
  }, 200);
});

function failed(e) {
  console.error(e);
  main.innerHTML = `<p role="alert" class="w pad">The data couldn’t load. Check your connection and <button class="btn plain">Reload the page</button>.</p>`;
  $("button", main).onclick = () => location.reload();
}
async function start() {
  OL.releaseStarting();
  // Map labels are drawn on a canvas, so wait a moment for the font.
  const wait = new Promise((done) => setTimeout(done, 1500));
  await Promise.race([document.fonts.load("600 16px Cabin"), wait]).catch(() => {});
  await route();
}
start().catch(failed);
