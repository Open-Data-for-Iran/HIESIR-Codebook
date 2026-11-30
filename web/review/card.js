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
const VERDICT = { "fits": "ok", "does not fit": "bad", "too few": "warn", "no data": "warn", "partly": "warn" };
// what the verdict judges: the households (an item change) or the content (a group header change)
const EVIDENCE = c => (c.siblings ? "how much of the one header goes on under the other" : "the household evidence");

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
      <div class="rv-side-id"><code>${esc(s.code)}</code><span class="rv-yrs">${esc(s.years)}</span>${s.recall ? `<span class="rv-recall" title="the recall period printed over its section">${esc(PERIOD[s.recall] || s.recall)}</span>` : ""}${s.printed && s.printed !== "true" ? `<span class="rv-made" title="the questionnaire does not print this header: it is made from its items' prefixes, with the label of the header above">${s.printed === "false" ? "made" : `printed ${esc(s.printed)}`}</span>` : ""}</div>
      <div class="rv-fa" dir="rtl">${words(s.words || [], role)}</div>
    </div>`).join("");
}

/* the usage chart: a side of several series is drawn as their sum, with
   parts on stacked under it as areas, one per series in its own years
   (households do not add up: their sum is an upper bound); the rest of the
   code group scaled to meet the "from" side in the year before the change */
function chart(card, measure, parts) {
  const u = card.usage, m = MEASURES[measure];
  const years = u.years, n = years.length;
  const W = 760, H = 240, L = 58, R = 14, T = 14, B = 30;
  const x = i => L + (i * (W - L - R)) / (n - 1);
  const lines = u.lines.map(l => ({ ...l, v: l[measure] }));
  const sum = role => {
    const ls = lines.filter(l => l.role === role);
    if (ls.length < 2) return null;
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
  const all = [...lines.flatMap(l => l.v), ...(sums.from || []), ...(sums.to || []), ...(group || [])].filter(v => v != null);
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
  // coloured by the household evidence: fits, does not fit, too few to tell
  const fit = VERDICT[card.verdict] || "";
  const fitTip = card.verdict ? `${EVIDENCE(card)}: ${card.verdict}${card.evidence_text ? ` (${card.evidence_text})` : ""}` : "the change";
  if (bi >= 0 && ci >= 0) svg += `<rect class="rv-band${fit ? " rv-band-" + fit : ""}" x="${x(bi)}" y="${T}" width="${Math.max(2, x(ci) - x(bi))}" height="${H - T - B}"><title>${esc(fitTip)}</title></rect><text class="rv-band-t${fit ? " rv-band-" + fit : ""}" x="${(x(bi) + x(ci)) / 2}" y="${T + 11}" text-anchor="middle">change</text>`;
  for (let k = 0; k <= 4; k++) {
    const v = (top / 1.1) * (k / 4), yy = y(v);
    svg += `<line class="rv-grid" x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}"/><text class="rv-tick" x="${L - 6}" y="${yy + 3}" text-anchor="end">${esc(m.fmt(v))}</text>`;
  }
  years.forEach((yr, i) => { if (i % 2 === 0 || i === ci) svg += `<text class="rv-tick${i === ci ? " rv-tick-c" : ""}" x="${x(i)}" y="${H - 10}" text-anchor="middle">${String(yr).slice(2)}</text>`; });
  // parts on: each side of several series as stacked areas, one band per
  // series in the order of the side, the sum their top
  if (parts) for (const role of ["from", "to"]) {
    const s = sums[role];
    if (!s) continue;
    let base = s.map(v => (v == null ? null : 0));
    lines.filter(l => l.role === role).forEach((l, k) => {
      const upper = base.map((b, i) => (b == null ? null : b + (l.v[i] || 0)));
      // one closed shape per run of years the side is asked in
      let d = "", run = [];
      const close = () => {
        if (!run.length) return;
        d += run.map((i, j) => `${j ? "L" : "M"}${x(i).toFixed(1)},${y(upper[i]).toFixed(1)}`).join("")
          + run.slice().reverse().map(i => `L${x(i).toFixed(1)},${y(base[i]).toFixed(1)}`).join("") + "Z";
        run = [];
      };
      upper.forEach((v, i) => { if (v == null) close(); else run.push(i); });
      close();
      svg += `<path class="rv-area rv-${role} rv-area${Math.min(k, 7)}" d="${d}"><title>${esc(l.name)}</title></path>`;
      base = upper;
    });
  }
  if (group) svg += `<path class="rv-l rv-group" d="${path(group)}"/>`;
  lines.forEach((l, k) => {
    if (sums[l.role]) return;
    svg += `<path class="rv-l rv-${l.role}" d="${path(l.v)}"/>`;
    l.v.forEach((v, i) => { if (v != null) svg += `<circle class="rv-pt rv-${l.role}" cx="${x(i)}" cy="${y(v)}" r="2.4"/>`; });
  });
  for (const role of ["from", "to"]) {
    const s = sums[role];
    if (!s) continue;
    svg += `<path class="rv-l rv-${role}" d="${path(s)}"/>`;
    s.forEach((v, i) => { if (v != null) svg += `<circle class="rv-pt rv-${role}" cx="${x(i)}" cy="${y(v)}" r="2.4"/>`; });
  }
  // across the change: the "from" side in the year before to the "to" side in
  // the year of it (each its sum, or its one series), dotted
  if (bi >= 0 && ci >= 0) {
    const end = (role, i) => { if (sums[role]) return sums[role][i]; const ls = lines.filter(l => l.role === role); return ls.length === 1 ? ls[0].v[i] : null; };
    const a = end("from", bi), b = end("to", ci);
    if (a != null && b != null) svg += `<path class="rv-l rv-bridge${fit ? " rv-band-" + fit : ""}" d="M${x(bi).toFixed(1)},${y(a).toFixed(1)}L${x(ci).toFixed(1)},${y(b).toFixed(1)}"/>`;
  }
  // a column per year with every value, for the hover tooltip
  years.forEach((yr, i) => {
    const rows = lines.filter(l => l.v[i] != null).map(l => `${l.role === "from" ? "before" : "after"} ${l.name}: ${m.fmt(l.v[i])}`);
    for (const role of ["from", "to"]) if (sums[role] && sums[role][i] != null) rows.push(`sum ${role === "from" ? "before" : "after"}: ${m.fmt(sums[role][i])}`);
    if (group && group[i] != null) rows.push(`rest of the code group (scaled): ${m.fmt(group[i])}`);
    const w = (W - L - R) / (n - 1);
    svg += `<rect class="rv-hit" x="${x(i) - w / 2}" y="${T}" width="${w}" height="${H - T - B}"><title>${esc(yr + "\n" + (rows.join("\n") || "not asked"))}</title></rect>`;
  });
  svg += `</svg>`;
  const chips = [];
  // each side's lines, then its sum: alone, or after its parts
  for (const role of ["from", "to"]) {
    const ls = lines.filter(l => l.role === role);
    if (!sums[role]) ls.forEach(l => chips.push(`<span class="rv-chip"><i class="rv-sw rv-${role}"></i>${esc(l.name)}</span>`));
    if (sums[role]) chips.push(`<span class="rv-chip"><i class="rv-sw rv-${role}"></i>sum ${role === "from" ? "before" : "after"}${parts ? "" : `: ${ls.length > 3 ? `${esc(card[role].map(s => s.code).join(", "))}, its items` : esc(ls.map(l => l.name).join(" + "))}`}</span>`);
    if (sums[role] && parts) ls.forEach((l, k) => chips.push(`<span class="rv-chip"><i class="rv-swb rv-${role} rv-area${Math.min(k, 7)}"></i>${esc(l.name)}</span>`));
  }
  if (group) chips.push(`<span class="rv-chip"><i class="rv-sw rv-group"></i>rest of the ${card.siblings ? "header above" : "code group"}, scaled</span>`);
  return svg + `<div class="rv-legend">${chips.join("")}</div>`;
}

