/* Search: series matching a code or Persian text. No DOM. */
import { latinDigits, norm } from "./text.js";

/* series matching a query: [series, rank] */
export function search(M, q) {
  const raw = q.trim();
  if (!raw) return null;
  const ascii = latinDigits(raw);
  const m = ascii.match(/^(\d+)(?:-(\d{4}))?$/);
  const out = [];
  if (m) {
    const d = m[1], cands = new Set([d]);
    if (d.length === 5 || d.length === 3) cands.add("0" + d);
    for (const s of M.SER) {
      if ([...cands].some(x => s.code.startsWith(x)) && (!m[2] || s.id.endsWith(m[2]))) out.push([s, cands.has(s.code) ? 0 : 1]);
    }
    return out;
  }
  const toks = raw.split(/\s+/).map(norm).filter(Boolean);
  for (const s of M.SER) {
    if (!toks.every(t => s.key.includes(t))) continue;
    out.push([s, (toks.every(t => s.key0.includes(t)) ? 0 : 2) + (s.key0.startsWith(toks[0]) ? 0 : 1)]);
  }
  return out;
}
