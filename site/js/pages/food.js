/* The borough's food hygiene register. Only this page needs the full directory. */
function foodUrl(place) {
  return sectionUrl("food", place && new URLSearchParams(place.c ? { place: place.c } : { street: place }));
}

function localFood(a, street) {
  const links = [];
  if (a.x.food) links.push(`<a href="${foodUrl(a)}">In this area</a>`);
  if (street && facts.city.foodStreets.includes(street)) links.push(`<a href="${foodUrl(street)}">On ${esc(street)}</a>`);
  return links.length ? `<p class="localfood"><b>Food hygiene ratings</b> ${links.join(" ")}</p>` : "";
}

function food(params) {
  const mine = turn;
  const code = params.get("place");
  const street = params.get("street")?.slice(0, 100);
  const place = [...core.areas, ...core.wards].find((x) => x.c === code);
  if ((code && !place) || (street && !facts.city.foodStreets.includes(street))) return missing();
  const ward = place && place.w === undefined;
  const title = place ? place.n + (ward ? " ward" : " area") : street || borough.name;
  header("food");
  main.innerHTML = `<div class="w food"><h1 tabindex="-1">Food hygiene ratings</h1>
    ${place || street ? `<p class="lead">${esc(title)} <a href="${foodUrl()}">Search all of ${borough.name}</a></p>` : ""}
    <p class="cap">${borough.name} · Food Standards Agency · ${day(facts.city.foodDate)}. Select a business for its latest record.</p>
    <div class="directory"><p class="pad" role="status">Loading ratings…</p></div></div>`;
  const box = $(".directory");
  function load() {
    OL.load(`${borough.path}food`).then(
      (data) => {
        if (mine !== turn) return;
        if (data.date !== facts.city.foodDate || data.places.length !== facts.city.foodBusinesses) {
          box.innerHTML =
            '<p role="alert" class="pad">The ratings and area figures are from different snapshots. Reload for the latest copy.</p>';
          return;
        }
        const i = (ward ? core.wards : core.areas).indexOf(place);
        const rows = data.places.filter((s) => (place ? s[ward ? 6 : 5] === i : !street || s[7] === street));
        if (!rows.length) {
          box.innerHTML = `<p class="pad" role="status">No food businesses could be matched to this area.</p>`;
          return;
        }
        foodTable(box, rows, data);
      },
      () => {
        if (mine !== turn) return;
        box.innerHTML = '<p role="alert" class="pad">The ratings couldn’t load. <button class="btn plain">Try again</button></p>';
        $("button", box).onclick = load;
      },
    );
  }
  load();
  return `Food hygiene ratings in ${title} | Open Liverpool`;
}

