/* The front page: find a street, pick a ward on the map, or choose a topic. */
// The one figure beside each topic, with what it counts. Counts over a period say how long it was.
const ANSWERS = {
  claims: () => `${cityGet("claims").toFixed(1)} <small>per 100 residents aged 16–64</small>`,
  decile: () => `${mostDeprived()} <small>of ${core.areas.length} areas very high</small>`,
  crimes: () => `${number(facts.city.crimes)} <small>a year</small>`,
  crimeRate: () => `${show("crimeRate", cityGet("crimeRate"))} <small>a year</small>`,
  stops: () => `${number(facts.city.stopCount)} <small>a year</small>`,
  fires: () => `${number(facts.city.fires)} <small>in 3 years</small>`,
  hurt: () => `${number(facts.city.hurt)} <small>in 3 years</small>`,
  stations: () => facts.stations.length,
  ofsted: () => `${cityGet("ofsted")} <small>schools</small>`,
  flood: () => `${number(facts.city.flood)} <small>addresses</small>`,
  sewage: () => `${sum(overflows().map(([, n]) => n))} <small>in 2025</small>`,
};
// What each percentage is a share of.
const OF = {
  older: "of people",
  young: "of people",
  alone: "of homes",
  shared: "of homes",
  fuel: "of homes",
  old: "of homes",
  giga: "of homes",
  btl: "of sales",
  crime: "of crimes",
  schools: "of pupils",
  resale: "typically",
  electricity: "typically",
  gas: "typically",
  market: "typically",
  post: "typically",
  pharmacy: "typically",
  library: "typically",
  rail: "typically",
};
const answer = (key) => (ANSWERS[key] ? ANSWERS[key]() : show(key, cityGet(key)) + (OF[key] ? ` <small>${OF[key]}</small>` : ""));
// Links to the same page for each borough.
const boroughs = () =>
  `<p class="boroughs">${EVERYWHERE.map(
    (place) => `<a href="${homeOf(place)}"${place === borough ? ' aria-current="true"' : ""}>${place.name}</a>`,
  ).join("")}</p>`;
function front() {
  const shortNames = { claims: "Unemployment benefit claimants", btl: "Buy-to-let, firms &amp; repos" };
  const topics = ([name, keys]) =>
    `<section><h3>${name}</h3><ul>${keys
      .map(
        (k) =>
          `<li><a href="${topicUrl(k)}"><span${shortNames[k] ? ` title="${esc(topicName(k))}"` : ""}>${shortNames[k] || topicName(k)}</span> <b>${answer(k)}</b></a></li>` +
          (k === "take"
            ? `<li><a href="${foodUrl()}"><span>Food hygiene ratings</span> <b>${number(facts.city.foodBusinesses)} <small>businesses</small></b></a></li>`
            : ""),
      )
      .join("")}</ul>${name === "Local" ? flyTippingDetails() : ""}${name === "People" ? winterFuelDetails() : ""}</section>`;
  header("front");
  main.innerHTML = `<div class="front"><div class="ask">${boroughs()}<h1 tabindex="-1">Look up a street in Liverpool or Sefton</h1>
      <p class="lead">Find sold prices and food hygiene ratings on your street. Explore crime, housing, schools and the people who live in the surrounding area.</p>
      <div class="slot"></div>
      <p class="try">Try ${borough.tries.map((s) => `<button>${s}</button>`).join(" ")}</p><p class="try"><a href="${topicUrl("price")}&amp;find=1">Find neighbourhoods</a> <a href="${sectionUrl("census")}">Compare boroughs and wards</a></p></div>
    <div class="map" role="region" aria-label="Map of ${borough.name}’s wards. You can also find a ward with the search box."></div></div>
    <div class="w across"><h2>Or see all of ${borough.name} by topic</h2><div class="index">${GROUPS.map(topics).join("")}</div>
      <h2>Or choose an area of ${borough.name}</h2><ul class="everywhere">${everywhere()}</ul></div>`;
  addSearch($(".front .slot"), { pick: openResult });
  bindFlyTipping($(".fly-tipping"), borough);
  bindWinterFuel($(".winter-fuel"), borough);
  main.querySelectorAll(".try button").forEach((b) =>
    b.addEventListener("click", async () => {
      const mine = turn;
      await loadSearch().catch(() => {});
      const found = index && find(b.textContent).list?.find((r) => r.street === b.textContent);
      if (mine === turn && found) openResult(found);
    }),
  );
  const view = { kind: "city", fine: false, colour: () => "#a9cad0" };
  const m = addMap($(".front .map"), view, { box: () => core.box, pad: [20, 20] });
  m.map.on("zoomend", () => {
    if (m.map.getZoom() >= OL.STREETS_FROM) addStreets(m);
  });
  pickable(
    m,
    () => core.wards,
    (w) => go(wardUrl(w)),
  );
  const covers = borough === PLACES.liverpool ? "Liverpool and Sefton" : borough.name;
  return `House prices, crime and food ratings in ${covers} | Open Liverpool`; // the same as in pages.py
}

