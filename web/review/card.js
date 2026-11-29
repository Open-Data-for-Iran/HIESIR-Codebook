/* The decision card of notebooks/review_changes.py (anywidget).
 *
 * model.get("cards"): one object per decision, as
 * hiesir_codebook.review.Context.detail() makes it. Each card shows the two
 * sides (the words a label gained or lost marked), the usage of each side by
 * year, the neighbours before and after the change, the printed rows and the
 * note. Plain DOM and SVG, no dependencies.
 */

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const MEASURES = {
  share: { title: "Share of expenditure", unit: "% of expenditure", fmt: v => (v >= 1 ? v.toFixed(2) : v >= 0.01 ? v.toFixed(3) : v.toPrecision(2)) + "%" },
  households: { title: "Households", unit: "households", fmt: v => Math.round(v).toLocaleString("en") },
};
const PERIOD = { month: "last month", "12_months": "last 12 months" };
const times = f => (f >= 1 ? `×${f}` : `÷${Math.round(1 / f)}`);
const VERDICT = { "fits": "ok", "does not fit": "bad", "too few": "warn", "no data": "warn" };

/* the label with the words it gained or lost marked; a run of marked words
   (a phrase: «نظایر آن») is one mark */
function words(ws, role) {
  const cls = role === "from" ? "lost" : "gained";
  const tip = role === "from" ? "not in the label after the change" : "not in the label before the change";
  const out = [];
  let run = [];
  const flush = () => { if (run.length) out.push(`<mark class="${cls}" title="${tip}">${run.map(esc).join(" ")}</mark>`); run = []; };
  for (const [w, mark] of ws) { if (mark) run.push(w); else { flush(); out.push(esc(w)); } }
  flush();
  return out.join(" ");
}

function side(list, role) {
  return list.map(s => `
    <div class="rv-side-item">
      <div class="rv-side-id"><code>${esc(s.code)}</code><span class="rv-yrs">${esc(s.years)}</span>${s.recall ? `<span class="rv-recall" title="the recall period printed over its section">${esc(PERIOD[s.recall] || s.recall)}</span>` : ""}</div>
      <div class="rv-fa" dir="rtl">${words(s.words || [], role)}</div>
    </div>`).join("");
}

/* the usage chart: one line per series in its own years, the sum of each
   side (share only: households do not add up), the rest of the code group
   scaled to meet the "from" side in the year before the change */
