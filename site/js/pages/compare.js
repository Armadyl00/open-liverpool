/* Two streets side by side. */
// Exact postcodes stay in memory. Links only identify the surrounding areas.
let comparisonNotes = [];
function compareUrl(pair, key) {
  const q = new URLSearchParams();
  pair.forEach((s, k) => s && s.street !== s.a.n && q.set("ab"[k], s.street));
  pair.forEach((s, k) => {
    if (s?.areaOnly) q.set("area" + k, "1");
    if (s?.numberIgnored) q.set("streetOnly" + k, "1");
  });
  if (key !== "nocar") q.set("show", key);
  return `${HOME}compare/${pair.map((s) => (s ? s.a.c : "-")).join("/")}${q.size ? `?${q}` : ""}`;
}
function compare(codes, params) {
  let key = COMPARED.includes(params.get("show")) ? params.get("show") : "nocar";
  const colours = [BLUE, ORANGE];
  const pair = [0, 1].map((k) => {
    const a = areaIn(codes[k]);
    const areaOnly = params.has("area" + k);
    const known = areaOnly && comparisonNotes[k]?.a === a ? comparisonNotes[k] : null;
    return (
      a && {
        a,
        areaOnly,
        code: known?.code,
        ward: known ? known.codeWard : a.ward,
        numberIgnored: params.has("streetOnly" + k),
        street: streetIn(a, params.get("ab"[k])),
      }
    );
  });
  if (pair.some((s) => s && !s.street)) return missing();
  const duplicate =
    pair[0] &&
    pair[1] &&
    pair[0].a === pair[1].a &&
    pair[0].street === pair[1].street &&
    pair[0].areaOnly === pair[1].areaOnly &&
    pair[0].code === pair[1].code;
  if (duplicate) {
    pair[1] = null;
    comparisonNotes[1] = null;
    history.replaceState(history.state, "", compareUrl(pair, key));
  }
  const both = pair[0] && pair[1];
  const names = pair.map((s) => s && streetLabel(s, pair));
  // The address with one of the two streets changed.
  const swap = (k, s) =>
    compareUrl(
      pair.map((x, j) => (j === k ? s : x)),
      key,
    );
  const side = (s, k) =>
    `<section style="--c:${colours[k]}"><div class="slot"></div>${
      s
        ? `<h2><a href="${s.areaOnly ? areaUrl(s.a) + "?areaOnly=1" : areaUrl(s.a, s.street)}">${esc(names[k])}</a></h2><p class="mute">${esc(areaName(s.a))} · ${esc(s.ward.n)} ward, ${s.a.at.name}</p>
         ${s.numberIgnored ? "<p>Only the street matched. Try a full postcode for a more precise area.</p>" : ""}
         <div class="map" role="region" aria-label="Map of ${esc(s.street)}"></div><p class="parts" hidden></p>`
        : pair[1 - k]
          ? `<div class="empty"><p>Search for ${k ? "a second" : "the first"} street or postcode.</p></div>`
          : ""
    }</section>`;
  header("compare");
  main.innerHTML = `<div class="w compare"><h1 tabindex="-1" class="${both ? "hide" : ""}">Compare two streets in Liverpool or Sefton</h1>
    <div class="pair">${pair.map(side).join("")}</div><div class="result"></div></div>`;
  const sides = main.querySelectorAll(".pair section");
  pair.forEach((s, k) => {
    addSearch($(".slot", sides[k]), {
      wards: false,
      label: k ? "Second street or postcode" : "First street or postcode",
      value: s?.code ? spaced(s.code) : s && !s.areaOnly ? s.street : "",
      pick: (r) => {
        comparisonNotes[k] = r.code ? r : null;
        go(swap(k, { a: r.a, street: r.street || r.a.n, areaOnly: !!r.code, numberIgnored: r.numberIgnored }));
      },
    });
    if (!s) return;
    const view = {
      kind: "area",
      at: s.a.at,
      selected: [{ i: s.a.at.core.areas.indexOf(s.a), colour: colours[k] }],
      names: [s.street],
    };
    const m = addMap($(".map", sides[k]), view, { box: () => s.a.box, pad: [24, 24], max: 16 });
    addStreets(m);
    addHomes(m, s.a);
  });
  if (!pair[0] && !pair[1]) {
    const row = (areas) =>
      `<li><a href="${esc(
        compareUrl(
          areas.map((a) => ({ a, street: a.n })),
          key,
        ),
      )}">${areas.map((a) => esc(areaName(a))).join(" and ")}</a><b>${areas.map((a) => show(key, get(a, key))).join(" and ")}</b></li>`;
    $(".result").innerHTML =
      `<section class="lists start"><div><h2>Neighbouring areas in ${borough.name} that differ most: ${topicName(key).toLowerCase()}</h2>
      <ol>${divides(key).map(row).join("")}</ol></div></section>`;
  }
  if (duplicate) {
    $(".result").innerHTML =
      '<p role="status">You selected the same place twice. Choose another street, postcode or section.</p>';
    const first = pair[0];
    if (!first.areaOnly) showParts($(".parts", sides[0]), first.a, first.street, (a) => swap(1, { a, street: first.street }));
  }
  if (!both) return "Compare | Open Liverpool";

  const option = (k) => `<option value="${k}"${k === key ? " selected" : ""}>${MEASURES[k].name}</option>`;
  $(".result").innerHTML = `${
    pair[0].a === pair[1].a ? `<p class="lead">These places are in the same small area, so their figures are the same.</p>` : ""
  }<div class="show"><label for="show" class="hide">Figure to compare</label> <select id="show">${COMPARED.map(option).join("")}</select></div>
    <div class="pair charts" aria-live="polite"></div>
    <section><h2>How they differ</h2>${differences(pair, colours)}
      <p class="cap">Census 2021, except fuel poverty (2024), deprivation (2025), sold prices (${WHEN.sales}), recorded crime (${WHEN.crimes}), crime outcomes (${WHEN.outcomes}), council tax, supermarkets, takeaways, building dates, broadband and flood risk (2026).</p>
      <p class="actions"><button class="btn plain copy">Copy link</button></p></section>`;
  copyButton($(".copy"));
  shorten($(".diff"));
  const chart = ({ a }, k) =>
    !PICTURED.includes(key)
      ? `<div class="chart"><p>${MEASURES[key].unit}</p>${bar((get(a, key) / Math.max(...pair.map((s) => get(s.a, key) || 0), 0.1)) * 80, colours[k], show(key, get(a, key)))}</div>`
      : key === "decile"
        ? `<div class="chart"><p><b>Group ${get(a, key)} of 10</b> in 2025</p>${tenBoxes(get(a, key))}${ends("Most deprived", "Least deprived")}</div>`
        : terrace(
            get(a, key),
            25,
            `<b>${inHundred(get(a, key), true)}</b> homes ${MEASURES[key].house} in ${MEASURES[key].year}`,
          );
  function fill() {
    $(".charts").innerHTML = pair
      .map((s, k) => `<div><h3 style="color:${colours[k]}">${esc(names[k])}</h3>${chart(s, k)}</div>`)
      .join("");
    history.replaceState(history.state, "", compareUrl(pair, key));
    pair.forEach(
      (s, k) => !s.areaOnly && showParts($(".parts", sides[k]), s.a, s.street, (x) => swap(k, { a: x, street: s.street })),
    );
  }
  $("#show").addEventListener("change", (e) => {
    key = e.target.value;
    fill();
  });
  fill();
  return `${pair[0].street} and ${pair[1].street} | Open Liverpool`;
}

