/* Two streets side by side. */
function compareUrl(pair, key) {
  const q = new URLSearchParams();
  pair.forEach((s, k) => s && s.street !== s.a.n && q.set("ab"[k], s.street));
  if (key !== "nocar") q.set("show", key);
  return `${HOME}compare/${pair.map((s) => (s ? s.a.c : "-")).join("/")}${q.size ? `?${q}` : ""}`;
}
function compare(codes, params) {
  let key = COMPARED.includes(params.get("show")) ? params.get("show") : "nocar";
  const colours = [BLUE, ORANGE];
  const pair = [0, 1].map((k) => {
    const a = core.areas.find((x) => x.c === codes[k]);
    return a && { a, street: (params.get("ab"[k]) || a.n).slice(0, 60) };
  });
  const both = pair[0] && pair[1];
  // The address with one of the two streets changed.
  const swap = (k, s) =>
    compareUrl(
      pair.map((x, j) => (j === k ? s : x)),
      key,
    );
  const side = (s, k) =>
    `<section style="--c:${colours[k]}"><div class="slot"></div>${
      s
        ? `<h2><a href="${areaUrl(s.a, s.street)}">${esc(s.street)} area</a></h2><p class="mute">${esc(wardOf(s.a).n)}, ${s.a.pc}</p>
         <div class="map" role="region" aria-label="Map of ${esc(s.street)}"></div><p class="parts" hidden></p>`
        : pair[1 - k]
          ? `<div class="empty"><p>Search for ${k ? "a second" : "the first"} street.</p></div>`
          : ""
    }</section>`;
  header("compare");
  main.innerHTML = `<div class="w compare"><h1 tabindex="-1" class="${both ? "hide" : ""}">Compare two Liverpool streets</h1>
    <div class="pair">${pair.map(side).join("")}</div><div class="result"></div></div>`;
  const sides = main.querySelectorAll(".pair section");
  pair.forEach((s, k) => {
    addSearch($(".slot", sides[k]), {
      wards: false,
      label: k ? "Second street or postcode" : "First street or postcode",
      value: s ? s.street : "",
      pick: (r) => go(swap(k, { a: core.areas[r.i], street: r.street || core.areas[r.i].n })),
    });
    if (!s) return;
    const view = { kind: "area", selected: [{ i: core.areas.indexOf(s.a), colour: colours[k] }], names: [s.street] };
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
      `<section class="lists start"><div><h2>Neighbouring areas that differ most: ${topicName(key).toLowerCase()}</h2>
      <ol>${divides(key).map(row).join("")}</ol></div></section>`;
  }
  if (!both) return "Compare | Open Liverpool";

  const option = (k) => `<option value="${k}"${k === key ? " selected" : ""}>${MEASURES[k].name}</option>`;
  $(".result").innerHTML = `${
    pair[0].a === pair[1].a
      ? `<p class="lead">These two streets are in the same small area, so their figures are the same.</p>`
      : ""
  }<div class="show"><label for="show" class="hide">Houses</label> <select id="show">${COMPARED.map(option).join("")}</select></div>
    <div class="pair charts" aria-live="polite"></div>
    <section><h2>How they differ</h2>${differences(pair, colours)}
      <p class="cap">Census 2021, except fuel poverty (2024), deprivation (2025), sold prices (October 2023 to September 2026), crime (May 2025 to April 2026), council tax, takeaways and building dates (2026).</p>
      <p class="actions"><button class="btn plain copy">Copy link</button></p></section>`;
  copyButton($(".copy"));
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
    $(".charts").innerHTML = pair.map(chart).join("");
    history.replaceState(null, "", compareUrl(pair, key));
    pair.forEach((s, k) => showParts($(".parts", sides[k]), s.a, s.street, (x) => swap(k, { a: x, street: s.street })));
  }
  $("#show").addEventListener("change", (e) => {
    key = e.target.value;
    fill();
  });
  fill();
  return `${pair[0].street} and ${pair[1].street} | Open Liverpool`;
}

// The table of figures for both streets, each with the gap in words.
function differences(pair, colours) {
  const name = (k) => `<b style="color:${colours[k]}">${esc(pair[k].street)} area</b>`;
  const points = (gap) => (Math.abs(gap) >= 2 ? `${Math.round(Math.abs(gap))} points higher in` : "");
  // The widest bar on each row, and how to describe a gap. A small gap gets no words.
  const ROWS = {
    tax: [null, (gap) => (Math.abs(gap) >= 0.1 ? "Higher in" : "")],
    btl: [100, points],
    crime: [100, points],
    take: [null, (gap) => (gap ? `${Math.abs(gap)} more in` : "")],
    ...Object.fromEntries(HOMES.map((k) => [k, [100, points]])),
    decile: [],
    price: [null, (gap) => (Math.abs(gap) >= 5000 ? `${pounds(Math.abs(gap))} higher in` : "")],
    old: [100, points],
  };
  const row = ([key, [widest, words]]) => {
    let v = pair.map(({ a }) => get(a, key));
    if (v.includes(null)) return "";
    if (key === "price") v = v.map((x) => Math.round(x / 1000) * 1000); // so the gap matches the prices shown
    const heading = `<th scope="row">${MEASURES[key].name}</th>`;
    if (key === "decile") {
      const groups = v.map((d, k) => `${name(k)} ${depth(d).toLowerCase()}`).join(", ");
      const answer = v[0] === v[1] ? "About the same" : `${name(v[0] < v[1] ? 0 : 1)} is more deprived`;
      return `<tr>${heading}<td>${groups} in England</td><td>${answer}</td></tr>`;
    }
    const top = widest || Math.max(...v, 0.1);
    const write = HOMES.includes(key) ? tenth : (x) => show(key, x);
    const gap = Math.round((v[0] - v[1]) * 10) / 10;
    const said = words(gap);
    return `<tr>${heading}<td>${v.map((x, k) => bar((x / top) * 84, colours[k], write(x))).join("")}</td>
      <td>${said ? `${said} ${name(gap > 0 ? 0 : 1)}` : "About the same"}</td></tr>`;
  };
  return `<table class="diff"><tbody>${Object.entries(ROWS).map(row).join("")}</tbody></table>`;
}