function chart(card, measure) {
  const u = card.usage, m = MEASURES[measure];
  const years = u.years, n = years.length;
  const W = 760, H = 240, L = 58, R = 14, T = 14, B = 30;
  const x = i => L + (i * (W - L - R)) / (n - 1);
  const lines = u.lines.map(l => ({ ...l, v: l[measure] }));
  const sum = role => {
    const ls = lines.filter(l => l.role === role);
    if (ls.length < 2 || !u.summable.includes(measure)) return null;
    return years.map((_, i) => { const vs = ls.map(l => l.v[i]).filter(v => v != null); return vs.length ? vs.reduce((a, b) => a + b, 0) : null; });
  };
  const sums = { from: sum("from"), to: sum("to") };
  const bi = years.indexOf(card.before), ci = years.indexOf(card.year);
  // the group line, scaled to the "from" side (or the "to" side) next to the change
  let group = null;
  if (u.group && u.group[measure]) {
    const g = u.group[measure];
    const anchor = (role, i) => { const s = sums[role]; if (s && s[i] != null) return s[i]; const vs = lines.filter(l => l.role === role).map(l => l.v[i]).filter(v => v != null); return vs.length ? vs.reduce((a, b) => a + b, 0) : null; };
    let k = null;
    if (g[bi] && anchor("from", bi) != null) k = anchor("from", bi) / g[bi];
    else if (g[ci] && anchor("to", ci) != null) k = anchor("to", ci) / g[ci];
    if (k) group = g.map(v => (v == null ? null : v * k));
  }
  // another recall period: the households before (summed over the sources,
  // as the evidence counts them), times its factor, are roughly what the new
  // period would count for an item bought once a year
  const f = measure === "households" ? card.recall_factor : null;
  const before = lines.filter(l => l.role === "from");
  const adjusted = f ? years.map((_, i) => { const vs = before.map(l => l.v[i]).filter(v => v != null); return vs.length ? vs.reduce((a, b) => a + b, 0) * f : null; }) : null;
  const all = [...lines.flatMap(l => l.v), ...(adjusted || []), ...(sums.from || []), ...(sums.to || []), ...(group || [])].filter(v => v != null);
  if (!all.length) return `<div class="rv-empty">No ${m.unit} for these codes in data/code_usage.csv.</div>`;
  const top = Math.max(...all) * 1.1 || 1;
  const y = v => T + (H - T - B) * (1 - v / top);
  const path = vs => {
    let d = "", pen = false;
    vs.forEach((v, i) => { if (v == null) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; });
    return d;
  };
  let svg = `<svg viewBox="0 0 ${W} ${H}" class="rv-chart" role="img" aria-label="${esc(m.title)} by year">`;
  // the change: the band between the year before and the year of it
  if (bi >= 0 && ci >= 0) svg += `<rect class="rv-band" x="${x(bi)}" y="${T}" width="${Math.max(2, x(ci) - x(bi))}" height="${H - T - B}"/><text class="rv-band-t" x="${(x(bi) + x(ci)) / 2}" y="${T + 11}" text-anchor="middle">change</text>`;
  for (let k = 0; k <= 4; k++) {
    const v = (top / 1.1) * (k / 4), yy = y(v);
    svg += `<line class="rv-grid" x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}"/><text class="rv-tick" x="${L - 6}" y="${yy + 3}" text-anchor="end">${esc(m.fmt(v))}</text>`;
  }
  years.forEach((yr, i) => { if (i % 2 === 0 || i === ci) svg += `<text class="rv-tick${i === ci ? " rv-tick-c" : ""}" x="${x(i)}" y="${H - 10}" text-anchor="middle">${String(yr).slice(2)}</text>`; });
  if (group) svg += `<path class="rv-l rv-group" d="${path(group)}"/>`;
  const roleN = { from: 0, to: 0 };
  lines.forEach(l => {
    const k = roleN[l.role]++;
    svg += `<path class="rv-l rv-${l.role}${k ? " rv-alt" + Math.min(k, 3) : ""}${sums[l.role] ? " rv-part" : ""}" d="${path(l.v)}"/>`;
    l.v.forEach((v, i) => { if (v != null) svg += `<circle class="rv-pt rv-${l.role}" cx="${x(i)}" cy="${y(v)}" r="2.4"/>`; });
  });
  for (const role of ["from", "to"]) if (sums[role]) svg += `<path class="rv-l rv-${role} rv-sum" d="${path(sums[role])}"/>`;
  if (adjusted) svg += `<path class="rv-l rv-adj" d="${path(adjusted)}"/>`;
  // a column per year with every value, for the hover tooltip
  years.forEach((yr, i) => {
    const rows = lines.filter(l => l.v[i] != null).map(l => `${l.role === "from" ? "before" : "after"} ${l.name}: ${m.fmt(l.v[i])}`);
    for (const role of ["from", "to"]) if (sums[role] && sums[role][i] != null) rows.push(`sum ${role === "from" ? "before" : "after"}: ${m.fmt(sums[role][i])}`);
    if (group && group[i] != null) rows.push(`rest of the code group (scaled): ${m.fmt(group[i])}`);
    if (adjusted && adjusted[i] != null) rows.push(`${before.length > 1 ? "sum before" : "before"} ${times(f)} (recall period): ${m.fmt(adjusted[i])}`);
    const w = (W - L - R) / (n - 1);
    svg += `<rect class="rv-hit" x="${x(i) - w / 2}" y="${T}" width="${w}" height="${H - T - B}"><title>${esc(yr + "\n" + (rows.join("\n") || "not asked"))}</title></rect>`;
  });
  svg += `</svg>`;
  const chips = [];
  const roleK = { from: 0, to: 0 };
  lines.forEach(l => { const k = roleK[l.role]++; chips.push(`<span class="rv-chip"><i class="rv-sw rv-${l.role}${k ? " rv-alt" + Math.min(k, 3) : ""}${sums[l.role] ? " rv-part" : ""}"></i>${esc(l.name)}</span>`); });
  for (const role of ["from", "to"]) if (sums[role]) chips.push(`<span class="rv-chip"><i class="rv-sw rv-${role} rv-sum"></i>sum ${role === "from" ? "before" : "after"}</span>`);
  if (group) chips.push(`<span class="rv-chip"><i class="rv-sw rv-group"></i>rest of the code group, scaled</span>`);
  if (adjusted) chips.push(`<span class="rv-chip"><i class="rv-sw rv-adj"></i>${before.length > 1 ? "sum before" : "before"} ${times(f)}, for the recall period</span>`);
  return svg + `<div class="rv-legend">${chips.join("")}</div>`;
}

