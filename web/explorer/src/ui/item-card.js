/* An item's page: where it sits, its code and years, how each year compares
 * with the reference year, the codes to use, the changes it came from and
 * went into, other items under its code, the corrections. An item is one
 * series: one code with one label. */
import { compare } from "../core/compare.js";
import { codesSnippet } from "../core/snippets.js";
import { code, esc, fat, gLink, locateBtns, seriesLink } from "./html.js";

export function createItemCard(ctx) {
  const { M, t, fa, pdfBase, pdfUrl, state: S } = ctx;
  const { yr, ylabel, ranges, ARROW } = ctx.fmt;
  const { relPills } = ctx.labels;
  const { verdictHtml, timelineHtml, tip } = ctx.timeline;

  /* the page of series sid as HTML; null when there is none */
  function render(sid) {
    const s = M.CH.get(sid);
    if (!s) return null;
    const R = ctx.refOf(s), cmp = compare(M, s, R);

    // the headings above it, each a link to its page
    const gs = s.groupsAt(R), sn = s.secAt(R);
    const above = gs.length ? gs.map(gi => M.nodeOfG[gi] ? gLink(M.nodeOfG[gi].id, esc(M.groupLabel(gi, R))) : esc(M.groupLabel(gi, R)))
      : s.path.map(p => esc(p[1]));
    let h = `<div class="crumbs fa">${[M.NODES.has(M.sectionId(sn, R)) ? gLink(M.sectionId(sn, R), esc(M.sectionTitle(sn, R))) : esc(M.sectionTitle(sn, R)), ...above].filter(Boolean).map(x => `<span>${x}</span>`).join("")}</div>`;
    h += `<div class="title fa">${esc(s.text)}${locateBtns(t)}</div>`;
    h += `<div class="ids">${code(s.code)} <span class="yrs">${ylabel(s)}</span>` +
      ` <span class="pill">${t.section(yr(s.secAt(R)))}</span> <span class="pill" title="${t.seriesId}">${esc(s.id)}</span></div>`;
    if (S.ref && !s.years.includes(S.ref)) h += `<div class="note">${t.cm.notInRef(yr(S.ref))}</div>`;

    // years asked but on no printed page: the codes come from a correction
    // (1383 section 2, copied from 1384 as that page of the PDF is blank)
    const np = M.YEARS.filter(y => { const e = cmp.get(y); return e && e.st !== null && e.set.every(x => !x.page.get(y)); });
    const why = [...new Set(np.flatMap(y => cmp.get(y).set.map(x => M.DATA.corrections.find(k =>
      +k.year === y && k.action === "add_section" && +k.description === x.secAt(y))).filter(Boolean)))];
    h += verdictHtml(cmp, R, t.cm.seenFrom, t.cm.st, np.length ? `<li class="np"><i class="sw np"></i>${t.cm.npLine(ranges(np))}${why.length ? ":" : "."}` +
      why.map(k => `<div class="why" dir="ltr">${esc(k.reason)}</div>`).join("") + `</li>` : "");

    // timeline: every year, following the changes away from the reference year
    const shown = M.YEARS.filter(y => { const e = cmp.get(y); return e && e.st !== null; });
    h += `<h3>${t.timeline}</h3>`;
    h += `<div class="pdfhint">${pdfBase && shown.some(y => cmp.get(y).set.some(x => x.page.get(y))) ? t.pdfHint : t.refHint}</div>`;
    h += timelineHtml(cmp, R, s.years, t.cm.st, (y, e) => ({ series: e ? e.set.filter(x => pdfUrl(x, y)) : [], tip: tip(y, e), np: np.includes(y) }));

    // codes to use, year by year
    const use = [];
    for (const y of M.YEARS) {
      const e = cmp.get(y);
      if (!e || e.st === null) continue;
      const k = e.st === "ref" ? 0 : e.st, codes = e.set.map(x => x.code).join(" + ");
      const last = use[use.length - 1];
      if (last && last.k === k && last.codes === codes && M.YEARS.indexOf(y) === M.YEARS.indexOf(last.ys[last.ys.length - 1]) + 1) last.ys.push(y);
      else use.push({ k, codes, ys: [y], e });
    }
    const py = codesSnippet(M.YEARS, cmp, `# HIESIR Codebook, series ${s.id}: the item as asked in ${R}`);
    h += `<h3>${t.cm.useTitle}</h3><div class="uses">` + use.map(u => `<div class="use"><span class="yrs">${ranges(u.ys)}</span>` +
      `<span class="codes">${u.k === 3 ? `<span class="muted">${esc(u.e.partial ? t.cm.partial(u.codes) : t.cm.inside(u.e.set.map(x => x.code).join(fa ? "، " : ", ")))}</span>` : u.codes.split(" + ").map(code).join(" + ")}</span>` +
      `<span class="st"><i class="sw s${u.k}"></i>${t.cm.st[u.k]}</span></div>`).join("") + `</div>` +
      `<div class="note">${t.cm.useNote(yr(R))}</div><button type="button" class="copy" data-copy="${esc(py)}">${t.cm.copy}</button>`;

    // the changes at its edges: relabeled, recoded, merged, split, regrouped
    const relBlock = r => {
      const side = ids => `<ul>${ids.map(i => { const x = M.CH.get(i); return x ? `<li class="${x === s ? "me" : ""}"><span class="cy">${x === s ? code(x.code) : seriesLink(x)}<span class="yrs">${ylabel(x)}</span></span>${fat(x.text)}</li>` : ""; }).join("")}</ul>`;
      return `<div class="rel"><div class="hd"><b>${yr(r.year)}</b> ${relPills(r)}</div><div class="sides">${side(r.from)}<span class="arrow">${ARROW}</span>${side(r.to)}</div>` +
        (r.note ? `<details class="note"><summary>${t.evidence}</summary>${esc(r.note)}</details>` : "") + `</div>`;
    };
    const before = s.ins.filter(r => !r.from.includes(s.id)), after = s.outs.filter(r => !r.to.includes(s.id));
    const through = s.ins.filter(r => r.from.includes(s.id));
    if (before.length) h += `<h3>${t.cameFrom}</h3>` + before.map(relBlock).join("");
    if (after.length) h += `<h3>${t.wentInto}</h3>` + after.map(relBlock).join("");
    if (through.length) h += `<h3>${t.tookIn}</h3>` + through.map(relBlock).join("");

    const codes = [s.code];
    const others = (M.byCode.get(s.code) || []).filter(x => x !== s);
    if (others.length) {
      h += `<h3>${t.otherUnder(code(s.code))}</h3>`;
      h += others.map(x => `<div class="link">${seriesLink(x)} <span class="pill">${ylabel(x)}</span> ${fat(x.text)}</div>`).join("");
    }
    const corr = M.DATA.corrections.filter(k => codes.includes(k.expenditure_code) || codes.includes(k.value));
    if (corr.length) {
      h += `<h3>${t.corrections}</h3>`;
      h += corr.map(k => `<div class="rel"><div class="hd"><b>${yr(k.year)}</b> <span class="pill warn">${esc(k.action)}</span> ${code(k.expenditure_code)}${k.value ? ` ${ARROW} ${/^\d+$/.test(k.value) ? code(k.value) : fat(k.value)}` : ""}</div>${fat(k.description, "div")}<div class="note" dir="ltr">${esc(k.reason)}</div></div>`).join("");
    }
    return h;
  }
  return { render };
}
