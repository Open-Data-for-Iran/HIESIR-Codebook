# HIESIR Codebook

The expenditure items of the Household Income and Expenditure Survey of Iran (HIES)
questionnaires, 1382–1404, extracted from the PDF forms and corrected.
From 1383 onward you can follow an item as its code or wording changes.
The 655 items from 1382 use the earlier 3+2 digit classification. You can
search and browse them separately. No crosswalk to 1383 has been established.

- **Look up an item:** open the [explorer](https://open-data-for-iran.github.io/HIESIR-Codebook/explorer/)
  on the documentation site. Search a code or Persian text to see the
  years it was asked, its code and label changes, what it was merged or split
  into, and whether it is comparable across years.
- **Read the documentation:** <https://open-data-for-iran.github.io/HIESIR-Codebook/>
  (in English and Farsi), built from [`docs/`](docs/):
  [data files](docs/data.md), [methods](docs/methods/index.md),
  [contributing](docs/contributing.md).

```
data/pdf ─extract─▶ 1_extracted ─correct─▶ 2_corrected ─match─▶ 3_items ─group─▶ 4_groups ─join─▶ 5_results
                    as read                as printed, as intended
                                     ▲                     ▲                ▲                 ▲
                           curated/2_corrected/    curated/3_items/ curated/4_groups/ curated/5_results/
                                                                            (+ labels_en.csv)  (alerts, notes)
```

| Folder | Content | Edited by |
|---|---|---|
| `curated/` | hand-kept decisions, one row each with its reason | people |
| `output/` | every stage's result, tracked so each change shows as a diff | the pipeline only |
| `data/` | the PDFs (not in git: a GitHub release holds them, `pdfs.csv` lists their sizes and hashes, `hiesir-codebook pdfs download` fetches them) and the code usage table (in git) | nobody |
| `review/` | the tools behind the review notebooks, not part of the installed package | people |
| `docs/` | this documentation | people |

## Data model

[Architecture and data decisions](ARCHITECTURE.md) describes the 18 tables in
data version 0.7.0. Precomputed bundles remain readable in 0.3–0.5 releases.
Historical links alone cannot establish equivalent totals.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

For a Windows console or redirected output with a legacy encoding, start Python
with `uv run python -X utf8` so Persian labels and symbols display correctly.

Open the tracked results from the repository root with the
[offline Python API](docs/data.md#quick-start). No PDFs or rebuild are needed.

```python
from hiesir_codebook import Codebook

cb = Codebook(path="output/5_results")
print(cb.years)
rice = cb[1403].item("011111")
print(rice.label, rice.category.path)
print(cb.search("برنج", year=1403, kind="item").to_frame())

history = cb.item(1395, "011241").history(years=[1383, 1388, 1395])
print(history)
print(history.with_detail("all"))
history.plot().save("history.svg")
print(history.items.to_frame())
print([(change.year, change.type) for change in history.changes])

for bundle in history.bundles:
    print(bundle.rank, bundle.similarity, bundle.added, bundle.dropped)
    print(bundle.codes(1388))
    print(bundle.mapping())

result = cb.compatibility(cb.item(1388, "011241"), cb.item(1389, "011241"))
print(result.exact, result.source_coverage, result.target_coverage, result.similarity)
```

See [comparability](docs/methods/comparability.md) for selection inputs,
weighting years and the interpretation of bounds.

```bash
uv run hiesir-codebook build --no-extract   # rebuild output/ after editing curated/
uv run pytest                                   # tests, including "output/ is up to date"
uv run hiesir-codebook excel 1403            # the corrected questionnaire as an Excel workbook -> dist/excel/
uv run hiesir-codebook package               # output/5_results/ as a data package -> dist/package/
uv run --group docs mkdocs serve                # preview the documentation site
```

Codes keep their leading zero (`011111`); the raw data stores them as numbers,
so join on `int(expenditure_code)`. See [data files](docs/data.md).

See the [Phase II reviewer guide](REVIEW.md) for examples to check and questions to consider.

## License

MIT, see [LICENSE](LICENSE).