/* the neighbours in blocks, each under the headers printed above it that
   year (levels 2, 3, 4), so the reader sees where on the form they are */
function neighbours(card) {
  const row = r => `
        <div class="rv-nb rv-nb-${esc(r.side || "none")}">
          <code>${esc(r.code)}</code>
          <span class="rv-fa" dir="rtl">${esc(r.label)}</span>
          ${r.status ? `<span class="rv-tag rv-tag-${esc(r.status)}">${esc(r.status)}</span>` : ""}
        </div>`;
  const head = path => `
        <div class="rv-blk-h" dir="rtl">${path.map(([code, label], i) =>
          `<span class="rv-crumb${i === path.length - 1 ? " rv-crumb-last" : ""}"><code>${esc(code)}</code> <span class="rv-fa">${esc(label)}</span></span>`).join('<span class="rv-sep">/</span>')}</div>`;
  const col = (title, blocks) => `
    <div><div class="rv-sub">${esc(title)}</div>
      ${blocks.length ? blocks.map(b => `<div class="rv-blk">${head(b.path)}${b.items.map(row).join("")}</div>`).join("") : `<div class="rv-empty">none</div>`}
    </div>`;
  return `<div class="rv-nbs">${col(`${card.before}, the year before`, card.neighbours.before)}${col(`${card.year}, the year of the change`, card.neighbours.after)}</div>`;
}

/* the rows as printed: before the change on the left, after it on the
   right, as the sides at the top of the card */
function printed(card) {
  if (![...card.from, ...card.to].some(s => s.crop)) return `<div class="rv-empty">No printed page: the PDFs are not in data/pdf/ (uv run hiesir-codebook pdfs download).</div>`;
  const shot = s => s.crop
    ? `<figure><img src="${s.crop}" alt="${esc(s.code)} as printed in ${s.crop_year}"><figcaption><code>${esc(s.code)}</code> as printed in ${esc(s.crop_year)}</figcaption></figure>`
    : `<div class="rv-empty"><code>${esc(s.code)}</code>: not on a printed page in ${esc(s.crop_year)}</div>`;
  const col = (title, list) => `<div class="rv-crop-col"><div class="rv-sub">${esc(title)}</div>${list.map(shot).join("")}</div>`;
  return `<div class="rv-crops">${col(`before · ${card.before}`, card.from)}<div class="rv-arrow">→</div>${col(`after · ${card.year}`, card.to)}</div>`;
}

