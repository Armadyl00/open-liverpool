/* Annual observations. The line breaks where a year had no sales. All values also appear in the table. */
const YEAR_PROPERTY_TYPES = { D: "Detached", S: "Semi-detached", T: "Terraced", F: "Flats" };
const yearLabel = (year) => (year === WHEN.salesYear ? WHEN.salesYearLabel : String(year));
const hasYearTypes = (place) =>
  Object.keys(YEAR_PROPERTY_TYPES).every((key) => {
    const rows = place.yearTypes?.[key];
    return (
      Array.isArray(rows) &&
      rows.length === facts.years.length &&
      rows.every(
        (row) =>
          Array.isArray(row) &&
          row.length === 2 &&
          Number.isInteger(row[1]) &&
          row[1] >= 0 &&
          (row[1] === 0 ? row[0] === null : Number.isFinite(row[0])),
      )
    );
  });

function priceHistoryRows(area, type) {
  return facts.years.map(([year, city, sales], i) => {
    const [boroughPrice, boroughCount] = type === "all" ? [city, sales] : facts.yearTypes[type][i];
    const [price, count] = area ? (type === "all" ? area.x.years[i] : area.x.yearTypes[type][i]) : [boroughPrice, boroughCount];
    return [yearLabel(year), price, count, area ? boroughPrice : null, area ? boroughCount : undefined];
  });
}

function priceHistoryChart(area, type = "all", typed = false) {
  const title = "Typical sold price by year" + (type === "all" ? "" : ` · ${YEAR_PROPERTY_TYPES[type]}`);
  return trend(priceHistoryRows(area, type), {
    title,
    write: money,
    tick: (n) => (n ? `£${number(n / 1000)}k` : "£0"),
    step: 25000,
    compare: !!area,
    compareCount: !!area && typed,
    note: `${WHEN.salesYearNote}The mix of homes sold changes each year.${typed ? " These are transaction medians, not a house price index." : ""}${area ? " A few sales can move a year’s price a lot. Gaps mean no sales." : ""}`,
  });
}

function priceHistory(area) {
  const rows = priceHistoryRows(area, "all");
  if (area && rows.every(([, price]) => price === null)) return '<p class="cap">No standard sales were recorded in any year.</p>';
  const local = area ? area.x : facts;
  if (!hasYearTypes(facts) || !hasYearTypes(local)) return priceHistoryChart(area);
  const keys = Object.keys(YEAR_PROPERTY_TYPES);
  const composition = [...facts.years]
    .map(([year], i) => [yearLabel(year), ...keys.map((key) => number(local.yearTypes[key][i][1]))])
    .reverse();
  return `<div class="price-history" data-area="${area ? esc(area.c) : ""}">
    <div class="show"><label for="year-price-type">Property type for annual prices</label><select id="year-price-type">
      <option value="all">All property types</option>${keys.map((key) => `<option value="${key}">${YEAR_PROPERTY_TYPES[key]}</option>`).join("")}</select></div>
    <div class="price-history-chart">${priceHistoryChart(area, "all", true)}</div>
    <details class="more sale-composition"><summary>Sales by property type</summary><div class="wide" role="region" aria-label="Annual sale counts by property type" tabindex="0">${grid(["Year", ...Object.values(YEAR_PROPERTY_TYPES)], composition)}</div></details>
  </div>`;
}

