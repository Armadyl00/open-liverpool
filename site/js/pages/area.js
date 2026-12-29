/* A street and the small area around it. */
function area(code, params) {
  const a = core.areas.find((x) => x.c === code);
  if (!a) return missing();
  const i = core.areas.indexOf(a);
  const w = wardOf(a);
  const street = (params.get("street") || a.n).slice(0, 60);
  const schools = facts.schools.filter((s) => core.wards[s.w] === w);
  const lists = { schools, gps: facts.gps.filter((s) => s.i === i) }; // rows that list places instead of giving one figure
  const place = (k) => (MEASURES[k].ward ? w : a); // some figures are only counted by ward
  const known = (k) => (lists[k] ? lists[k].length : MEASURES[k].value && get(place(k), k) !== null);
  const groups = [...GROUPS, ["Census 2021", CENSUS]]
    .map(([g, keys]) => [g, keys.filter(known)])
    .filter(([, keys]) => keys.length);
  const keys = groups.flatMap(([, list]) => list);
  const unusual = mostUnusual(a);
  let key = keys.includes(params.get("show")) ? params.get("show") : unusual;
  let shaded = false;
  // The table opens on the price and the figures furthest from the rest of the city. Owning and renting are one story, so only one of them counts.
  const TENURE = ["owned", "private", "social"];
  const first = new Set([key, ...(keys.includes("price") ? ["price"] : [])]);
  for (const k of unusualFirst(a)) if (first.size < 6 && !(TENURE.includes(k) && TENURE.some((x) => first.has(x)))) first.add(k);
  const byWard = () => lists[key] || MEASURES[key].ward; // so there is nothing to show for the areas around it
  const postcode = note && isHere(note.url) ? note : null;
  note = postcode;
  const reportedWard = postcode ? core.wards[postcode.w] : w;
  const heading = postcode ? areaName(a) : street;
  const wardLink = `<a href="${wardUrl(reportedWard)}">${esc(reportedWard.n)} ward</a>`;
  const locationText = postcode
    ? `Includes ${spaced(postcode.code)} · ${wardLink}`
    : `${a.n === street ? "Local area" : esc(areaName(a))} · ${wardLink}`;
  const requested = params.get("show");
  const unavailable = requested && key !== requested && Object.hasOwn(MEASURES, requested);

  const NAMES = {
    decile: "Deprivation in England",
    schools: `Schools in ${esc(w.n)}`,
    gps: "GP surgeries",
    resale: `Price change since 2005–07, in ${esc(w.n)}`,
    bets: `Betting shops in ${esc(w.n)}`,
    stops: `Stop and searches with no action taken, in ${esc(w.n)}`,
  };
  // The bar in the table, with a line for Liverpool.
  function meter(k) {
    if (k === "decile") return `<td colspan="2">${tenBoxes(get(a, k))}</td>`;
    if (lists[k]) return `<td class="meter"></td><td class="city"></td>`;
    const v = get(place(k), k);
    const average = {
      take: [core.areas.length, "an area"],
      fires: [core.areas.length, "an area"],
      bets: [core.wards.length, "a ward"],
    }[k];
    const city = cityGet(k) / (average ? average[0] : 1);
    if (k === "resale") {
      // Prices can fall as well as rise, so this bar starts a little way in.
      const at = (x) => ((Math.min(110, x) + 20) / 130) * 100;
      return `<td class="meter"><div><i style="left:${at(Math.min(0, v))}%;width:${at(Math.max(0, v)) - at(Math.min(0, v))}%"></i>
        <s style="left:${at(0)}%"></s><u style="left:${at(city)}%"></u></div></td><td class="city">${show(k, city)}</td>`;
    }
    const top =
      {
        price: Math.max(v, city) * 1.05,
        tax: Math.max(3, city * 1.05, v * 1.05),
        take: Math.max(10, v),
        fires: Math.max(30, v),
        bets: Math.max(10, v),
      }[k] || 100;
    const width = (Math.min(top, Math.max(0, v)) / top) * 100;
    return `<td class="meter"><div><i style="width:${width}%"></i><u style="left:${(city / top) * 100}%"></u></div></td>
      <td class="city">${average ? `${city.toFixed(1)} ${average[1]}` : show(k, city)}</td>`;
  }
  function highlight(k) {
    const label = NAMES[k] || MEASURES[k].name;
    const period = periodOf(k);
    const v = lists[k] ? lists[k].length : show(k, get(place(k), k));
    const average = { take: core.areas.length, fires: core.areas.length, bets: core.wards.length }[k];
    let context;
    if (lists[k]) context = "View the list";
    else if (k === "decile") context = "in England";
    else if (average) context = `${(cityGet(k) / average).toFixed(1)} per ${k === "bets" ? "ward" : "area"} across Liverpool`;
    else context = `${show(k, cityGet(k))} across Liverpool`;
    return `<span class="scope">In the area around it</span><span>${label}</span>
      <span class="highlight"><b>${v}</b> <small>${context}</small></span>
      <small>${period}</small>`;
  }
  const row = (
    k,
  ) => `<tr data-key="${k}"${first.has(k) ? "" : ` class="rest"`}><th scope="row"><button>${NAMES[k] || MEASURES[k].name}</button></th>
    <td class="here">${lists[k] ? lists[k].length : show(k, get(place(k), k))}</td>${meter(k)}</tr>`;
  const group = ([g, list]) => `<tr class="group"><th colspan="4" scope="colgroup">${g}</th></tr>${list.map(row).join("")}`;

  header("area", postcode ? spaced(postcode.code) : street);
  main.innerHTML = `<div class="hero">
      <div class="map" role="region" aria-label="Map of ${esc(street)} and nearby streets"></div>
      <div class="title"><h1 tabindex="-1">${esc(heading)}</h1><p class="mute">${locationText}</p>
        ${postcode && reportedWard !== w ? `<p class="postcode-note">Most of this area is in <a href="${wardUrl(w)}">${esc(w.n)} ward</a>.</p>` : ""}
        ${unavailable ? `<p class="postcode-note">${MEASURES[requested].name} is unavailable for this area.</p>` : ""}
        <button class="unusual"></button></div>
      <button class="shade" aria-pressed="false">Colour nearby areas</button><div class="shadekey" hidden></div>
      <svg class="where" viewBox="0 0 100 100" role="img" aria-label="Where this is in Liverpool"></svg></div>
    <section class="w onstreet" hidden></section>
    <div class="w around"><h2>The area around it</h2>
      <p class="cap">Records like the Census only come for whole areas, so these figures cover the outline on the map, not one street.</p></div>
    <details class="w parts" hidden></details>
    <div class="w split"><div><h3 class="sheettitle">Key figures</h3><table class="sheet few">
        <thead><tr><th><span class="hide">Figure</span></th><th>Here</th><th class="meter"></th>
          <th><span class="mark">Liverpool</span></th></tr></thead>
        <tbody>${groups.map(group).join("")}</tbody></table>
        <button class="btn plain every">Show all ${keys.length} figures</button></div>
      <section class="detail" aria-live="polite"></section></div>
    <div class="w"><p class="actions"><a class="btn with">Compare with another street</a>
        <button class="btn plain shot">Make a picture</button><button class="btn plain copy">Copy link</button></p>
      ${localFood(a, street)}
      <details class="more nextdoor"></details><details class="more streets names" hidden></details></div>`;
  locator($(".where"), a);
  copyButton($(".copy"));
  showStreets($(".streets"), a);
  if (!postcode) onStreet($(".onstreet"), a, street);
  areaSize($(".around .cap"), a);

  const phone = innerWidth <= 760;
  const view = { kind: "area", selected: [{ i, colour: BLUE }], names: [street] };
  const pad = phone ? [24, 18] : [45, 36];
  const m = addMap($(".hero .map"), view, { box: () => a.box, low: phone ? 50 : 0, pad, padLeft: 350, max: 16.25 });
  addStreets(m);
  addHomes(m, a);
  pickable(
    m,
    () => core.areas.filter((x) => x !== a),
    (x) => go(placeUrl(x, key)),
    (x) => (byWard() ? esc(areaName(x)) : `${esc(areaName(x))} <b>${show(key, get(x, key))}</b>`),
  );

  function fill() {
    main.querySelectorAll(".sheet tr[data-key]").forEach((r) => {
      r.classList.toggle("on", r.dataset.key === key);
      $("button", r).setAttribute("aria-pressed", r.dataset.key === key);
    });
    placeDetail();
    const then = THEN[key] !== undefined && facts.then[i] ? facts.then[i][THEN[key]] : null;
    $(".detail").innerHTML = `${(DETAILS[key] || shareOfHomes)(a, { i, key, then, ...lists })}
      <p class="src">${source(key)}${then === null ? "" : ", Census 2011"}</p>`;
    bindTrends($(".detail"));
    $(".unusual").innerHTML = highlight(key);
    roadAreas($(".parts"), a, street, key);
    $(".with").href = compareUrl([{ a, street }, null], COMPARED.includes(key) ? key : "nocar");
    $(".btn.shot").hidden = !PICTURED.includes(key);
    $(".shade").hidden = $(".nextdoor").hidden = Boolean(byWard());
    if (byWard()) shaded = false;
    else $(".nextdoor").innerHTML = nextDoor(a, street, key);
    const split = HOMES.includes(key) || key === "old" ? nearbySplit(a, key) : undefined;
    view.colour = shaded ? colour(key, split) : null;
    $(".shade").setAttribute("aria-pressed", shaded);
    $(".shadekey").hidden = !shaded;
    $(".shadekey").innerHTML = legend(key, split);
    m.layer.redraw();
  }
  $(".every").addEventListener("click", (e) => {
    $(".sheet").classList.remove("few");
    $(".sheettitle").textContent = "All figures";
    e.target.remove();
  });
  $(".btn.shot").addEventListener("click", () => openPicture(a, street, key));
  $(".shade").addEventListener("click", () => {
    shaded = !shaded;
    fill();
  });
  function open(k) {
    key = k;
    const p = new URLSearchParams(street === a.n ? {} : { street });
    p.set("show", key);
    history.replaceState(history.state, "", `${areaUrl(a)}?${p}`);
    if (postcode) postcode.url = window.location.href;
    fill();
  }
  main.querySelectorAll(".sheet tr[data-key]").forEach((r) => r.addEventListener("click", () => open(r.dataset.key)));
  $(".unusual").addEventListener("click", () => {
    $(".sheet tr.on button").focus({ preventScroll: true });
    $(".sheet tr.on").scrollIntoView({ block: "center" });
  });
  fill();
  return `${heading}, Liverpool | Open Liverpool`;
}