function card(c, measure) {
  const v = c.verdict ? `<span class="rv-pill rv-${VERDICT[c.verdict] || "warn"}" title="the household evidence">${esc(c.verdict)}${c.ratio != null ? ` · x${c.ratio}` : ""}</span>` : "";
  const hasHH = c.usage.lines.some(l => l.households.some(v => v != null));
  return `
  <article class="rv-card" data-key="${esc(c.key)}">
    <header class="rv-head">
      <b>${esc(c.year)}</b>
      <span class="rv-pill rv-d-${esc(c.decision)}">${esc(c.decision)}</span>
      <span class="rv-pill">${esc(c.type)}</span>
      ${c.detail ? `<span class="rv-pill">${esc(c.detail)}</span>` : ""}
      ${c.recall_factor ? `<span class="rv-pill rv-warn" title="another recall period after the change: household counts are not comparable as they are">recall ${esc(PERIOD[c.from.find(s => s.recall)?.recall] || "")} → ${esc(PERIOD[c.to.find(s => s.recall)?.recall] || "")}</span>` : ""}
      ${v}
      ${c.confidence != null ? `<span class="rv-pill ${c.confidence < 0.7 ? "rv-bad" : c.confidence < 0.85 ? "rv-warn" : ""}" title="how sure the deciding agent is of its judgment">confidence ${Number(c.confidence).toFixed(2)}</span>` : ""}
      <span class="rv-pill ${c.checked ? "rv-ok" : "rv-todo"}">${c.checked ? "approved" : "to review"}</span>
      <span class="rv-key">${esc(c.key)}</span>
    </header>
    <div class="rv-sides">
      <div>${side(c.from, "from")}</div><div class="rv-arrow">→</div><div>${side(c.to, "to")}</div>
    </div>
    ${c.replaces ? `<div class="rv-replaces"><span class="rv-sub">Replaces the code's suggestions</span>${c.replaces.split("; ").map(x => `<code>${esc(x)}</code>`).join("")}</div>` : ""}
    <section>
      <div class="rv-sec-h"><span class="rv-sub">Usage by year</span>
        <span class="rv-tabs">
          <button data-m="share" class="${measure === "share" ? "on" : ""}">share of expenditure</button>
          <button data-m="households" class="${measure === "households" ? "on" : ""}" ${hasHH ? "" : "disabled title='households do not add up over a group'"}>households</button>
        </span></div>
      <div class="rv-chart-box">${chart(c, measure)}</div>
      <p class="rv-hint">${measure === "share" ? "Shares add up: after a merge the share after should come near the sum before; a broadened label steps up, a narrowed one down." : "Households do not add up: one household reports several codes, so a merged item has fewer than the sum of its parts."}${measure === "households" && c.recall_factor ? ` The recall period changes here: expect the households to move by up to ${times(c.recall_factor)} (the dashed line), all of it for an item bought once a year, little for one bought every month.` : ""}</p>
    </section>
    <section><div class="rv-sub rv-sec-t">Neighbours under the same headers</div>${neighbours(c)}</section>
    <section><div class="rv-sub rv-sec-t">As printed</div>${printed(c)}</section>
    <div class="rv-note" dir="ltr">${esc(c.note)}</div>
    <div class="rv-agent">decided by ${esc(c.agent)}${c.confidence != null ? `, confidence ${Number(c.confidence).toFixed(2)}` : ""}</div>
  </article>`;
}

/* households first: they tell most about one item; shares where there are
   none (a group change: households do not add up over a group) */
const defaultMeasure = c => (c.usage.lines.some(l => l.households.some(v => v != null)) ? "households" : "share");

function render({ model, el }) {
  el.classList.add("rv-root");
  const measure = new Map(); // card key -> measure picked
  const draw = () => {
    const cards = model.get("cards") || [];
    el.innerHTML = cards.length
      ? cards.map(c => card(c, measure.get(c.key) || defaultMeasure(c))).join("")
      : `<div class="rv-empty rv-pick">Select decisions in the table to judge them here: their usage by year, their neighbours and the printed rows.</div>`;
  };
  el.addEventListener("click", e => {
    const b = e.target.closest("button[data-m]");
    if (!b || b.disabled) return;
    const key = b.closest(".rv-card").dataset.key, c = (model.get("cards") || []).find(c => c.key === key);
    measure.set(key, b.dataset.m);
    b.closest(".rv-card").querySelector(".rv-chart-box").innerHTML = chart(c, b.dataset.m);
    b.parentElement.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
    b.closest("section").querySelector(".rv-hint").textContent = b.dataset.m === "share"
      ? "Shares add up: after a merge the share after should come near the sum before; a broadened label steps up, a narrowed one down."
      : "Households do not add up: one household reports several codes, so a merged item has fewer than the sum of its parts.";
  });
  model.on("change:cards", draw);
  draw();
}

export default { render };
