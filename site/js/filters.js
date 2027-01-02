/* Narrows the topic map to the small areas that fit every choice, such as cheaper homes and few cars. */
const FILTERS = [
  ["Homes", ["price", "private", "old"]],
  ["People", ["nocar", "fuel", "decile"]],
];
const FILTER_KEYS = FILTERS.flatMap(([, keys]) => keys);
const LEFT_OUT = "#eef0ee";
const LIMITS = {
  maxprice: { measure: "price", heading: "Median sold price", label: "Maximum median sold price (£)", format: money },
  maxmarket: {
    measure: "market",
    heading: "Typical supermarket distance",
    label: "Maximum typical supermarket distance (m)",
    format: (v) => `${number(v)} m`,
  },
  maxrail: {
    measure: "rail",
    heading: "Typical train station distance",
    label: "Maximum typical train station distance (m)",
    format: (v) => `${number(v)} m`,
  },
  maxprimary: {
    measure: "primary",
    heading: "Typical primary school distance",
    label: "Maximum typical primary school distance (m)",
    format: (v) => `${number(v)} m`,
  },
  maxsecondary: {
    measure: "secondary",
    heading: "Typical secondary school distance",
    label: "Maximum typical secondary school distance (m)",
    format: (v) => `${number(v)} m`,
  },
  maxcrime: {
    measure: "crimeRate",
    heading: "Crimes per 1,000 residents",
    label: `Maximum crimes per 1,000 residents (${WHEN.crimes})`,
    format: number,
  },
  mingiga: {
    measure: "giga",
    heading: "Gigabit coverage",
    label: "Minimum gigabit coverage (%)",
    format: (v) => `${number(v)}%`,
    minimum: true,
  },
};
function validLimit(k, raw) {
  if (!Object.hasOwn(LIMITS, k)) return false;
  if (k === "mingiga") return /^\d+(?:\.\d)?$/.test(raw) && Number(raw) <= 100;
  return /^\d+$/.test(raw) && Number.isSafeInteger(Number(raw));
}
const limitText = (k, v) => `${LIMITS[k].heading}: ${LIMITS[k].minimum ? "at least" : "at most"} ${LIMITS[k].format(v)}`;

// In an address, only=price-0,old-2 means the first colour on the price map and the third on the building age map.
function readFilters(text) {
  const parts = (text || "").split(",").map((part) => part.split("-"));
  return new Map(
    parts
      .filter((part) => part.length === 2 && ((FILTER_KEYS.includes(part[0]) && /^[012]$/.test(part[1])) || validLimit(...part)))
      .map(([k, v]) => [k, Number(v)]),
  );
}
const writeFilters = (only) => [...only].map(([k, b]) => `${k}-${b}`).join(",");
const fits = (only, a) =>
  [...only].every(([k, limit]) => {
    const spec = LIMITS[k];
    const value = get(a, spec?.measure || k);
    if (!Number.isFinite(value)) return false;
    if (!spec) return bandOf(k, value) === limit;
    return spec.minimum ? value >= limit : value <= limit;
  });

// Every choice is a button, so all of them can be seen at once. Selecting one again removes it.
function finderHtml() {
  const choice = (k) =>
    `<div role="group" aria-label="${MEASURES[k].name}"><p>${MEASURES[k].name}</p><div class="bands">${bandWords(k)
      .map((text, b) => `<button data-filter="${k}" data-band="${b}">${text}</button>`)
      .join("")}</div></div>`;
  return `<div class="finder"><details><summary>Filter the map</summary><div class="choices">${FILTERS.map(
    ([name, keys]) => `<section><h2>${name}</h2>${keys.map(choice).join("")}</section>`,
  ).join("")}</div>
    <form class="limits-finder"><h2>Set your own limits</h2>
      <p>Find small areas, not homes for sale. Distances are typical straight-line distances from postcode centres. Areas must fit every selected choice and limit.</p>
      <div class="limit-fields">${Object.entries(LIMITS)
        .map(
          ([k, spec]) =>
            `<label>${spec.label}<input type="number" name="${k}" min="0" max="${spec.minimum ? 100 : Number.MAX_SAFE_INTEGER}" step="${spec.minimum ? "0.1" : 1}" inputmode="${spec.minimum ? "decimal" : "numeric"}"></label>`,
        )
        .join("")}</div>
      <button type="submit" class="btn plain">Apply limits</button>
    </form></details>
    <div class="chosen"><span class="chips"></span><span role="status"></span><button class="clear">Clear</button><button class="btn seemap">See the map</button></div></div>`;
}