function foodTable(box, rows, data) {
  const mine = turn;
  const locationReady = data.locationVersion === 1 && data.postcodeLocations && data.locations;
  const chunk = 20;
  const options = (names) => names.map((s) => `<option>${esc(s)}</option>`).join("");
  const kinds = [...new Set(rows.map((s) => s[4]))].sort();
  box.innerHTML = `<form role="search" autocomplete="off">
    <label>Business, street or ward<input type="search" placeholder="${rows.length > 1000 ? `Try ${borough.tries[1]}` : "Search these businesses"}" maxlength="100"></label>
    <label>Type<select name="kind"><option value="">All types</option>${options(kinds)}</select></label>
    <label>Rating<select name="rating"><option value="">All ratings</option>${options([5, 4, 3, 2, 1, 0])}
      <option value="AwaitingInspection">Awaiting</option><option>Exempt</option></select></label>
    <label>Order<select name="sort"><option value="new">Newest rating</option><option value="low">Lowest rating</option>
      <option value="high">Highest rating</option><option value="old">Oldest rating</option><option value="name">A to Z</option>
      <option value="nearest"${locationReady ? "" : " disabled"}>Nearest</option></select></label>
    </form>
    <form class="food-nearest" hidden autocomplete="off">
      <label>Full postcode<input type="text" maxlength="10" placeholder="e.g. L1 8JQ"></label>
      <button type="submit" class="btn">Find nearest</button>
      <p class="cap" aria-live="polite"></p>
    </form>
    <div class="matches"><p role="status"></p><button type="button" hidden>Clear filters</button></div>
    <table><thead><tr><th scope="col">Business</th><th scope="col">Location</th><th scope="col">Hygiene rating</th>
      <th scope="col">Rated on</th></tr></thead><tbody></tbody></table>
    <button class="btn plain morefood" hidden>Show more</button>
    <p class="cap">Public business addresses without a postcode are included. Hidden addresses are left out.
       A business awaiting inspection has no score. <a href="${sectionUrl("sources")}">Sources and limits</a></p>`;
  const form = $("form", box);
  const [query, kind, rating, sort] = [...form.elements];
  const nearest = $(".food-nearest", box);
  const postcode = $("input", nearest);
  const nearMessage = $("p", nearest);
  let distances = null;
  let request = 0;
  const clear = $(".matches button", box);
  const more = $(".morefood", box);
  // Search only the public labels, with punctuation and accents folded. Free text stays out of the URL.
  const normal = (s) => plain(s.normalize("NFD").replace(/[\u0300-\u036f]/g, ""));
  const wardName = (s) => core.wards[s[6]]?.n || "";
  const search = rows.map((s) => [s[0], s[7] || "", wardName(s), (s[8] || []).join(" "), String(s[3])].map(normal));
  const streets = new Set(search.map(([, street]) => street).filter(Boolean));
  const name = (a, b) => a[0].localeCompare(b[0], "en-GB") || a[3] - b[3];
  function order(a, b) {
    if (sort.value === "nearest" && distances) {
      return (distances.get(a[3]) ?? Infinity) - (distances.get(b[3]) ?? Infinity) || name(a, b);
    }
    if (sort.value === "name") return name(a, b);
    const rated = (s) => typeof s[1] === "number";
    if (rated(a) !== rated(b)) return rated(a) ? -1 : 1;
    if (!rated(a)) return name(a, b);
    if (sort.value === "low") return a[1] - b[1] || name(a, b);
    if (sort.value === "high") return b[1] - a[1] || name(a, b);
    return (["new", "nearest"].includes(sort.value) ? -1 : 1) * a[2].localeCompare(b[2]) || name(a, b);
  }
  function line(s) {
    const [, score, date, , type, , , street] = s;
    const location =
      (s[8] || [street, wardName(s) && wardName(s) + " ward"]).filter(Boolean).map(esc).join(", ") || "Location unavailable";
    const value = typeof score === "number" ? `<b>${score}</b> / 5` : score === "Exempt" ? "Exempt" : "Awaiting inspection";
    const metres = distances?.get(s[3]);
    const from =
      sort.value === "nearest" && distances
        ? `<small class="food-distance">${metres === undefined ? "Distance unavailable" : esc(distance(metres)) + (data.locations[s[3]][2] ? " · postcode estimate" : "")}</small>`
        : "";
    return `<tr><th scope="row">${business(s)}<small>${esc(type)}</small></th>
      <td>${location}${from}</td><td>${value}</td>
      <td>${date ? `<time datetime="${date}">${day(date)}</time>` : ""}</td></tr>`;
  }
  let found, shown;
  const next = () => {
    const batch = found.slice(shown, shown + chunk);
    $("tbody", box).insertAdjacentHTML("beforeend", batch.map(line).join(""));
    shown += batch.length;
    more.hidden = shown >= found.length;
    more.textContent = `Show ${Math.min(chunk, found.length - shown)} more`;
    const count = number(found.length);
    $('[role="status"]', box).textContent = !found.length
      ? "No matches. Try another name or clear your filters."
      : shown === found.length
        ? `${count} ${found.length === 1 ? "business" : "businesses"}`
        : `Showing ${shown} of ${count} businesses`;
  };
  function filter() {
    nearest.hidden = sort.value !== "nearest";
    if (!nearest.hidden && !distances && !nearMessage.textContent)
      nearMessage.textContent = "Enter a full postcode. Showing newest ratings until then.";
    const text = normal(query.value);
    const exact = streets.has(text);
    const matches = (i) =>
      exact ? search[i][1] === text || search[i][3].includes(text) : search[i].some((part) => part.includes(text));
    found = rows
      .filter((s, i) => (!kind.value || s[4] === kind.value) && (!rating.value || String(s[1]) === rating.value) && matches(i))
      .sort(order);
    clear.hidden = !(query.value || kind.value || rating.value || sort.selectedIndex);
    $("table", box).hidden = !found.length;
    $("tbody", box).replaceChildren();
    shown = 0;
    next();
  }
  more.onclick = () => {
    const start = shown;
    next();
    $("tbody", box).rows[start].querySelector("a").focus({ preventScroll: true });
  };
  clear.onclick = () => {
    form.reset();
    nearest.reset();
    request++;
    distances = null;
    nearMessage.textContent = "";
    query.focus();
    filter();
  };
  nearest.onsubmit = async (e) => {
    e.preventDefault();
    const run = ++request;
    const code = postcode.value.replace(/\s/g, "").toUpperCase();
    distances = null;
    nearMessage.textContent = "Finding postcode…";
    filter();
    const stillHere = () => mine === turn && box.isConnected && run === request;
    try {
      let point = null;
      if (/^[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}$/.test(code)) {
        for (const place of [borough, ...EVERYWHERE.filter((p) => p !== borough)]) {
          const [otherFacts, other] = await Promise.all([OL.load(`${place.path}facts`), OL.load(`${place.path}food`)]);
          if (!stillHere()) return;
          if (other.date !== otherFacts.city.foodDate || other.locationVersion !== 1)
            throw new Error("Postcode locations unavailable");
          if (Object.hasOwn(other.postcodeLocations, code)) {
            point = other.postcodeLocations[code];
            break;
          }
        }
      }
      if (!stillHere()) return;
      if (!point) {
        nearMessage.textContent = "Enter a full Liverpool or Sefton postcode. Showing newest ratings.";
      } else {
        const origin = OL.toLatLng(...point);
        distances = new Map(
          rows
            .filter((s) => data.locations[s[3]])
            .map((s) => [s[3], origin.distanceTo(OL.toLatLng(...data.locations[s[3]].slice(0, 2)))]),
        );
        nearMessage.textContent = "Straight-line distance from the postcode centre.";
      }
    } catch {
      if (!stillHere()) return;
      nearMessage.textContent = "Postcode locations unavailable. Showing newest ratings.";
    }
    filter();
  };
  postcode.addEventListener("input", () => {
    request++;
    distances = null;
    nearMessage.textContent = "";
    filter();
  });
  form.addEventListener("input", filter);
  form.onsubmit = (e) => e.preventDefault();
  filter();
}