// What is known about the street itself, along its whole length, rather than the areas it runs through.
function onStreet(el, a, street) {
  const mine = turn;
  const fill = () => {
    const i = core.areas.indexOf(a);
    const at = index.streets.findIndex((s) => s.n === street && s.areas.includes(i));
    if (mine !== turn || at < 0) return;
    const [sales, price, crimes, kinds, food] = OL.store.onstreet[at];
    const card = (name, value, text, when) =>
      `<div><h3>${name}</h3><p class="value">${value}</p><p>${text}</p><p class="src">${when}</p></div>`;
    const homes = card(
      "Homes sold",
      sales ? (price ? pounds(price) : number(sales)) : "None",
      price
        ? `Typical price, from ${number(sales)} sales`
        : sales
          ? "Too few for a typical price"
          : "No standard sales in three years",
      `HM Land Registry, ${periodOf("price")}`,
    );
    const top = kinds.map(([k, n]) => `${facts.city.crimeTypes[k][0]} ${number(n)}`).join(" · ");
    const crime = card(
      "Crimes on or near it",
      crimes ? number(crimes) : "None",
      crimes ? top || "Too few to list the kinds" : "Police may have mapped some to a street nearby",
      `Merseyside Police, ${periodOf("crime")}`,
    );
    const link = `<a href="${esc(foodUrl(street))}">See their hygiene ratings</a>`;
    const places = food ? card("Food businesses", number(food), link, `Food Standards Agency, ${day(facts.city.foodDate)}`) : "";
    el.innerHTML = `<h2>On ${esc(street)}</h2><div class="cards">${homes}${crime}${places}</div>
      <p class="cap">The whole street, not just the part on the map. Police move each crime to a nearby map point, and leave out the street when that point is somewhere like a supermarket or nightclub.</p>`;
    el.hidden = false;
  };
  Promise.all([loadSearch(), OL.load("onstreet")]).then(fill, () => {});
}
// Says how much ground the area covers, as its name alone can suggest a single street.
function areaSize(el, a) {
  const mine = turn;
  loadSearch().then(
    () => {
      const i = core.areas.indexOf(a);
      const n = index.streets.filter((s) => s.areas.includes(i)).length;
      if (mine !== turn || n < 2) return;
      el.textContent = `Records like the Census only come for whole areas. These figures cover the outline on the map, which takes in all or part of ${n} streets.`;
    },
    () => {},
  );
}

