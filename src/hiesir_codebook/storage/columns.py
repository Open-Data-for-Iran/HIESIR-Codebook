"""Output columns shared by the results writer and the offline reader."""

ITEM_COLUMNS = [
    "year",
    "expenditure_code",
    "section",
    "code",
    "sub",
    "printed",
    "intended",
    "label_fa",
    "label_en",
    "series_id",
    "group_l2",
    "group_l3",
    "group_l4",
    "page",
    "top",
    "bottom",
    "left",
    "right",
]
SERIES_COLUMNS = [
    "series_id",
    "section",
    "expenditure_code",
    "first_year",
    "last_year",
    "missing_years",
    "recall_period",
    "starts",
    "ends",
    "alerts",
    "label_fa",
    "label_en",
]
ALERT_COLUMNS = [
    "alert_id",
    "year",
    "series",
    "title_en",
    "title_fa",
    "text_en",
    "text_fa",
    "agent",
    "confidence",
    "checked",
]
ALERT_SERIES_COLUMNS = ["alert_id", "series_id"]
GROUP_COLUMNS = [
    "group_id",
    "section",
    "level",
    "code",
    "parent_id",
    "first_year",
    "last_year",
    "missing_years",
    "items",
    "printed",
    "label_fa",
    "label_en",
]
CHANGE_COLUMNS = [
    "change_id",
    "type",
    "detail",
    "recall",
    "year",
    "from_series",
    "to_series",
    "score",
    "decision",
    "confidence",
    "note",
    "from_label_fa",
    "to_label_fa",
    "agent",
    "checked",
]
CHANGE_SERIES_COLUMNS = ["change_id", "side", "series_id"]
GROUP_HEADER_CHANGE_GROUPS_COLUMNS = ["change_id", "side", "group_id"]
GROUP_HEADER_CHANGE_FLOW_COLUMNS = [
    "change_id",
    "group_change_id",
    "from_group",
    "to_group",
    "year",
    "type",
    "from_share",
    "to_share",
    "exact",
    "outside",
    "items",
    "from_code",
    "to_code",
]
GROUP_CHANGE_COLUMNS = [
    "change_id",
    "from_group",
    "to_group",
    "type",
    "year",
    "score",
    "items",
    "from_items",
    "to_items",
    "from_label_fa",
    "to_label_fa",
    "item_series",
]
GROUP_HEADER_CHANGE_COLUMNS = [
    "change_id",
    "from_group",
    "to_group",
    "type",
    "detail",
    "year",
    "decision",
    "confidence",
    "note",
    "from_code",
    "to_code",
    "from_label_fa",
    "to_label_fa",
    "agent",
    "checked",
]
YEAR_COLUMNS = ["year", "status", "pdfs", "items", "note_en", "note_fa"]
PDF_COLUMNS = ["year", "area", "name", "kind", "bytes", "sha256", "url"]
SECTION_COLUMNS = ["year", "section", "label_fa", "label_en", "recall_period", "page", "note_en", "note_fa"]
HEADER_COLUMNS = [
    "year",
    "section",
    "level",
    "code",
    "group_id",
    "label_fa",
    "page",
    "top",
    "bottom",
    "left",
    "right",
]
CODE_CORRECTION_COLUMNS = ["year", "raw_code", "expenditure_code", "reason"]
CODE_USAGE_COLUMNS = ["year", "raw_code", "households", "expenditure_share"]

# Only old releases contain these structural candidates.
BUNDLE_COLUMNS = [
    "bundle_id",
    "parent",
    "level",
    "width",
    "first_year",
    "last_year",
    "year",
    "changes",
    "series",
]
BUNDLE_SERIES_COLUMNS = ["bundle_id", "series_id"]
BUNDLE_YEAR_COLUMNS = ["bundle_id", "year", "series", "codes"]


LEGACY_BUNDLES = {
    "bundles.csv": BUNDLE_COLUMNS,
    "bundle_series.csv": BUNDLE_SERIES_COLUMNS,
    "bundle_years.csv": BUNDLE_YEAR_COLUMNS,
}

BY_FILE = {
    "years.csv": YEAR_COLUMNS,
    "pdfs.csv": PDF_COLUMNS,
    "sections.csv": SECTION_COLUMNS,
    "headers.csv": HEADER_COLUMNS,
    "items.csv": ITEM_COLUMNS,
    "series.csv": SERIES_COLUMNS,
    "groups.csv": GROUP_COLUMNS,
    "changes.csv": CHANGE_COLUMNS,
    "change_series.csv": CHANGE_SERIES_COLUMNS,
    "group_changes.csv": GROUP_CHANGE_COLUMNS,
    "group_header_changes.csv": GROUP_HEADER_CHANGE_COLUMNS,
    "group_header_change_groups.csv": GROUP_HEADER_CHANGE_GROUPS_COLUMNS,
    "group_header_change_flows.csv": GROUP_HEADER_CHANGE_FLOW_COLUMNS,
    "alerts.csv": ALERT_COLUMNS,
    "alert_series.csv": ALERT_SERIES_COLUMNS,
    "code_corrections.csv": CODE_CORRECTION_COLUMNS,
    "code_usage.csv": CODE_USAGE_COLUMNS,
    "questionnaire_corrections.csv": ["year", "action", "code", "original", "replacement", "reason"],
}
