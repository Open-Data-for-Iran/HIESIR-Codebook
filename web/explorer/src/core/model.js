/* The data model: data.json (see data.d.ts) indexed for the views. No DOM.
 *
 * model(DATA) adds to each series its years, pages and boxes by year, its
 * groups and section by year, its changes in and out and its search keys;
 * joins groups continued under another code into heading nodes; and returns
 * the indexes the views use, with caches for compare() and gcompare().
 */
import { norm } from "./text.js";

/* a 1 -> 1 change: the item relabeled, recoded, or asked over another recall period */
export const is11 = r => (r.rel === "relabeled" || r.rel === "recoded" || r.rel === "recall_changed") && r.from.length === 1 && r.to.length === 1;

export function model(DATA) {
  const YEARS = DATA.years, LAST = YEARS[YEARS.length - 1];
  const starts = DATA.schemeStarts || YEARS.slice(0, 1);
  const isBase = y => starts.includes(y);
  // Preserve existing links for the latest scheme. Older section numbers have different meanings.
  const sectionId = (sn, y) => {
    const start = starts.filter(v => v <= y).at(-1);
    return start === starts.at(-1) ? "s" + sn : "s" + sn + "-" + start;
  };
  const SER = DATA.series, CH = new Map(SER.map(c => [c.id, c])), G = DATA.groups || [];
  for (const c of SER) {
    const miss = new Set(c.miss);
    c.years = YEARS.filter(y => y >= c.first && y <= c.last && !miss.has(y));
    c.page = new Map(c.years.map((y, i) => [y, c.pg ? c.pg[i] : null]));
    c.box = new Map(c.years.map((y, i) => [y, c.bx ? c.bx[i] : null]));
    // its groups (indexes into DATA.groups, outermost first) in year y
    c.groupsAt = y => { let g = []; for (const [y0, p] of c.gp || []) if (y0 <= y) g = p; return g; };
    // Use the innermost heading. A parent can be printed in another section (1382).
    // Its section in year y: some items moved (124113 and the insurance items
    // went from section 12 to 13); c.s is the section of its first year
    c.secAt = y => { const g = c.groupsAt(y); return (g.length && G[g.at(-1)] && G[g.at(-1)][3]) || c.s; };
    c.ins = []; c.outs = [];
    c.key = norm(c.text + " " + c.path.map(p => p[1]).join(" "));
    c.key0 = norm(c.text);
    c.last = c.years[c.years.length - 1];
    c.at = y => (c.years.includes(y) ? c : null);
  }
  for (const r of DATA.changes) {
    for (const id of r.to) CH.get(id)?.ins.push(r);
    for (const id of r.from) CH.get(id)?.outs.push(r);
  }
  const byCode = new Map();
  for (const c of SER) (byCode.get(c.code) || byCode.set(c.code, []).get(c.code)).push(c);
  const RELS = DATA.changes.slice().sort((a, b) => a.year - b.year);
  // the wording printed in year y (y null: the latest)
  const runAt = (runs, y, latest) => { if (!runs || y == null) return latest; let l = runs[0][1]; for (const [y0, v] of runs) if (y0 <= y) l = v; return l; };
  const groupLabel = (gi, y) => runAt(G[gi] && G[gi][4], y, G[gi] ? G[gi][1] : "");
  const sectionTitle = (n, y) => runAt((DATA.sectionYears || {})[n], y, DATA.sections[n] || "");
  /* heading pages: the groups of one printed heading joined (its code
     followed through the years, under any label, and a 1 -> 1 recode), and
     each section; members(y): the series printed under it in year y */
  const GIDS = DATA.groupIds || [];
  const MEM = G.map(() => new Map()), SMEM = new Map();
  const put = (m, y, id) => (m.get(y) || m.set(y, new Set()).get(y)).add(id);
  for (const c of SER) {
    for (const y of c.years) {
      for (const gi of c.groupsAt(y)) put(MEM[gi], y, c.id);
      const sn = sectionId(c.secAt(y), y);
      put(SMEM.get(sn) || SMEM.set(sn, new Map()).get(sn), y, c.id);
    }
  }
  const yearsOf = ms => YEARS.filter(y => ms.some(m => m.get(y)?.size));
  const union = (ms, y) => { const u = new Set(); for (const m of ms) for (const id of m.get(y) || []) u.add(id); return u; };
  const GY = MEM.map(m => yearsOf([m]));
  const up = G.map((_, i) => i), root = i => (up[i] === i ? i : (up[i] = root(up[i])));
  const join = (a, b) => { up[root(b)] = root(a); };
  for (const [a, b] of DATA.groupChanges || []) if (G[a][0] === G[b][0] && G[a][3] === G[b][3]) join(a, b);
  const recodes = (DATA.headerChanges || []).filter(h => h[2] !== "relabeled"), outs = new Map(), ins = new Map();
  for (const [a, b] of recodes) { outs.set(a, (outs.get(a) || 0) + 1); ins.set(b, (ins.get(b) || 0) + 1); }
  for (const [a, b, rel] of DATA.headerChanges || []) if (rel === "relabeled" || (outs.get(a) === 1 && ins.get(b) === 1)) join(a, b);
  const byRoot = new Map();
  G.forEach((_, i) => { const r = root(i); (byRoot.get(r) || byRoot.set(r, []).get(r)).push(i); });
  const NODES = new Map(), nodeOfG = [];
  for (const gis of byRoot.values()) {
    gis.sort((a, b) => (GY[a][0] || 0) - (GY[b][0] || 0));
    const ms = gis.map(i => MEM[i]), years = yearsOf(ms);
    if (!years.length) continue;
    const n = { kind: "g", gis, id: GIDS[gis[0]] || `g${gis[0]}`, years, last: years[years.length - 1], members: y => union(ms, y) };
    // the group printed in year y (the latest one when it is not printed)
    n.giAt = y => gis.find(i => MEM[i].get(y)?.size) ?? gis[gis.length - 1];
    NODES.set(n.id, n);
    gis.forEach(i => { nodeOfG[i] = n; });
  }
  for (const [id, m] of SMEM) {
    const sn = parseInt(id.slice(1), 10);
    const years = yearsOf([m]);
    NODES.set(id, { kind: "s", sec: sn, id, years, last: years[years.length - 1], members: y => m.get(y) || new Set() });
  }
  return { DATA, YEARS, LAST, isBase, sectionId, CH, byCode, SER, RELS, G, GY, groupLabel, sectionTitle, NODES, nodeOfG, cmp: new Map(), gcmp: new Map(), events: null };
}
