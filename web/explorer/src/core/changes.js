/* Changes by year: what each questionnaire changed. No DOM.
 *
 * Every change is one event: its kind, year, section (where its items sit
 * that year) and the number of items it involves: 1 for a new, dropped,
 * recoded or reworded item, the larger side of a merge, split or regrouping
 * (99 merges that took in 261 items count 261), one per change between group
 * headings and one per correction.
 */

const isScope = r => r.rel === "relabeled" && r.detail && r.detail !== "minor";
/* the kind of event a change is: a wording change counts only when it changes the scope */
const kindOf = r => (r.rel === "relabeled" ? (isScope(r) ? "scope" : null) : r.rel === "recall_changed" ? "recall" : r.rel);
const prevOf = (M, y) => M.YEARS[M.YEARS.indexOf(y) - 1];

export const KINDS = ["added", "dropped", "recoded", "merged", "split", "regrouped", "scope", "recall", "groups", "corr"];
export const DEFAULT_KINDS = KINDS.filter(k => k !== "groups" && k !== "corr");

/* the series a correction is about, in its year */
export function corrSeries(M, k) {
  const y = +k.year;
  for (const cd of [k.value, k.expenditure_code]) {
    const cs = M.byCode.get(cd) || [];
    const c = cs.find(x => x.years.includes(y)) || cs[0];
    if (c) return c;
  }
  return null;
}
/* the section a correction is in */
export function corrSec(M, k) {
  if (k.action === "add_section") return +k.description;
  const c = corrSeries(M, k);
  if (c) return c.secAt(+k.year);
  const g = M.G.find(g => g[0] === k.expenditure_code || g[0] === k.value);
  return g ? g[3] : null;
}
/* every event, computed once per model (kept on M.events) */
export function events(M) {
  if (M.events) return M.events;
  const EV = (M.events = []);
  for (const r of M.DATA.changes) {
    const kind = kindOf(r);
    if (!kind) continue;
    const tgt = M.CH.get(r.to[0]), src = M.CH.get(r.from[0]);
    EV.push({ kind, y: r.year, sec: tgt ? tgt.secAt(r.year) : src ? src.secAt(prevOf(M, r.year)) : null, n: Math.max(r.from.length, r.to.length), r });
  }
  for (const c of M.SER) {
    const y = c.years[0], last = c.years[c.years.length - 1];
    if (!M.isBase(y) && !c.ins.some(r => r.year === y)) EV.push({ kind: "added", y, sec: c.secAt(y), n: 1, c });
    const next = M.YEARS[M.YEARS.indexOf(last) + 1];
    if (next && !M.isBase(next) && !c.outs.some(r => r.year === next)) EV.push({ kind: "dropped", y: next, sec: c.secAt(last), n: 1, c });
  }
  // between headings: the header changes, each with the content change of
  // the same two groups, and the other content changes that cross from one
  // heading's page to another
  const key = l => `${l[0]}|${l[1]}|${l[3]}`, content = new Map((M.DATA.groupChanges || []).map(g => [key(g), g]));
  for (const h of M.DATA.headerChanges || []) {
    const g = content.get(key(h));
    content.delete(key(h));
    EV.push({ kind: "groups", y: h[3], sec: M.G[h[1]][3], n: 1, h, g });
  }
  for (const g of content.values()) if (M.nodeOfG[g[0]] !== M.nodeOfG[g[1]]) EV.push({ kind: "groups", y: g[3], sec: M.G[g[1]][3], n: 1, g });
  for (const k of M.DATA.corrections) EV.push({ kind: "corr", y: +k.year, sec: corrSec(M, k), n: 1, k });
  return EV;
}