const capital = (word) => word[0].toUpperCase() + word.slice(1);
function trend(
  rows,
  {
    title,
    write,
    tick,
    step,
    compare = false,
    compareCount = false,
    note = "",
    counts = "Entries and exits",
    period = "year",
    detailHeader = "Sales",
    detailReading = (n) => `${number(n)} standard ${n === 1 ? "sale" : "sales"}`,
  },
) {
  const last = rows.length - 1;
  const latest = rows.findLastIndex(([, v]) => v !== null);
  // Open on the latest local figure, or the latest reporting year if this type has no sales.
  const start = latest < 0 ? (compareCount ? last : 0) : latest;
  const detail = rows.some((r) => r[2] !== undefined);
  const price = detail && detailHeader === "Sales";
  const max = Math.max(...rows.flatMap(([, v, , city]) => [v || 0, city || 0]));
  const top = Math.max(1, Math.ceil(max / (step * 4))) * step * 4;
  const x = (i) => (100 * i) / last;
  const y = (v) => 100 * (1 - v / top);
  const point = (value, i) => `<i class="point" data-at="${i}" style="left:${x(i)}%;top:${y(value)}%"></i>`;
  const line = (at, cls) => {
    let path = "",
      points = "";
    rows.forEach((r, i) => {
      if (r[at] === null) return;
      path += `${i && rows[i - 1][at] !== null ? "L" : "M"}${x(i)} ${y(r[at])} `;
      points += point(r[at], i);
    });
    return `<div class="trace ${cls}"><svg viewBox="0 0 100 100" preserveAspectRatio="none">
      <path d="${path}" vector-effect="non-scaling-stroke" fill="none"/></svg>${points}</div>`;
  };
  const guides = [0, 1, 2, 3, 4]
    .map((i) => `<span class="guide" style="bottom:${25 * i}%"><span>${tick((top * i) / 4)}</span></span>`)
    .join("");
  const labels = [0, Math.round(last / 3), Math.round((2 * last) / 3), last]
    .map((i) => `<span style="left:${x(i)}%">${String(rows[i][0]).replace("Jan–Sep ", "")}</span>`)
    .join("");
  const item = ([year, value, sales, city, citySales], i) =>
    `<p class="reading" ${i === start ? "" : "hidden"}>
      <span>${compare ? '<i aria-hidden="true"></i>Here ' : ""}<b>${value === null ? "No sales" : write(value)}</b>
        ${detail && sales != null ? `<small> · ${detailReading(sales)}</small>` : ""}</span>
      ${compare ? `<span><i aria-hidden="true"></i>${borough.name} <b>${city === null ? "No sales" : write(city)}</b>${compareCount ? `<small> · ${number(citySales)} standard ${citySales === 1 ? "sale" : "sales"}</small>` : ""}</span>` : ""}</p>`;
  const tableRow = ([year, value, sales, city, citySales]) =>
    `<tr><th scope="row">${year}</th><td>${value === null ? "No sales" : write(value)}</td>${
      detail ? `<td>${sales == null ? "Not available" : number(sales)}</td>` : ""
    }${compare ? `<td>${city === null ? "No sales" : write(city)}</td>` : ""}${compareCount ? `<td>${number(citySales)}</td>` : ""}</tr>`;
  const options = rows.map(([year], i) => `<option value="${i}"${i === start ? " selected" : ""}>${year}</option>`).join("");
  return `<figure class="trend">
    <figcaption><span>${title}</span><label><span class="hide">${capital(period)} for ${title.toLowerCase()}</span><select>${options}</select></label></figcaption>
    <div class="readings" aria-live="polite" aria-atomic="true">${rows.map(item).join("")}</div>
    <div class="plot" aria-hidden="true">${guides}<i class="cursor"></i>${compare ? line(3, "baseline") : ""}${line(1, "primary")}
      <div class="ticks">${labels}</div></div>
    ${note ? `<p class="cap">${note}</p>` : ""}
    <details><summary>Figures for every ${period}</summary><table>
      <thead><tr><th scope="col">${capital(period)}</th><th scope="col">${price ? "Typical price" : counts}</th>
        ${detail ? `<th scope="col">${detailHeader}</th>` : ""}${compare ? `<th scope="col">${borough.name}</th>` : ""}${compareCount ? `<th scope="col">${borough.name} sales</th>` : ""}</tr></thead>
      <tbody>${[...rows].reverse().map(tableRow).join("")}</tbody></table></details></figure>`;
}

function bindTrend(chart) {
  const picker = $("select", chart);
  const plot = $(".plot", chart);
  const readings = chart.querySelectorAll(".reading");
  const choose = (i) => {
    picker.selectedIndex = i;
    readings.forEach((p, j) => {
      p.hidden = i !== j;
    });
    $(".cursor", chart).style.left = `${(i / (readings.length - 1)) * 100}%`;
    plot.querySelectorAll(".point").forEach((p) => p.classList.toggle("chosen", +p.dataset.at === i));
  };
  picker.onchange = () => choose(picker.selectedIndex);
  plot.onclick = (e) => {
    const box = plot.getBoundingClientRect();
    const at = Math.max(0, Math.min(1, (e.clientX - box.left) / box.width));
    choose(Math.round(at * (readings.length - 1)));
  };
  choose(picker.selectedIndex);
}

function bindTrends(el) {
  el.querySelectorAll(".trend").forEach(bindTrend);
  el.querySelectorAll(".price-history").forEach((history) => {
    const typePicker = $("#year-price-type", history);
    const chart = $(".price-history-chart", history);
    const area = history.dataset.area ? core.areas.find((a) => a.c === history.dataset.area) : null;
    if (history.dataset.area && !area) return;
    typePicker.onchange = () => {
      const index = $("select", chart).selectedIndex;
      const opened = $("details", chart).open;
      chart.innerHTML = priceHistoryChart(area, typePicker.value, true);
      $("select", chart).selectedIndex = index;
      $("details", chart).open = opened;
      bindTrend($(".trend", chart));
    };
  });
}