// Two parts of one long street need telling apart.
const streetLabel = ({ a, street, code, areaOnly }, pair) =>
  code
    ? spaced(code)
    : areaOnly
      ? areaName(a)
      : pair[0]?.street === pair[1]?.street && pair[0].a !== pair[1].a
        ? `${street}, ${areaName(a)}`
        : `${street} area`;

// The table of figures for both streets, biggest difference first, each with the gap in words.
function differences(pair, colours) {
  const name = (k) => `<b style="color:${colours[k]}">${esc(streetLabel(pair[k], pair))}</b>`;
  const points = (gap) => (Math.abs(gap) >= 2 ? `${Math.round(Math.abs(gap))} points higher in` : "");
  // The widest bar on each row, and how to describe a gap. A small gap gets no words.
  const ROWS = {
    tax: [null, (gap) => (Math.abs(gap) >= 25 ? `${money(Math.abs(gap))} higher in` : "")],
    btl: [100, points],
    crimes: [null, (gap) => (gap ? `${number(Math.abs(gap))} more in` : "")],
    crime: [100, points],
    ...Object.fromEntries(OUT_OF_100.map((k) => [k, [100, points]])),
    market: [null, (gap) => (Math.abs(gap) >= 50 ? `${distance(Math.abs(gap))} further in` : "")],
    take: [null, (gap) => (gap ? `${Math.abs(gap)} more in` : "")],
    ...Object.fromEntries(HOMES.map((k) => [k, [100, points]])),
    decile: [],
    price: [null, (gap) => (Math.abs(gap) >= 5000 ? `${pounds(Math.abs(gap))} higher in` : "")],
    old: [100, points],
    giga: [100, points],
    flood: [null, (gap) => (gap ? `${number(Math.abs(gap))} more in` : "")],
  };
  const row = ([key, [widest, words]]) => {
    let v = pair.map(({ a }) => get(a, key));
    if (v.includes(null)) return "";
    // Rounded first, so the gap matches the figures shown.
    if (key === "price") v = v.map((x) => Math.round(x / 1000) * 1000);
    if (HOMES.includes(key)) v = v.map((x) => (x < 10 ? x : Math.round(x)));
    const heading = `<th scope="row">${MEASURES[key].name}</th>`;
    if (key === "decile") {
      const groups = v.map((d, k) => `${name(k)} ${depth(d).toLowerCase()}`).join(", ");
      const answer = v[0] === v[1] ? "About the same" : `${name(v[0] < v[1] ? 0 : 1)} is more deprived`;
      return `<tr>${heading}<td>${groups} in England</td><td>${answer}</td></tr>`;
    }
    const top = widest || Math.max(...v, 0.1);
    const gap = Math.round((v[0] - v[1]) * 10) / 10;
    const said = words(gap);
    return `<tr>${heading}<td>${v.map((x, k) => bar((x / top) * 84, colours[k], show(key, x))).join("")}</td>
      <td>${said ? `${said} ${name(gap > 0 ? 0 : 1)}` : "About the same"}</td></tr>`;
  };
  // Gaps are in different units, so each is measured against how much that figure varies across the city.
  const size = ([key]) => {
    const values = core.areas.map((a) => get(a, key)).filter((v) => v !== null);
    const middle = sum(values) / values.length;
    const spread = Math.sqrt(sum(values.map((v) => (v - middle) ** 2)) / values.length);
    return Math.abs(get(pair[0].a, key) - get(pair[1].a, key)) / spread;
  };
  const rows = Object.entries(ROWS).sort((a, b) => size(b) - size(a));
  return `<table class="diff"><tbody>${rows.map(row).join("")}</tbody></table>`;
}
