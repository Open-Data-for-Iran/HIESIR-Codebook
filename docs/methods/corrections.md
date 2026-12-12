# Corrections

## Misreads

`output/1_extracted/` holds each label as the PDF reader reads it, and in a few
places the reader gets the page wrong. `curated/2_corrected/misreads.csv` puts
back what the page prints, before anything else, so the `printed` column of the
corrected questionnaires is the label as printed:

| Column | Meaning |
|---|---|
| `years`, `code` | the row: its years and its code (an item's expenditure code, a header's code) |
| `find` | the stretch of the label as read; it must occur exactly once in that row's label, in every one of the years |
| `replace` | what the page prints there (empty: the stretch goes) |
| `kind` | `caption` (text of another box read into the label), `lost_mark` (a printed mark the reader leaves out), `split_glyphs` (the letters of a word read apart) |
| `reason` | what the page shows, with the page number |

The {{ misreads.total }} rows put right {{ misreads.labels }} labels:

- **Box captions read into a label:** the caption of the amount or count box,
  printed in the description cell to the left of the label, such as
  `مبلغ رهن (ریال)` (042212, 1383–1385), `تعداد افراد بیمه شده` (125311,
  125315, 125112) and `مبلغ وام` (126112, 1387).
- **A lost bracket:** 031119 in 1384 prints `(طبیعی ومصنوعی)`, but its opening
  bracket sits in a text array the reader cannot parse.
- **Letters set apart:** `قابلحملبچه`, squeezed into small print in 123215
  (1385), is read with a ZWNJ inside `بچه`.

A misspelling, or a word cut off at the edge of the cell, that the page really
prints is not a misread: the corrections and label steps below fix it. A row
that no longer matches stops the build.

## Row corrections

`curated/2_corrected/corrections.csv` lists the errors in the questionnaires themselves,
one row per fix, each with its evidence:

| Column | Meaning |
|---|---|
| `year` | questionnaire year |
| `action` | `recode` (set an item's expenditure code), `retext` (set its description), `delete` (remove an item, with any group header left empty), `add_section` (copy a section missing from the PDF from another year), or `recode_header` / `retext_header` (set a group header's code or description; its level follows the code) |
| `expenditure_code`, `description` | the item as printed (for a header: its code as in `1_extracted`, e.g. `062 M`); the description tells two rows apart when a code is printed twice |
| `value` | the corrected code or text (for `add_section`: the source year, with the section number in `description`) |
| `reason` | evidence: neighbouring years, the raw data |

The {{ corrections.total }} corrections, all in {{ corrections.years }}, are of a few kinds:

- **Code typos:** the 1386 imputed-rent items printed under 0412 instead of
  0421/0422, and 0144 for 0411, 0341 for 0431, 0736 for 0735 that year;
  102216 for 103116 in 1384.
- **Labels in the wrong row:** two 1386 descriptions copied from the row
  above, and labels whose end was printed in the next row (093124/093125 in
  1386–1389, 123215/123216 in 1386).
- **Cut-off endings:** three section 14 labels (34170, 34250, 34261) in
  1383–1384.
- **A missing section:** section 2 (tobacco), whose page is blank in the
  1383 PDF, is copied from 1384. The 1383 raw data stores 023111 as 231
  (its group code 0231 without the leading zero), a wrong code in the data
  kept in `curated/data/code_corrections.csv`.
- **Group headers:** `062 M` printed for `0562 M` (1386), the dental header
  0622 printed with the label of 0621 (1386), and `124 M` printed as
  `1241 M` (1388–1390).

## Punctuation and spelling rules

After the listed fixes every description is brought to one punctuation
style (`correction/rules.py`: `tidy_punctuation`), {{ labels.punctuation }} descriptions in all:

- "،", "؛", ":", "؟", "!" attach to the word before them and are followed by
  one space: `آرد ، رشته ،غلات` → `آرد، رشته، غلات`;
- a Latin comma between words becomes "،" (`1,000` stays);
- a repeated mark is written once: `دیس،،` → `دیس،`;
- the conjunction و after a ZWNJ becomes its own word: `وسایل‌و لوازم` → `وسایل و لوازم`;
- an opening bracket has one space before it and none after, a closing one
  none before and one after: `نان ماشینی( لواش )سنگک` → `نان ماشینی (لواش) سنگک`;
- two or more dots, spaced or not, become `...` with a space before it
  (except after an opening bracket) and before a following word:
  `و. . .` → `و ...`, `و...وسایر` → `و ... وسایر`;
