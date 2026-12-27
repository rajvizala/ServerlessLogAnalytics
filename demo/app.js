"use strict";
const element = id => document.getElementById(id);
const events = new Map(sample.accepted.map(row => [row.id, row]));
const range = element("range");
const severity = element("severity");
const play = element("play");

function render() {
  const hour = range.value.slice(0, 2);
  const visible = [...events.values()].filter(row =>
    row.time.startsWith(hour) && (!severity.value || row.severity === severity.value)
  ).sort((a, b) => b.time.localeCompare(a.time));
  element("count").textContent = visible.length + " matching events";
  const chart = element("chart");
  chart.replaceChildren();
  const bins = Array(hour ? 6 : 12).fill(0);
  const counts = {};
  const rows = element("rows");
  rows.replaceChildren();
  for (const row of visible) {
    const index = (Number(row.time.slice(0, 2)) - Number(hour || 14)) * 6 + Number(row.time[3]);
    bins[index]++;
    counts[row.severity] = (counts[row.severity] || 0) + 1;
    const line = document.createElement("div");
    line.className = "row";
    line.innerHTML = '<time></time><span></span><b></b>';
    line.children[0].textContent = row.time;
    line.children[1].textContent = row.service;
    line.children[2].textContent = row.severity;
    line.children[2].className = row.severity;
    rows.append(line);
  }
  if (!visible.length) rows.textContent = "No matching events";
  bins.forEach((count, index) => {
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.style.height = count * 10 + "%";
    const time = (Number(hour || 14) + Math.floor(index / 6)) + ":" + index % 6 + "0";
    const value = document.createElement("strong");
    value.textContent = count;
    bar.append(value);
    bar.title = time + " · " + count;
    if (index % (hour ? 2 : 3) === 0) {
      const label = document.createElement("small");
      label.textContent = time;
      bar.append(label);
    }
    chart.append(bar);
  });
  element("legend").textContent = Object.entries(counts)
    .map(([name, count]) => name + " " + count).join(" · ");
}

element("record").textContent = "Line " + sample.line + " · 15:57 UTC\ninventory · severity ERR";
play.onclick = () => {
  const before = events.size;
  const duplicate = events.has(sample.repair.id);
  if (!duplicate) events.set(sample.repair.id, sample.repair);
  element("state").textContent = "Batch recovered";
  element("explanation").textContent =
    "Inventory · 15:57 UTC · ERR corrected to ERROR";
  play.textContent = "Replay again";
  element("result").textContent = "Before " + before + " · After " + events.size +
    (duplicate ? " · 1 duplicate skipped" : " · 1 inserted");
  render();
};
range.onchange = severity.onchange = render;
element("reset").onclick = () => {
  events.delete(sample.repair.id);
  range.value = severity.value = "";
  element("details").open = false;
  element("state").textContent = "1 failed record";
  element("explanation").textContent =
    "One inventory event failed validation. Inspect the record to fix its severity.";
  element("result").textContent = "";
  play.textContent = "Correct & replay";
  render();
};
render();
