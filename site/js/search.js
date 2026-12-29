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

let index = null;
async function loadSearch() {
  if (index) return index;
  const s = await OL.load("search");
  // A postcode carries its own ward when that differs from most of its small area.
  const codes = new Map(
    s.postcodes.split(" ").map((entry) => {
      const [code, area, ward] = entry.split(":");
      return [code, [+area, ward === undefined ? core.areas[area].w : +ward]];
    }),
  );
  index = { streets: s.streets.map(([n, areas]) => ({ n, p: plain(n), areas })), codes };
  return index;
}

const spaced = (c) => `${c.slice(0, -3)} ${c.slice(-3)}`;
function find(text) {
  const code = text.toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (/^[A-Z]{1,2}\d/.test(code)) {
    const hits = [];
    for (const [c, [i, w]] of index.codes)
      if (c === code) hits.unshift([c, i, w]);
      else if (c.startsWith(code) && hits.length < 8) hits.push([c, i, w]);
    if (hits.length)
      return hits.slice(0, 8).map(([c, i, w]) => ({ title: spaced(c), sub: `${core.wards[w].n} ward`, code: c, i, w }));
    return {
      none: /^[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}$/.test(code)
        ? `${spaced(code)} isn’t in our Liverpool postcodes. It may be outside the council area or very new.`
        : "No Liverpool postcodes start with that.",
    };
  }
  const q = plain(text);
  if (q.length < 2) return { none: "" };
  const score = (p) => (p === q ? 0 : p.startsWith(q) ? 1 : p.includes(` ${q}`) ? 2 : q.length > 3 && p.includes(q) ? 3 : 9);
  const list = [
    ...core.wards.map((w, i) => ({ title: w.n, sub: "Ward", ward: i, s: score(plain(w.n)) + 0.5 })),
    ...index.streets.map((s) => ({
      title: s.n,
      sub: wardOf(core.areas[s.areas[0]]).n + (s.areas.length > 1 ? `, ${s.areas.length} parts` : ""),
      i: s.areas[0],
      street: s.n,
      s: score(s.p),
    })),
  ]
    .filter((r) => r.s < 9)
    .sort((a, b) => a.s - b.s || a.title.length - b.title.length || a.title.localeCompare(b.title));
  return list.length
    ? list.slice(0, 8)
    : { none: `No Liverpool street called “${text.trim()}”. Check the spelling, or try a postcode.` };
}

let boxes = 0;
function addSearch(el, { pick, wards = true, value = "", label = "Street or postcode" }) {
  const id = `s${boxes++}`;
  el.innerHTML = `<form class="find" role="search" autocomplete="off"><label class="hide" for="${id}">${label}</label>
    <input id="${id}" type="text" role="combobox" aria-expanded="false" aria-controls="${id}l" aria-autocomplete="list"
      placeholder="${label}" value="${esc(value)}" spellcheck="false" autocapitalize="words"><button>Search</button>
    <ul id="${id}l" role="listbox" aria-label="Results" hidden></ul><p class="none" role="status" hidden></p></form>`;
  const [form, input, list, none] = ["form", "input", "ul", ".none"].map((s) => $(s, el));
  let results = [];
  let at = -1;
  const close = () => {
    list.hidden = none.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    at = -1;
  };
  const choose = (r) => {
    close();
    input.value = r.title;
    input.blur();
    pick(r);
  };
  const mark = () => {
    [...list.children].forEach((li, i) => li.setAttribute("aria-selected", i === at));
    if (at >= 0) input.setAttribute("aria-activedescendant", list.children[at].id);
  };
  async function suggest() {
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
    results = Array.isArray(found) ? found.filter((r) => wards || r.ward === undefined) : [];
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
  input.addEventListener("blur", () => setTimeout(close, 150));
  list.addEventListener("pointerdown", (e) => {
    const li = e.target.closest("li");
    if (li) {
      e.preventDefault();
      choose(results[[...list.children].indexOf(li)]);
    }
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const chosen = at;
    if (list.hidden || !results.length) await suggest();
    const r = results[Math.max(0, chosen)];
    if (r) choose(r);
    else input.focus();
  });
}

// A note for the page about to open, such as the postcode that led there.
let note = null;
function openResult(r) {
  if (r.ward !== undefined) location.hash = wardUrl(core.wards[r.ward]);
  else {
    const url = areaUrl(core.areas[r.i], r.street);
    // The postcode stays out of the link, so sharing the page doesn't share it.
    note = r.code
      ? {
          url,
          text: `Includes ${spaced(r.code)}${r.w === core.areas[r.i].w ? "" : `, which is in ${core.wards[r.w].n} ward`}.`,
        }
      : null;
    if (location.hash === url) route();
    else location.hash = url;
  }
}