- a lone dot is never a full stop in the labels: after `و` it is an ellipsis
  cut short (`ختنه اطفال و.)` → `ختنه اطفال و ...)`), between two words it
  joins a separator (`نوارقلب.نوارمغز` → `نوارقلب، نوارمغز`), anywhere else it
  goes (`کاکائو. و` → `کاکائو و`, `نشده است.` → `نشده است`); a dot next to a
  digit or a Latin letter stays;
- a Persian word and a number get a space between them: `در12ماه` → `در 12 ماه`,
  `پژو405` → `پژو 405` (Latin `MP3` stays);
- a slash between words gets a space on each side: `دبیرستان/ متوسطه` →
  `دبیرستان / متوسطه` (`1/2` stays).

The same step writes every "and so on" that ends a list one way, `و نظایر آن`
(`rules.and_so_on`), however the form prints it: an ellipsis with or without
و or a comma before it (`تالاسمی و ...`, `هواپیما ...`), `و غیره`,
`و امثال آن`, and `و نظایر` with آن left out or cut short. All of these say
only that the list is open, so the corrected labels use one wording; the
`printed` column keeps what the form prints. An ellipsis right after an
opening bracket stays. The matching of items across years
(`linking/compare.py`) reads `و نظایر آن` as a bare ellipsis, so its letters
add nothing to how alike two labels look.

The same step applies the spelling rules of the Academy of Persian Language
and Literature that need no word list (`rules.standard_spelling`):

- the suffix ی after a vowel is written یی, not ئی: `دمپائی` → `دمپایی`,
  `روستائیان` → `روستاییان`, `هوائی` → `هوایی`; only at the end of a word or
  before ان / ها, so loanwords keep theirs (`گازوئیل`, `موزائیک`);
- ای after ه is joined with a ZWNJ however it is misprinted: `پارچه ائی`,
  `مسابقه ایی`, `پارچه‌ایی` → `پارچه‌ای`, `مسابقه‌ای` (`کالاهایی` stays);
- the prefix می / نمی takes a ZWNJ: `می شود` → `می‌شود`;
- no harakat (fatha, damma, kasra, shadda, sukun), which the labels never
  need: `آّبرنگ` → `آبرنگ`; tanwin stays (`قبلاً`).

A rule replaces a list of words: the first made 15 rows of the hand fixes
unnecessary.

## Typos and writing

Two hand-kept files fix what no other step settles, each applied to every
description in file order:

- `curated/2_corrected/typos.csv`, the first label step, on the label as
  printed (after the row corrections): where the print is wrong and the label
  reads otherwise once fixed: a wrong or doubled letter (`دیبرستان` →
  `دبیرستان`, `اانواع` → `انواع`), a word cut off (`گرانبه` → `گرانبها`), a
  stray mark (`تحصیلی و،` → `تحصیلی و`), a wrong word (`کارت کدملی` →
  `کارت ملی`); a row that also parts glued words belongs here when it changes
  a letter (`ویازم` → `و یا زمین`);
- `curated/2_corrected/writing.csv`, with the steps that normalize: how a word
  is written, where the label reads the same once fixed: spaces and ZWNJs
  (glued words: `برگمو` → `برگ مو`; a glued و: `کباب پزو` → `کباب پز و`; a
  suffix or compound set apart: `صرافی ها` → `صرافی‌ها`), or one of two correct
  forms of a word, for one form in every label (`حیوانات` → `حیوان‌ها`).

A test checks `typos.csv`: each of its rows changes the loose key of what it
finds (the label reads otherwise). Both files have the same columns:

| Column | Meaning |
|---|---|
| `find` | the wrong form (may be several words): in `typos.csv` as printed, in `writing.csv` as it reads after the punctuation rules; ZWNJs are ignored, so `شدهباشد` also finds `شده‌باشد` |
| `replace` | the right form |
| `match` | `word`: whole words only (`بجز` does not touch `بجزروانی`); `text`: anywhere in the label |
| `years` | empty for all years, or years and ranges: `1386`, `1383-1385 1390` |
| `reason` | why |

The label after `typos.csv` is the `intended` column of the corrected
questionnaires: the form's own wording, with what it got wrong put right; the
steps after it only normalize how it is written. The word rows of
`writing.csv` run after the automatic fixes (below). Both files hold only the
errors no rule settles: a row goes as soon as a rule or a finder does its
work, and the files are kept small by checking that the output stays the same
without each row. Where the questionnaires print a word in two acceptable
ways, the rules decide (one form per word, below); a row of `writing.csv`
decides only what no rule sees, such as two plurals of one word
(`حیوانات` / `حیوان‌ها`); where nothing decides, the label keeps the form it
is printed with. The {{ typos.total }} typos change {{ labels.typos }}
descriptions, and the {{ writing.total }} writing rows {{ labels.writing }}. Text the PDF reader got wrong is not
here: `misreads.csv` puts it right before `printed` is kept.