// On narrow screens the detail opens under its row. On wide ones it sits beside the table.
function placeDetail() {
  const detail = $(".detail");
  const old = $(".sheet .open");
  if (innerWidth <= 1000) {
    const under = document.createElement("tr");
    under.className = "open";
    under.innerHTML = '<td colspan="4"></td>';
    under.firstChild.append(detail);
    $(".sheet tr.on").after(under);
  } else $(".split").append(detail);
  if (old) old.remove();
}

function nextDoor(a, street, key) {
  const order = (x) => (key === "decile" ? -1 : 1) * get(x, key);
  const list = [a, ...neighbours(a)].filter((x) => get(x, key) !== null).sort((x, y) => order(y) - order(x));
  const top = COUNTED.includes(key) ? Math.max(...list.map((x) => get(x, key))) || 1 : 100;
  const row = (x) => {
    const v = get(x, key);
    const name = x === a ? `<b>${esc(street)} area</b>` : `<a href="${placeUrl(x, key)}">${esc(areaName(x))}</a>`;
    const width = (Math.max(0, v) / top) * 80;
    return `<li${x === a ? ' class="me"' : ""}>${name}${
      key === "decile" ? `<span>${depth(v)}</span>` : bar(width, x === a ? BLUE : GREY, show(key, v))
    }</li>`;
  };
  return `<summary>${MEASURES[key].name}: next-door areas</summary><ol class="rank">${list.map(row).join("")}</ol>`;
}