function finder(box, only, changed) {
  const form = $(".limits-finder", box);
  const syncLimits = () =>
    Object.keys(LIMITS).forEach((k) => {
      form.elements[k].value = only.get(k) ?? "";
      form.elements[k].setCustomValidity("");
    });
  form.addEventListener("input", (e) => e.target.setCustomValidity(""));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const values = Object.keys(LIMITS).map((k) => [k, form.elements[k].value]);
    const invalid = values.find(([k, raw]) => raw !== "" && !validLimit(k, raw));
    if (invalid) {
      const field = form.elements[invalid[0]];
      field.setCustomValidity("Enter a valid number in the stated units.");
      field.reportValidity();
      return;
    }
    for (const [k, raw] of values) {
      if (raw === "") only.delete(k);
      else only.set(k, Number(raw));
    }
    update();
    syncLimits();
  });
  function fill() {
    box
      .querySelectorAll("[data-filter]")
      .forEach((b) => b.setAttribute("aria-pressed", only.get(b.dataset.filter) === Number(b.dataset.band)));
    $(".chips", box).innerHTML = [...only]
      .map(([k, b]) => {
        const text = Object.hasOwn(LIMITS, k) ? limitText(k, b) : `${MEASURES[k].name}: ${bandWords(k)[b]}`;
        return `<button data-remove="${k}" aria-label="Remove ${text}">${text}<span aria-hidden="true">×</span></button>`;
      })
      .join("");
    const found = core.areas.filter((a) => fits(only, a)).length;
    $("[role=status]", box).textContent = only.size ? `${found} of ${core.areas.length} areas` : "";
    $(".clear", box).hidden = !only.size;
  }
  function update() {
    fill();
    changed();
  }
  box.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.form === form) return;
    const { filter, band, remove } = b.dataset;
    if (filter) {
      if (only.get(filter) === Number(band)) only.delete(filter);
      else only.set(filter, Number(band));
      update();
      return;
    }
    if (b.matches(".seemap")) {
      $("details", box).open = false;
      $("summary", box).focus({ preventScroll: true });
      box.scrollIntoView();
      return;
    }
    if (remove) only.delete(remove);
    else only.clear();
    update();
    syncLimits();
    const chip = $("details", box).open ? null : $("[data-remove]", box); // hidden while the choices are open
    (chip || $("summary", box)).focus();
  });
  syncLimits();
  fill();
}

// The areas that fit, with their figures for the topic on the map and for each choice.
function matchList(into, key, only) {
  const FEW = 10;
  const crime = CRIME_MEASURES.includes(key);
  const other = crime ? CRIME_MEASURES.filter((k) => k !== key) : [];
  const limits = [...only.keys()].filter((k) => Object.hasOwn(LIMITS, k));
  const selected = [...only.keys()].map((k) => LIMITS[k]?.measure || k);
  const keys = [...new Set([key, ...other, ...selected])];
  const exact = Object.fromEntries(limits.map((k) => [LIMITS[k].measure, LIMITS[k]]));
  const order = (a) => get(a, key) ?? -1;
  const found = core.areas.filter((a) => fits(only, a)).sort((a, b) => order(b) - order(a));
  if (key === "decile") found.reverse();
  const value = (a, k) => {
    if (!exact[k]) return show(k, get(a, k));
    const formatted = exact[k].format(get(a, k));
    return k === "price" ? `${formatted}<small>${number(a.sold[1])} standard sales</small>` : formatted;
  };
  const row = (a) => [placeLink(a, key), ...keys.map((k) => value(a, k)), ...(crime ? [crimePopulation(a.x)] : [])];
  const headings = ["Area", ...keys.map((k) => exact[k]?.heading || MEASURES[k].name), ...(crime ? ["Residents"] : [])];
  const contextual = headings.length > 2;
  const wide = contextual || limits.length;
  const scrollNote = contextual ? '<p class="cap match-scroll-note">Scroll sideways to see all figures.</p>' : "";
  const table = (some) => {
    const figures = grid(headings, some.map(row));
    return wide
      ? `${scrollNote}<div class="wide match-figures${contextual ? " contextual" : ""}" role="region" aria-label="Filtered area figures" tabindex="0" style="--match-columns:${headings.length}">${figures}</div>`
      : figures;
  };
  const box = document.createElement("section");
  box.className = limits.length ? "matches threshold-matches" : "matches";
  const fill = (some) => {
    box.innerHTML = found.length
      ? `<h2>${found.length === 1 ? "1 area" : `${found.length} areas`}</h2>${table(some)}
        ${some.length < found.length ? `<button class="btn plain">Show all ${found.length}</button>` : ""}`
      : "<h2>No areas fit all of these</h2>";
    $(".btn", box)?.addEventListener("click", () => {
      fill(found);
      $(`tbody tr:nth-child(${FEW + 1}) a`, box).focus();
    });
  };
  fill(found.slice(0, FEW));
  into.prepend(box);
}