`correct --check` lists how many descriptions each row changed, and every
run lists the rows that change no description themselves (such a row may
still work through the automatic fixes: it can decide the wording of a group
of `canonical.csv` or teach a `learned` word fix).

## One wording per label

Before the house style, the automatic fixes and
the hand fixes, `output/2_corrected/autocorrect/canonical.csv` gives every label
printed in several ways one wording. `canonical.py` reads the labels as the
corrections leave them and groups those whose finished forms (what the steps
make of them, so a glued word or a respelling the steps settle counts for
nothing) differ only in spaces, ZWNJs, the Arabic forms of ی and ک, hamza, the
case of Latin letters (`mp3 player` / `MP3 Player`), the length of an ellipsis, how the items of a list are joined (`،` or `و`) and
whether the list ends in "and so on" (`و ...`, `غیره`, `و نظایر آن`): `تختخواب و میزتوالت` /
`تختخواب و میز توالت`, `لوله‌کشی آب ونصب کنتور` / `لوله‌کشی آب، نصب کنتور`. It judges what the steps make of
each variant by how many words hazm does not know, then by how often the variant
is printed, then by the latest year, and gives the whole group the best label
as printed; the later steps then fix it like any label, so every variant comes
out the same, and the file holds no word fix of its own. The automatic fixes
are made again, each time from the last, until they stop changing, and come
out the same from nothing. It holds {{ canonical.total }} variants, which change
{{ labels.canonical }} descriptions.

## Automatic word fixes

After the house style and the letter fixes of
the hand fixes (their `text` rows: `هزنیه` → `هزینه`), and before
its word rows, `output/2_corrected/autocorrect/words.csv` applies every word fix
found automatically, one row per fix (`find`, `replace`, `kind`, `uses`, `years`,
`evidence`, `example`); the build applies the file as whole-word fixes, so it
runs without hazm's data. Its fixes come from a chain of finders, each reading
the labels as the steps up to the letter fixes and the finders before it leave
them, so it meets the print's own errors and each finder works on what the
others leave:

1. `learned`: what the groups of `canonical.csv` teach, so a label printed
   only once gains from the others. Each loser of a group is lined up with its
   winner letter by letter, spaces and ZWNJs aside, and cut where both end a
   word; every stretch the loser writes otherwise becomes a fix
   (`ترانسفورماتورو` → `ترانسفورماتور و`, `وسائل` → `وسایل`, `میزتوالت` →
   `میز توالت`), kept when two thirds of the uses behind it agree.
2. `folded`: a word written with other forms of ی, ک or hamza gets the house's
   spelling (ی over ئ, no hamza after a final ا: `اعضاء` → `اعضا`), then hazm's,
   then the majority, never one a row of the hand fixes rewrites.
3. `variant`: one form for a word the same item prints two ways in
   consecutive years (`variants.py`), so an item reads alike across the years
   and its series holds. The two forms differ only in spaces and ZWNJs
   (`جا به جایی` / `جابه‌جایی`), or by one letter changed anywhere but at the
   end (`ذغال` / `زغال`, `برآورد` / `براورد`) or one `ه`, `و` or `ئ` added inside
   the word (`بجز` / `به جز`, `آینه` / `آئینه`), or only in how hamza is written
   (`تأتر` / `تئاتر`); by an `ا` added inside only when hazm does not know both
   forms as common words, which would be a singular and its broken plural (`کتاب`
   / `کتب`; but `کروات` / `کراوات`); never where a `و` stands alone beside the
   word. Of forms of other letters, hazm's wins when its corpus writes
   it at least ten times as often (`درآمد` over `درامد`); of forms that differ in
   spacing, the one hazm lists as one word; otherwise the form most rows write.