// ---------- the detail beside each row ----------
function hereAndCity(key, here) {
  const city = cityGet(key);
  const width = (v) => (v / Math.max(here, city)) * 70;
  return labelledBar("Here", width(here), BLUE, show(key, here)) + labelledBar("Liverpool", width(city), GREY, show(key, city));
}
// Shoplifting is rarely solved and drug crimes usually are, so this is the figure the area's own mix of crimes would give.
const usualCrime = ({ kinds, crimes }) =>
  Math.round(sum(kinds.map(([kind, all]) => all * facts.city.crimeTypes[kind][2])) / crimes);
function shareOfHomes(a, { key, then }) {
  const v = get(a, key);
  return `<h2>${show(key, v)} of homes ${MEASURES[key].house}</h2>${terrace(v, 25, then === null ? "" : "2021")}${
    then === null ? "" : terrace(then, 25, `2011 <b>${show(key, then)}</b>`)
  }`;
}
const DETAILS = {
  tax(a) {
    const { bands, bills } = facts.city;
    const rows = bills.map((bill, i) => ["ABCDEFGH"[i], money(Math.round(bill)), whole(a.x.bands[i]), whole(bands[i])]);
    return `<h2>${money(a.x.bill)} average bill, ${pounds(get(a, "price"))} typical home</h2>${hereAndCity("tax", a.x.tax)}${grid(
      ["Band", "2026/27 bill", "Homes here", "Liverpool"],
      rows.filter((_, i) => a.x.bands[i] || bands[i]),
    )}`;
  },
  price(a) {
    const [now, sales, then, thenSales, types] = a.sold;
    const line = (label, v, n) => labelledBar(label, (v / Math.max(now, then || 0)) * 66, BLUE, pounds(v), `${n} sales`);
    const kinds = Object.entries({ T: "Terraced", S: "Semi-detached", D: "Detached", F: "Flat" }).filter(
      ([k]) => types[k][0] !== null,
    );
    const table = grid(
      ["2023 to 2026", "Here", "Liverpool"],
      kinds.map(([k, name]) => [name, pounds(types[k][0]), pounds(core.citySold[4][k][0])]),
    );
    return `<h2>${pounds(now)} typical sold price</h2>${then ? line("2013 to 2016", then, thenSales) : ""}${line("2023 to 2026", now, sales)}
      ${kinds.length ? table : ""}${priceHistory(a)}`;
  },
  resale: (a) =>
    `<h2>${esc(wardOf(a).n)} homes sold in 2005–07 and again in 2024–26</h2>${WARD_TABLES.resale(wardOf(a))}${inflation()}`,
  stops: (a) =>
    `<h2>${number(wardOf(a).x.stopCount)} stop and searches in ${esc(wardOf(a).n)}</h2>${WARD_TABLES.stops(wardOf(a))}`,
  btl: ({ x }) => `<h2>${x.btlSales} of ${x.sales} homes sold were bought by landlords or companies, or were repossessed</h2>
    ${terrace(x.btl, 25)}${hereAndCity("btl", x.btl)}`,
  old({ age }) {
    const most = Math.max(...age);
    const era = ["before 1900", "1900–1929", "1930–1964", "1965–1999", "since 2000"][age.indexOf(most)];
    return `<h2>${most > 50 ? `Mostly built ${era}` : "Homes of mixed ages"}</h2>${houseAges(age, 25)}`;
  },
  crime: ({ x }) =>
    `<h2>${x.crimes} crimes in a year, ${x.crime}% closed with no suspect identified</h2>
    <p class="cap">The same mix of crimes across Liverpool would give ${usualCrime(x)}%.</p>${grid(
      ["", "Crimes", "No suspect identified"],
      [...x.kinds].sort((p, q) => q[1] - p[1]).map(([kind, all, none]) => [facts.city.crimeTypes[kind][0], all, none]),
    )}`,
  fires: ({ x }) =>
    `<h2>${x.fires || "No"} outdoor fire${x.fires === 1 ? "" : "s"} recorded as deliberate in three years</h2>${x.fires ? burnedTable(x.burned) : ""}`,
  take({ x }) {
    if (!x.take) return "<h2>No takeaways</h2>";
    const rating = (r) => (r === "-" ? "Not rated yet" : `${r} out of 5`);
    return `<h2>${x.take} takeaway${x.take > 1 ? "s" : ""}</h2>${grid(
      ["", "Hygiene rating", "Rated"],
      x.shops.map((s) => [business(s), rating(s[1]), day(s[2])]),
    )}`;
  },
  bets: (a) =>
    `<h2>${wardOf(a).x.bets || "No"} betting shop${wardOf(a).x.bets === 1 ? "" : "s"} on the register in ${esc(wardOf(a).n)}</h2>${WARD_TABLES.bets(wardOf(a))}`,
  schools: (a, { schools }) => `<h2>Schools in ${esc(wardOf(a).n)}</h2>${schoolTable(schools)}`,
  gps: (a, { gps }) => `<h2>GP surgeries</h2>${gpTable(gps)}`,
  decile: (a, { i }) => `<h2>${number(facts.rank[i])} of ${number(facts.ranked)} in England, 1 being most deprived</h2>
    ${deprivationTenths(get(a, "decile"))}`,
};
