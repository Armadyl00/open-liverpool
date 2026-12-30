/* Annual observations. The line breaks where a year had no sales. All values also appear in the table. */
function priceHistory(area) {
  const rows = facts.years.map(([year, city, sales], i) => {
    const [price, count] = area ? area.x.years[i] : [city, sales];
    return [year === WHEN.salesYear ? WHEN.salesYearLabel : String(year), price, count, area ? city : null];
  });
  if (area && rows.every(([, price]) => price === null)) return '<p class="cap">No standard sales were recorded in any year.</p>';
  return trend(rows, {
    title: "Typical sold price by year",
    write: money,
    tick: (n) => (n ? `£${number(n / 1000)}k` : "£0"),
    step: 25000,
    compare: !!area,
    note: `${WHEN.salesYearNote}The mix of homes sold changes each year.${area ? " A few sales can move a year’s price a lot. Gaps mean no sales." : ""}`,
  });
}

const capital = (word) => word[0].toUpperCase() + word.slice(1);
function trend(rows, { title, write, tick, step, compare = false, note = "", counts = "Entries and exits", period = "year" }) {
  const last = rows.length - 1;
  const start = Math.max(
    0,
    rows.findLastIndex(([, v]) => v !== null),
  ); // opens on the latest year with a figure
  const price = rows[0][2] !== undefined;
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
  const item = ([year, value, sales, city], i) =>
    `<p class="reading" ${i === start ? "" : "hidden"}>
      <span>${compare ? '<i aria-hidden="true"></i>Here ' : ""}<b>${value === null ? "No sales" : write(value)}</b>
        ${price ? `<small> · ${number(sales)} standard ${sales === 1 ? "sale" : "sales"}</small>` : ""}</span>
      ${compare ? `<span><i aria-hidden="true"></i>${borough.name} <b>${write(city)}</b></span>` : ""}</p>`;
  const tableRow = ([year, value, sales, city]) =>
    `<tr><th scope="row">${year}</th><td>${value === null ? "No sales" : write(value)}</td>${
      price ? `<td>${number(sales)}</td>` : ""
    }${compare ? `<td>${write(city)}</td>` : ""}</tr>`;
  const options = rows.map(([year], i) => `<option value="${i}"${i === start ? " selected" : ""}>${year}</option>`).join("");
  return `<figure class="trend">
    <figcaption><span>${title}</span><label><span class="hide">${capital(period)} for ${title.toLowerCase()}</span><select>${options}</select></label></figcaption>
    <div class="readings" aria-live="polite" aria-atomic="true">${rows.map(item).join("")}</div>
    <div class="plot" aria-hidden="true">${guides}<i class="cursor"></i>${compare ? line(3, "baseline") : ""}${line(1, "primary")}
      <div class="ticks">${labels}</div></div>
    ${note ? `<p class="cap">${note}</p>` : ""}
    <details><summary>Figures for every ${period}</summary><table>
      <thead><tr><th scope="col">${capital(period)}</th><th scope="col">${price ? "Typical price" : counts}</th>
        ${price ? '<th scope="col">Sales</th>' : ""}${compare ? `<th scope="col">${borough.name}</th>` : ""}</tr></thead>
      <tbody>${[...rows].reverse().map(tableRow).join("")}</tbody></table></details></figure>`;
}

function bindTrends(el) {
  el.querySelectorAll(".trend").forEach((chart) => {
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
  });
}
