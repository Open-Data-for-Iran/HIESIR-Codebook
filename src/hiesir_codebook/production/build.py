"""Run the production stages in dependency order."""

from pathlib import Path

from .. import DATA_DIR, EXTRACTED, SUPPORTED_YEARS


def build_all(data: Path = DATA_DIR, extract_pdfs: bool = True) -> None:
    """Regenerate every stage of output/ in order.

    refresh changed PDFs (reuse 1_extracted when the PDF and Dabir match or PDFs are absent)
    -> correct (+ curated/2_corrected -> 2_corrected) -> series and changes
    (-> 3_items) -> the groups (-> 4_groups) -> the results, with the English
    labels (-> 5_results) -> the figures of it all (-> metrics.json). The
    explorer is not in output/: the site build makes its data from these CSVs
    (scripts/mkdocs_hooks.py).
    """
    from .. import metrics, results
    from ..correction import correct, corrections
    from ..correction.fixes import CANONICAL, WORDS
    from ..linking import changes, groups, series

    for dictionary in (CANONICAL, WORDS):
        if not dictionary.is_file():
            raise FileNotFoundError(
                f"Missing build input {dictionary}. Restore the tracked file or regenerate "
                "the dictionaries with hiesir-codebook autocorrect."
            )

    if extract_pdfs and (data / "pdf").is_dir():
        from ..extraction import build

        for y in SUPPORTED_YEARS:
            build(y, data, EXTRACTED)
        print(f"checked {len(SUPPORTED_YEARS)} years in {EXTRACTED}, reusing unchanged extractions")
        print(f"what each left out or repaired: {EXTRACTED}/reports/report_<year>.csv")
    elif extract_pdfs:
        print(f"no {data / 'pdf'}: keeping {EXTRACTED} as it is")
    else:
        print(f"keeping {EXTRACTED} as it is")
    correct.main()
    corrections.main()
    series.main()
    changes.main()
    groups.main()
    results.main()
    metrics.main()