/* the neighbours in blocks, each under the headers printed above it that
   year (levels 2, 3, 4), so the reader sees where on the form they are */
function neighbours(card) {
  // a header of a side with several, and the items that go to or come from
  // it, share a colour (hue): a dot in the badge, an edge on the row
  const hue = k => `--h: var(--rv-hue${k % 6})`;
  const dots = r => (r.hues || []).map(k => `<i class="rv-dot" style="${hue(k)}"></i>`).join("");
  // the edge always says where the row goes or came from: one colour per
  // group on the other side, stacked when several; its own block's colour
  // when it names none
  const edge = (r, k) => {
    const ks = r.hues?.length ? r.hues : r.side && k != null ? [k] : [];
    if (!ks.length) return "";
    const n = ks.length;
    const stops = ks.map((h, i) => `var(--rv-hue${h % 6}) ${(i * 100) / n}% ${((i + 1) * 100) / n}%`).join(", ");
    return ` style="--edge: linear-gradient(${stops})"`;
  };
  const row = (r, k) => {
    const e = edge(r, k);
    return `
        <div class="rv-nb rv-nb-${esc(r.side || "none")}${e ? " rv-nb-hue" : ""}"${e}>
          <code>${esc(r.code)}</code>
          <span class="rv-fa" dir="rtl">${esc(r.label)}</span>
          ${r.status ? `<span class="rv-tag rv-tag-${esc(r.status)}">${dots(r)}${esc(r.tag || r.status)}</span>` : ""}
        </div>`;
  };
  const head = (path, k) => `
        <div class="rv-blk-h${k == null ? "" : " rv-blk-hue"}" dir="rtl"${k == null ? "" : ` style="${hue(k)}"`}>${k == null ? "" : `<i class="rv-dot rv-dot-lg" style="${hue(k)}"></i>`}${path.map(([code, label], i) =>
          `<span class="rv-crumb${i === path.length - 1 ? " rv-crumb-last" : ""}"><code>${esc(code)}</code> <span class="rv-fa">${esc(label)}</span></span>`).join('<span class="rv-sep">/</span>')}</div>`;
  const col = (title, blocks) => `
    <div><div class="rv-sub">${esc(title)}</div>
      ${blocks.length ? blocks.map(b => `<div class="rv-blk">${head(b.path, b.hue)}${b.items.map(r => row(r, b.hue)).join("")}</div>`).join("") : `<div class="rv-empty">none</div>`}
    </div>`;
  return `<div class="rv-nbs">${col(`${card.before}, the year before`, card.neighbours.before)}${col(`${card.year}, the year of the change`, card.neighbours.after)}</div>`;
}