// Every ward, and the everyday names that cover several, from A to Z.
function everywhere() {
  const places = [...about.names.map((name) => [name.n, nameUrl(name)]), ...core.wards.map((w) => [w.n, wardUrl(w)])];
  return places
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([name, url]) => `<li><a href="${url}">${esc(name)}</a></li>`)
    .join("");
}

// Borough-only data: no area-level colouring or street-level estimates.
function flyTippingDetails() {
  return `<details class="more fly-tipping"><summary>Fly-tipping recorded by council</summary><p class="cap">Borough-wide figures</p><div class="wide"></div></details>`;
}
function bindFlyTipping(details, place) {
  details.addEventListener("toggle", () => {
    if (!details.open || details.dataset.loaded) return;
    details.dataset.loaded = "1";
    const target = $(".wide", details);
    target.textContent = "Loading figures…";
    OL.load("fly-tipping").then(
      ({ boroughs, years, source }) => {
        if (!target.isConnected) return;
        const rows = boroughs[place.name];
        target.innerHTML = rows
          ? `<p>All of ${esc(place.name)} · financial years (April–March)</p>${grid(
              ["Year", "Recorded incidents", "Per 1,000 people"],
              rows.map(([count, , rate], i) => [years[i].replace("-", "/"), number(count), (rate / 10).toFixed(1)]),
            )}<p class="src"><a href="${esc(source.url)}">Defra · ${day(source.publicationDate)}</a>. <a href="${sectionUrl("sources", "", place)}">Sources and definitions</a></p>`
          : "<p>Figures unavailable.</p>";
      },
      () => {
        if (!target.isConnected) return;
        delete details.dataset.loaded;
        target.textContent = "Figures unavailable. Close and reopen to retry.";
      },
    );
  });
}

// Borough-only seasonal benefit statistics, not a measure of household fuel poverty.
function winterFuelDetails() {
  return '<details class="more winter-fuel"><summary>Winter Fuel Payments</summary><p class="cap">Borough-wide figures</p><div class="wide"></div></details>';
}

function bindWinterFuel(details, place) {
  details.addEventListener("toggle", () => {
    if (!details.open || details.dataset.loaded) return;
    details.dataset.loaded = "1";
    const target = $(".wide", details);
    target.textContent = "Loading figures…";
    OL.load("winter-fuel").then(
      ({ boroughs, winters, latestWinter, amounts, sources, publicationUrl, eligibilityUrl }) => {
        if (!target.isConnected) return;
        const values = boroughs[place.name];
        if (!values) {
          target.textContent = "Figures unavailable.";
          return;
        }
        const year = (winter) => winter.replace("-", "/");
        const latest = winters.indexOf(latestWinter);
        const release = sources.find((s) => s.winter === latestWinter);
        target.innerHTML = `<p>All of ${esc(place.name)} · winter ${esc(year(latestWinter))}</p>
          <p><strong>${number(values.recipients[latest])}</strong> people received a payment.</p>
          <p><strong>${number(values.beneficiaries[latest])}</strong> beneficiaries, including recipients and their eligible partners.</p>
          ${grid(
            ["Winter", "Recipients"],
            winters.map((winter, i) => [esc(year(winter)), number(values.recipients[i])]),
          )}
          <p class="cap">Eligibility narrowed in 2024/25 and widened in 2025/26. The figures show payments made before any tax recovery, not the number of people in fuel poverty.</p>
          <details class="more"><summary>Payments by amount, ${esc(year(latestWinter))}</summary>
            ${grid(
              ["Payment", "Recipients"],
              amounts.map((amount, i) => [money(amount), number(values.latestPaymentCounts[i])]),
            )}
            <p class="cap">Published amount categories may not add to the published total.</p></details>
          <p class="src"><a href="${esc(publicationUrl)}">DWP · ${day(release.publication)}</a>. <a href="${sectionUrl("sources", "", place)}">Sources and definitions</a>.</p>
          <p><a href="${esc(eligibilityUrl)}" referrerpolicy="no-referrer">Check Winter Fuel Payment eligibility</a></p>`;
      },
      () => {
        if (!target.isConnected) return;
        delete details.dataset.loaded;
        target.textContent = "Figures unavailable. Close and reopen to retry.";
      },
    );
  });
}
