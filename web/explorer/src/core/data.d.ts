/* The data the explorer reads: explorer/data.json on the docs site (or
 * window.HX_DATA, when a page embeds it). Made, when the site is built, by
 * hiesir_codebook.explorer.collect() from output/; this file is its
 * contract, for editors and for any other site or service that reads it.
 *
 * Years are Iranian (Solar Hijri) survey years, such as 1383. A "series" is
 * one item, one code with one label, over a run of years; a change is what
 * happened between series (an item relabeled or recoded, a merge, a split ...).
 */

export type Year = number;
/** "011111": a five- or six-digit expenditure code, kept as text (leading zero). */
export type Code = string;
/** "S-011111-1383": an expenditure code and the first year it is asked with its label. */
export type SeriesId = string;

export interface HxData {
  /** the survey years, in order */
  years: Year[];
  /** First observed year of each independent questionnaire classification. */
  schemeStarts?: Year[];
  /** section number (as a JSON key) -> its title, as printed in the latest year */
  sections: Record<string, string>;
  /** the sections whose title changed: number -> [[first year, title], ...] */
  sectionYears: Record<string, [Year, string][]>;
  /** the groups: a printed group header while its label and items stay the same; DATA.groups[i] is group i */
  groups: Group[];
  /** changes between groups, except the rejected ones */
  groupChanges: GroupChange[];
  /** the changes of a group's header: the same heading under a new label or code */
  headerChanges: HeaderChange[];
  /** groupIds[i]: the id of group i ("G-0111-1383": code and first year, as in output/4_groups/) */
  groupIds: string[];
  series: Series[];
  /** changes between series (output/3_items/changes.csv), except the rejected ones */
  changes: Change[];
  /** the hand corrections to the printed questionnaires (curated/2_corrected/corrections.csv) */
  corrections: Correction[];
}

/**
 * [code, label, level, section] and, when its wording changed over the years,
 * [[first year, label], ...]. code may join several ("01111, 01112");
 * level is 2, 3 or 4 (the depth of the header); label is the latest wording.
 */
export type Group =
  | [code: string, label: string, level: number, section: number]
  | [code: string, label: string, level: number, section: number, wordings: [Year, string][]];

/** [from group, to group, type, year, items that went on, score]: group indexes into groups; the
    score (0 to 1) is how compatible the two groups are, by expenditure share; 1: every series carried */
export type GroupChange = [from: number, to: number, rel: "continued" | "merged" | "split" | "regrouped", year: Year, items: number, score: number];
/** [from group, to group, type, year, detail]: group indexes into groups */
export type HeaderChange = [from: number, to: number, rel: "relabeled" | "continued" | "recall_changed" | "recoded" | "split" | "merged" | "regrouped", year: Year, detail: string];

export interface Series {
  id: SeriesId;
  /** its section in its first year (Series.gp gives later ones) */
  s: number;
  code: Code;
  first: Year;
  last: Year;
  /** years between first and last when it is not asked */
  miss: Year[];
  /** its wording, Persian */
  text: string;
  /** the group headers printed above it in its last year, outermost first: [code, label] */
  path: [string, string][];
  /** in each year it is asked (in order): the PDF page it is printed on, or null (added by a correction) */
  pg: (number | null)[];
  /** and its box on that page in PDF points from the top-left: [top, bottom, left, right], or [top, bottom] with no table around it */
  bx: ([number, number] | [number, number, number, number] | null)[];
  /** its groups each time they change: [first year, [group indexes, outermost first]] */
  gp: [Year, number[]][];
}

export interface Change {
  id: string;
  from: SeriesId[];
  to: SeriesId[];
  /** relabeled and recoded join one series to one; the others many to many */
  rel: "relabeled" | "recoded" | "recall_changed" | "merged" | "split" | "regrouped";
  /** the recall periods of the two sides when they differ ("month -> 12_months"); "" the same */
  recall: string;
  /** for relabeled and recoded: how the wording changed ("" when it did not) */
  detail: "" | "minor" | "label_reworded" | "label_broadened" | "label_narrowed";
  /** the first year of the "to" side */
  year: Year;
  /** the decision in curated/3_items/changes.csv that keeps it: every change has one */
  decision: "confirm" | "amend" | "add";
  /** the evidence */
  note: string;
}

/** a row of curated/2_corrected/corrections.csv, all fields as text */
export interface Correction {
  year: string;
  action: "add_section" | "delete" | "recode" | "recode_header" | "retext" | "retext_header" | string;
  expenditure_code: string;
  description: string;
  value: string;
  reason: string;
}