/* a group header change: the other headers of its level under the same
   header one level up, the year before and the year of it, the sides marked */
function siblings(card) {
  const row = r => `
        <div class="rv-nb rv-nb-${esc(r.side || "none")}">
          <code>${esc(r.code)}</code>
          <span class="rv-fa" dir="rtl">${esc(r.label)}</span>
          <span></span>
        </div>`;
  const col = (title, rows) => `<div><div class="rv-sub">${esc(title)}</div>${rows.length ? rows.map(row).join("") : `<div class="rv-empty">none</div>`}</div>`;
  return `<div class="rv-nbs">${col(`${card.before}, the year before`, card.siblings.before)}${col(`${card.year}, the year of the change`, card.siblings.after)}</div>`;
}

/* a group header change: how much of each header the other covers */
/* what went where inside a header change: one row per flow, with how much
   of the header before went (of before) and how much of the one after came
   (of after); at most that where an item change also reaches other headers */
const FLOW = {
  moved: ["moved", "all of it, to all of it"],
  split_off: ["split off", "part of the one before, all of the one after"],
  merged_in: ["merged in", "all of the one before, part of the one after"],
  part: ["part", "part of the one before, part of the one after"],
};
function flows(c) {
  if (!c.flows?.length) return "";
  const dot = k => k == null ? `<i class="rv-dot rv-dot-none"></i>` : `<i class="rv-dot" style="--h: var(--rv-hue${k % 6})"></i>`;
  // 100% only when it is all of it, 0% only when none: 0.997 is 99%, 0.003 is <1%
  const pct = v => (v >= 1 ? "100%" : v <= 0 ? "0%" : v < 0.01 ? "<1%" : `${Math.min(99, Math.round(100 * v))}%`);
  const bar = (v, exact, k) => `<span class="rv-fl-bar" title="${exact ? "" : "at most: an item change also reaches other headers"}"><i style="width:${Math.max(2, Math.round(100 * v))}%;${k == null ? "" : `background: var(--rv-hue${k % 6})`}"></i></span><span class="rv-fl-pct">${exact ? "" : "≤ "}${pct(v)}</span>`;
  const rows = c.flows.map(f => `
      <div class="rv-fl${f.outside ? " rv-fl-out" : ""}">
        <span class="rv-fl-g">${dot(f.from_hue)}<code>${esc(f.from)}</code></span>
        <span class="rv-fl-arrow">→</span>
        <span class="rv-fl-g">${dot(f.to_hue)}<code>${esc(f.to)}</code></span>
        <span class="rv-fl-t" title="${esc(FLOW[f.type]?.[1] || "")}">${esc(FLOW[f.type]?.[0] || f.type)}${f.outside ? `<span class="rv-fl-o" title="${f.outside === "to" ? "the header after is in no side of this change" : "the header before is in no side of this change"}">${f.outside === "to" ? "leaves the change" : "comes from outside"}</span>` : ""}</span>
        <span class="rv-fl-s">${bar(f.from_share, f.exact, f.from_hue)}</span>
        <span class="rv-fl-s">${bar(f.to_share, f.exact, f.to_hue)}</span>
      </div>`).join("");
  return `<section><div class="rv-sub rv-sec-t">What went where</div>
    <div class="rv-fls">
      <div class="rv-fl rv-fl-h"><span>before</span><span></span><span>after</span><span>flow</span><span>of before</span><span>of after</span></div>${rows}
    </div>
    <p class="rv-hint">Each row is what went from one header to another: how much of the header before went (by its share of expenditure), and how much of the header after came from it. ≤: an item change also reaches other headers and does not say which item went where, so it is at most that.</p></section>`;
}