4. hazm's rules, with the word list of
   [hazm](https://github.com/roshan-research/hazm) (`hazm_rules.py`).

A find an earlier finder writes otherwise is left to it. The chain runs again
on the labels as the first pass leaves them, until a pass adds nothing that
changes a label, and the build applies the file until the label stops changing,
so a word one fix makes meets every fix that applies to it (`بجزروانی` →
`بجز روانی` → `به جز روانی`). The file lists the fixes in the order the build
applies them (by pass, finder and kind, then the longest find first), and its
`uses`, `years` and `example` come from applying the whole file to the labels,
as the build does: `uses` counts the descriptions a fix changes, and a fix that
changes nothing is dropped.

hazm's list mixes words met in its corpus, words with
a part of speech but no frequency, and some 158,000 bare headwords, mostly rare
words but also glued junk (`ویخ`, `وکم`); a word is *known* when hazm vouches
for it (a frequency or a part of speech), *known with a suffix* when it is such
a word plus a suffix hazm does not list it with (the plural ها / های, ی, ای, یی,
ان, ات, تر, ترین: `کالاهای` = `کالا` + های), and *listed* when it is there at all.
`curated/2_corrected/words.csv` (`word`, `reason`) adds correct words hazm
lacks. The rules, each a `kind` of `words.csv`:

| `kind` | What it fixes | Example |
|---|---|---|
| `glued_vav` | a word that starts with `و` and ranks higher without it (known > a known word with a suffix > listed > not listed; a tie keeps the word): the conjunction glued to the next word | `ویخ` → `و یخ`, `وسنگی` → `و سنگی`, `وپلاستیکی` → `و پلاستیکی` (پلاستیک + ی); `ورنی`, `ویفر` stay, and `ورودی` too (ورود + ی against رود + ی) |
| `glued_words` | words written as one, or joined by a stray ZWNJ, cut into words: only a token hazm does not list; each part common or used often in the labels; scored by how common the parts are and how few, a cut the labels write elsewhere gaining a bonus, kept only when it clearly leads the next; a token printed every year is cut only around a joining word (و, در, سایر …); a verb's present stem (کش, دار, بند, کن …) stays joined to the word before it, so compounds stay whole | `پودرپیاز` → `پودر پیاز`, `ونظایرآن` → `و نظایر آن`; `اطوکشی`, `ترکبند`, `عزاداری` stay |
| `joined_plural` | a known word with the plural (ها, های, هایی) joined to it without its ZWNJ, on the labels as `glued_vav` leaves them; left alone after `ا د ذ ر ز ژ و`, when hazm vouches for the word as written, and when it may also be a glued `و` | `سالنهای` → `سالن‌های`, `آنها` → `آن‌ها`; `کالاها`, `تنها`, `وبهای` stay |
| `compound` | two words hazm lists as one compound with a ZWNJ, joined even where the questionnaires always print them apart, or as one written joined, where the questionnaires print it joined too (`صورت حساب`, never printed joined, stays); never with a function word, a verb phrase (`پرداخت شده`) or a head the house style writes apart (`قابل`, `غیر`) | `تخم مرغ` → `تخم‌مرغ`, `لوله کشی` → `لوله‌کشی`, `نمک سود` → `نمک‌سود`, `زرشک پلو` → `زرشک‌پلو`, `زرد آلو` → `زردآلو`, `جارو برقی` → `جاروبرقی` |
| `spaced_suffix` | a known word and a suffix written apart (ها, های, هایی, ترین, and ای after ه), on the labels as `glued_vav` leaves them: joined with a ZWNJ, or with nothing after `ا د ذ ر ز ژ و`; left alone when the two together are a word of their own | `نمایش های` → `نمایش‌های`, `پارچه ای` → `پارچه‌ای`, `پودر های` → `پودرهای`; `تن ها` stays (`تنها`) |

Where a word row of the hand fixes matches a label, the automatic fixes leave
that stretch of the label to it, both when they are found and when the build
applies them, so a hand decision always wins (only `spaced_suffix`, which
changes no word, may cross it). hazm's list is read with the hamza forms folded
(`تامین` finds `تأمین`), with the forms of its verbs (`verbs.dat`: `شده`,
`می‌شود`, `کننده`), and with `curated/2_corrected/words.csv`.

It holds {{ autocorrect.total }} fixes, which change {{ labels.autocorrect }}
descriptions. One command regenerates both files, after changing the
corrections, the house style, the hand fixes or the finders, with hazm's data
downloaded (`uv run hiesir-codebook hazm download`); a second run finds what
the first did, and a test checks both are up to date where the data is there:

```bash
uv run hiesir-codebook autocorrect
```

## Row decisions on labels

The steps above settle a word wherever it stands. What they leave is the odd
row: a label one year prints without a comma or a bracket that every other
year has. No rule can settle these, since only the meaning says which side is
right: `طالبی گرمک` is two fruits and needs its comma, `سیب‌زمینی ترشی` is one
vegetable and must not get one. `curated/2_corrected/labels.csv` decides them,
one row each, right after the typos and before the steps that normalize: the
label they leave is the `intended` column ({{ label_decisions.total }} rows
change {{ labels.decisions }} descriptions). A row names only the stretch it
changes, as the label reads at that point (written as printed, the typos
fixed), so the difference shows at a glance: `طالبی گرمک` → `طالبی، گرمک`.

| Column | Meaning |
|---|---|
| `years` | empty for all years, else years and ranges: `1386`, `1383-1385`, `1383-1385 1390` |
| `code` | the item's expenditure code, or the header's code as in the CSV (`095 A`) |
| `find` | the stretch to change; it must occur exactly once in the row's label, in every one of the years |
| `replace` | what it should be |
| `reason` | why |

A row whose stretch no longer occurs in one of its years stops the build. A
change only of how a word is written is no decision: `writing.csv` or the rules
make it.

Within each classification, no two normalized descriptions differ only in how they are written
(spacing, ZWNJs, punctuation, hamza and digits aside), so the matching stages
meet one wording for one text. `hiesir-codebook correct` lists the groups
still unsettled and the rows that match nothing, and a test fails on either.

Nothing is lost by it: each corrected questionnaire keeps, next to the
normalized `description`, the label as the PDF prints it in `printed` (empty
in a section copied from another year) and as the form meant it in
`intended`.


## One wording for an item

Some items are printed with labels that read differently but cover the same
thing: a word that adds nothing (`خرید` on a purchase, `هزینه` on an expense,
`توسط خانوار`), a generic word (`انواع`, `اقسام`), the same list in another
order, a clarification (`(فشار هوا)`). No rule settles these, and the form did
choose its words, so each is a decision: `curated/2_corrected/wordings.csv`
gives such an item, in some years, the normalized label of another year,
usually its latest wording. It runs last, after every other step
({{ wordings.total }} items, {{ labels.wordings }} descriptions):

| Column | Meaning |
|---|---|
| `code` | the item's expenditure code, or the header's code as in the CSV |
| `years` | the years whose normalized label is replaced: `1383-1386` |
| `like` | the year whose normalized label they take |
| `reason` | why the two wordings say the same thing |

The item must be printed once in each of the years and in the `like` year, or
the build stops. A change in what an item covers is never a wording: the
school levels renamed in 1401 (`راهنمایی / متوسطه 1`) stay recorded changes.
`printed` and `intended` keep what each year's form says.

## Checks

`hiesir-codebook correct --check` tests the corrections and the corrected
questionnaires against the code usage table:

- each correction: a recoded item's new code must be reported by households
  that year, a deleted item's code must not be, and every item copied into a
  year must be reported in it;
- each corrected questionnaire: a code that households report but the
  questionnaire lacks, or a code printed twice, points to a typo or an
  extraction miss.

All corrections are backed by the data, and every year from 1382 to 1403
passes. The code usage table is in git, so a test runs this check in CI.

The structure check (`hiesir-codebook check-structure`) needs
no data: from the CSVs alone it finds codes printed twice, sub-codes or
sections out of order, headers or items without text, malformed codes, and
items that their header's code does not cover. The corrected questionnaires
have none. A header's code lists the 5-digit prefixes of its items (1,020 of
the 1,027 level-4 headers printed). One whose list is printed otherwise, while
another year prints the same header, label and items by the rule, is a
misprint that `corrections.csv` puts right (`recode_header`): `01192` (1383,
items to `0119 3x`: `01192, 01193`) and `01192, 01193` (1384–1390, items to
`0119 4x`: `01192, 01193, 01194` as from 1391), `05114` (1383–1390;
`05114, 05115, 05116` from 1391), `06312` (1383–1390, items to `0631 3x`;
`06312, 06313 M` from 1391), `06312 A` (1390) and `06312, 06313 A` (1394) over
items `0631 3x` only (`06313 A`, as 1391–1393), and `1021` (1383–1386, item
`1022 11`; `1021, 1022` from 1387). Left as printed, each made a recode of its
header that never happened.
The rest are accepted as printed in `curated/2_corrected/header_exceptions.csv`
(header, item code, years, reason: what the PDF shows): `09111` (televisions,
1383 only, a level-4 header no later year prints) and the item `1052 15` under
`1051` (1384–1386, the code the raw data uses). A row that no longer accepts
anything is reported as stale. In `output/1_extracted/` the check finds exactly
the print errors that `corrections.csv` fixes (1386: 041211–041213 and 073611
printed twice, the header 062 M; 1384: 102216; and the short header codes).