/* an alert: what a data user must know before comparing across its year,
   though the questionnaire's text does not show it; loud on purpose */
function alerts(c) {
  return (c.alerts || []).map(a => `
    <aside class="rv-alert" role="note">
      <div class="rv-alert-h"><span class="rv-alert-i" aria-hidden="true">!</span><span class="rv-alert-k">Alert ${esc(a.alert_id)} · ${esc(a.year)}</span></div>
      <div class="rv-alert-t">${esc(a.title_en)}</div>
      <div class="rv-alert-t rv-fa" dir="rtl">${esc(a.title_fa)}</div>
      <p>${esc(a.text_en).replace(/«([^»]*)»/g, '<bdi dir="rtl" class="rv-fa">«$1»</bdi>')}</p>
      <details><summary>فارسی</summary><p dir="rtl" class="rv-fa">${esc(a.text_fa)}</p></details>
      <div class="rv-alert-by">written by ${esc(a.agent)}, confidence ${esc(a.confidence)}${a.checked === "true" ? " · approved" : " · not yet approved"} · curated/5_results/alerts.csv</div>
    </aside>`).join("");
}

function coverage(c) {
  const e = c.evidence;
  if (!e) return "";
  const pct = v => (v == null ? "–" : `${Math.round(100 * v)}%`);
  return `<p class="rv-hint rv-cover">Of the header before, <b>${pct(e.from_cover)}</b> of its share goes on under the header after; of the header after, <b>${pct(e.to_cover)}</b> came from the header before (items carried as they are or through an item change, each side in its own year). One line going on: one side at least should be mostly the other; a part split off is all of the side after, a part merged in all of the side before.</p>`;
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

/* what to read in the chart for a measure */
const hint = (c, measure) => (measure === "share"
  ? (c.siblings
    ? "A header's share is that of its items; parts shows them, the largest seven each. A header going on as it is keeps its level; one that takes or gives items steps up or down by their share."
    : "Shares add up: after a merge the share after should come near the sum before; a broadened label steps up, a narrowed one down.")
  : "Households do not add up: one household reports several codes, so the sum of several codes counts some households twice, and a merged item has fewer than the sum of its parts.")
  + (c.recall_factor ? (measure === "households"
    ? ` The recall period changes here: households move with how often the item is bought, from ×1 for one paid every month to ${times(c.recall_factor)} for one bought once a year, so they say little; the share is the better guide.`
    : " The recall period changes here: shares are yearly whatever the period, so they hold where the item stayed the same; the other codes that changed period show how much they move anyway.") : "");

/* the other codes of the group whose recall period changed in the same
   year: how they took the new period, households and share after / before */
function peers(c) {
  const ps = c.recall_peers || [];
  if (!c.recall_factor) return "";
  const r = v => (v == null ? "–" : `×${v}`);
  // this change, read the same way: each side summed, after / before
  const u = c.usage, bi = u.years.indexOf(c.before), ci = u.years.indexOf(c.year);
  const own = m => {
    const at = (role, i) => { const vs = u.lines.filter(l => l.role === role).map(l => l[m][i]).filter(v => v != null); return vs.length ? vs.reduce((x, y) => x + y, 0) : null; };
    const a = at("from", bi), b = at("to", ci);
    return a && b != null ? Math.round((b / a) * 100) / 100 : null;
  };
  const mine = `<tr class="rv-own"><td colspan="2">this change</td><td class="rv-num">${r(own("share"))}</td><td class="rv-num">${r(own("households"))}</td></tr>`;
  const rows = mine + ps.map(p => `<tr><td><code>${esc(p.code)}</code></td><td class="rv-fa" dir="rtl">${esc(p.label)}</td><td class="rv-num">${r(p.share)}</td><td class="rv-num">${r(p.households)}</td></tr>`).join("");
  return `<div class="rv-peers"><div class="rv-sub">The rest of the group that changed recall period in ${esc(c.year)}</div>${ps.length
    ? `<table><thead><tr><th>code</th><th>item</th><th class="rv-num">share</th><th class="rv-num">households</th></tr></thead><tbody>${rows}</tbody></table><p class="rv-hint">After / before, as reported. Next to items like it, this one should move about as they do; a group of unlike items (a premium paid monthly, a policy bought once a year) tells less.</p>`
    : `<div class="rv-empty">No other code of the group changed recall period that year: nothing to compare with.</div>`}</div>`;
}

/* a side of several series: the chart can break its sum into parts */
const several = c => ["from", "to"].some(role => c.usage.lines.filter(l => l.role === role).length > 1);

function card(c, measure, parts) {
  const v = c.verdict ? `<span class="rv-pill rv-${VERDICT[c.verdict] || "warn"}" title="${esc(EVIDENCE(c))}">${esc(c.verdict)}${c.siblings ? (c.ratio != null ? ` · ${Math.round(100 * c.ratio)}%` : "") : c.evidence_text ? ` · ${esc(c.evidence_text)}` : ""}</span>` : "";
  const hasHH = c.usage.lines.some(l => l.households.some(v => v != null));
  return `
  <article class="rv-card" data-key="${esc(c.key)}">
    <header class="rv-head">
      <div class="rv-head-info">
      <b>${esc(c.year)}</b>
      <span class="rv-pill rv-d-${esc(c.decision)}">${esc(c.decision)}</span>
      <span class="rv-pill">${esc(c.type)}</span>
      ${c.detail ? `<span class="rv-pill">${esc(c.detail)}</span>` : ""}
      ${c.recall_factor ? `<span class="rv-pill rv-warn" title="another recall period after the change: household counts are not comparable as they are">recall ${esc(PERIOD[c.from.find(s => s.recall)?.recall] || "")} → ${esc(PERIOD[c.to.find(s => s.recall)?.recall] || "")}</span>` : ""}
      ${v}
      ${c.confidence != null ? `<span class="rv-pill ${c.confidence < 0.7 ? "rv-bad" : c.confidence < 0.85 ? "rv-warn" : ""}" title="how sure the deciding agent is of its judgment">confidence ${Number(c.confidence).toFixed(2)}</span>` : ""}
      <span class="rv-key">${esc(c.key)}</span>
      </div>
      <span class="rv-act">${c.checked
        ? `<span class="rv-done">✓ Approved</span><button class="rv-btn" data-decide="false">Take back</button>`
        : `<button class="rv-btn rv-btn-go" data-decide="true" title="writes checked = true for this decision in curated/">Approve</button>`}</span>
    </header>
    <div class="rv-sides">
      <div>${side(c.from, "from")}</div><div class="rv-arrow">→</div><div>${side(c.to, "to")}</div>
    </div>
    ${alerts(c)}
    ${coverage(c)}
    ${flows(c)}
    ${c.replaces ? `<div class="rv-replaces"><span class="rv-sub">Replaces the code's suggestions</span>${c.replaces.split("; ").map(x => `<code>${esc(x)}</code>`).join("")}</div>` : ""}
    <section>
      <div class="rv-sec-h"><span class="rv-sub">Usage by year</span>
        <span class="rv-ctl">${several(c) ? `
          <span class="rv-tabs"><button data-parts class="${parts ? "on" : ""}" aria-pressed="${parts}" title="a side of several codes: its sum alone, or each code under the sum">parts</button></span>` : ""}
          <span class="rv-tabs">
            <button data-m="share" class="${measure === "share" ? "on" : ""}">share of expenditure</button>
            <button data-m="households" class="${measure === "households" ? "on" : ""}" ${hasHH ? "" : "disabled title='households do not add up over a group'"}>households</button>
          </span>
        </span></div>
      <div class="rv-chart-box">${chart(c, measure, parts)}</div>
      <p class="rv-hint">${hint(c, measure)}</p>
      ${peers(c)}
    </section>
    ${c.siblings
      ? `<section><div class="rv-sub rv-sec-t">Its items, and what became of them</div>${neighbours(c)}</section>
    <section><div class="rv-sub rv-sec-t">The headers next to it</div>${siblings(c)}</section>`
      : `<section><div class="rv-sub rv-sec-t">Neighbours under the same headers</div>${neighbours(c)}</section>`}
    <section><div class="rv-sub rv-sec-t">As printed</div>${printed(c)}</section>
    <div class="rv-note" dir="ltr">${esc(c.note)}</div>
    <div class="rv-agent">decided by ${esc(c.agent)}${c.confidence != null ? `, confidence ${Number(c.confidence).toFixed(2)}` : ""}</div>  </article>`;
}

/* households first: they tell most about one item; shares where there are
   none (a group change: households do not add up over a group) or where the
   recall period changes (households move with it, yearly shares do not) */
const defaultMeasure = c => (!c.recall_factor && c.usage.lines.some(l => l.households.some(v => v != null)) ? "households" : "share");

function render({ model, el }) {
  el.classList.add("rv-root");
  const measure = new Map(); // card key -> measure picked
  const parts = new Set(); // card keys with the parts of their sums shown
  const draw = () => {
    const cards = model.get("cards") || [];
    el.innerHTML = cards.length
      ? cards.map(c => card(c, measure.get(c.key) || defaultMeasure(c), parts.has(c.key))).join("")
      : `<div class="rv-empty rv-pick">Select decisions in the table to judge them here: their usage by year, their neighbours and the printed rows.</div>`;
  };
  el.addEventListener("click", e => {
    // approve one decision, or take it back: Python writes it and sends the card back
    const d = e.target.closest("button[data-decide]");
    if (d) {
      d.disabled = true;
      model.set("decision", { key: d.closest(".rv-card").dataset.key, checked: d.dataset.decide === "true", at: Date.now() });
      model.save_changes();
      return;
    }
    const b = e.target.closest("button[data-m], button[data-parts]");
    if (!b || b.disabled) return;
    const key = b.closest(".rv-card").dataset.key, c = (model.get("cards") || []).find(c => c.key === key);
    if (b.hasAttribute("data-parts")) {
      if (parts.has(key)) parts.delete(key); else parts.add(key);
      b.classList.toggle("on", parts.has(key));
      b.setAttribute("aria-pressed", parts.has(key));
    } else {
      measure.set(key, b.dataset.m);
      b.parentElement.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
    }
    const m = measure.get(key) || defaultMeasure(c);
    b.closest(".rv-card").querySelector(".rv-chart-box").innerHTML = chart(c, m, parts.has(key));
    b.closest("section").querySelector(".rv-hint").textContent = hint(c, m);
  });
  model.on("change:cards", draw);
  draw();
}

export default { render };
