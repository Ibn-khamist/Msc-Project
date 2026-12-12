#!/usr/bin/env python3
"""Apply the official-source MTEF workspace display patch safely.

Run from the Django project root (the folder containing manage.py).
This script only changes mtef/models.py, mtef/views.py and the
MTEF framework detail template. It creates timestamped backups first.
"""
from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd()
MODELS = ROOT / "mtef" / "models.py"
VIEWS = ROOT / "mtef" / "views.py"
TEMPLATE = ROOT / "mtef" / "templates" / "mtef" / "framework_detail.html"
PATCH_DIR = ROOT / "mtef"

HELPER = r'''


def _official_mtef_workspace_context(framework):
    """Prepare source-traceable official EFU-FSP-BPS data for the detail page."""
    source = getattr(framework, "official_source_data", None) or {}

    def percentage(value):
        if value is None:
            return None
        try:
            return float(value) * 100
        except (TypeError, ValueError):
            return None

    macro_rows = []
    for original in source.get("macro_assumptions", []):
        row = dict(original)
        row["national_inflation_pct"] = percentage(row.get("national_inflation_rate"))
        row["national_gdp_growth_pct"] = percentage(row.get("national_gdp_growth_rate"))
        row["state_inflation_pct"] = percentage(row.get("state_inflation_rate"))
        row["state_gdp_growth_pct"] = percentage(row.get("state_gdp_growth_rate"))
        macro_rows.append(row)

    fiscal_lines = source.get("fiscal_framework_lines", [])
    fiscal_years = sorted({int(row["fiscal_year"]) for row in fiscal_lines})
    fiscal_groups = []
    for year in fiscal_years:
        fiscal_groups.append({
            "year": year,
            "lines": [row for row in fiscal_lines if int(row["fiscal_year"]) == year],
        })

    sector_rows = source.get("sector_allocations", [])
    sector_years = sorted({int(row["fiscal_year"]) for row in sector_rows})
    sector_groups = []
    for year in sector_years:
        year_rows = [row for row in sector_rows if int(row["fiscal_year"]) == year]
        categories = sorted({row.get("category", "OTHER") for row in year_rows})
        category_groups = []
        for category in categories:
            rows = [dict(row) for row in year_rows if row.get("category", "OTHER") == category]
            for row in rows:
                share = row.get("share")
                try:
                    row["share_pct"] = float(share) * 100 if share is not None else None
                except (TypeError, ValueError):
                    row["share_pct"] = None
            category_groups.append({"category": category, "rows": rows})
        sector_groups.append({"year": year, "categories": category_groups})

    sector_summary_rows = []
    for summary in source.get("sector_sheet_summaries", []):
        for year_text, values in (summary.get("years") or {}).items():
            sector_summary_rows.append({
                "year": int(year_text),
                "sheet": summary.get("sheet", ""),
                "category": summary.get("category", ""),
                **values,
            })

    return {
        "official_source_available": bool(source),
        "official_source_workbook": source.get("source_workbook", ""),
        "official_source_document": source.get("source_document", ""),
        "official_macro_rows": macro_rows,
        "official_fiscal_groups": fiscal_groups,
        "official_sector_groups": sector_groups,
        "official_sector_summary_rows": sector_summary_rows,
        "official_quality_issues": source.get("quality_issues", []),
        "official_source_fiscal_risks": source.get("fiscal_risks", []),
    }
'''

TEMPLATE_BLOCK = r'''

{% if official_source_available %}
<!-- OFFICIAL MTEF SOURCE DATA START -->
<section class="panel" style="margin-top: 24px; padding: 20px;">
    <h2>Official EFU-FSP-BPS Source Data</h2>
    <p><strong>Source workbook:</strong> {{ official_source_workbook }}</p>
    <p><strong>Supporting report:</strong> {{ official_source_document }}</p>
    <p>Figures below are transcribed from the supplied official source files. The source worksheet and cell references are retained for checking.</p>

    <h3>Macroeconomic assumptions from source workbook</h3>
    <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse;">
            <thead><tr>
                <th>Fiscal year</th><th>National inflation (%)</th><th>National GDP growth (%)</th>
                <th>State inflation (%)</th><th>State GDP growth (%)</th><th>State nominal GDP</th>
                <th>Actual oil price (US$/barrel)</th><th>Benchmark oil price (US$/barrel)</th>
                <th>Oil production (mbpd)</th><th>Exchange rate (NGN/US$)</th><th>Source cells</th>
            </tr></thead>
            <tbody>
            {% for row in official_macro_rows %}
                <tr>
                    <td>{{ row.fiscal_year }}</td>
                    <td>{% if row.national_inflation_pct != None %}{{ row.national_inflation_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.national_gdp_growth_pct != None %}{{ row.national_gdp_growth_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.state_inflation_pct != None %}{{ row.state_inflation_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.state_gdp_growth_pct != None %}{{ row.state_gdp_growth_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.state_gdp_nominal != None %}{{ row.state_gdp_nominal|floatformat:2 }}<br><small>Unit not stated in workbook</small>{% else %}Not reported{% endif %}</td>
                    <td>{% if row.oil_price_actual != None %}{{ row.oil_price_actual|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.oil_price_benchmark != None %}{{ row.oil_price_benchmark|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.oil_production_benchmark != None %}{{ row.oil_production_benchmark|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td>{% if row.exchange_rate != None %}{{ row.exchange_rate|floatformat:2 }}{% else %}Not reported{% endif %}</td>
                    <td><small>{{ row.source_sheet }}: {{ row.source_cells }}</small></td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
    </div>
    <p><small>Note: The legacy GDP growth and inflation fields above the source table represent STATE-specific values. National assumptions are kept separate. Blank source cells are shown as “Not reported”; no estimates have been inserted.</small></p>
</section>

<section class="panel" style="margin-top: 24px; padding: 20px;">
    <h2>Aggregate Fiscal Framework</h2>
    <p>Revenue, expenditure, financing and other fiscal framework lines extracted from the official macro-fiscal worksheet.</p>
    {% for year_group in official_fiscal_groups %}
        <details style="margin:12px 0;" {% if forloop.first %}open{% endif %}>
            <summary><strong>FY{{ year_group.year }} — {{ year_group.lines|length }} source lines</strong></summary>
            <div style="overflow-x:auto; margin-top:10px;">
                <table style="width:100%; border-collapse:collapse;">
                    <thead><tr><th>Section</th><th>Item</th><th>Amount / value</th><th>Unit</th><th>Source</th><th>Review</th></tr></thead>
                    <tbody>
                    {% for line in year_group.lines %}
                        <tr>
                            <td>{{ line.section }}</td><td>{{ line.item_label }}</td>
                            <td>{% if line.value != None %}{{ line.value|floatformat:2 }}{% else %}Not numeric{% endif %}</td>
                            <td>{{ line.unit|default:"—" }}</td>
                            <td><small>{{ line.source_sheet }}!{{ line.source_cell }}</small></td>
                            <td>{% if line.requires_review %}<strong>Review required</strong><br><small>{{ line.review_note }}</small>{% else %}Source value{% endif %}</td>
                        </tr>
                    {% endfor %}
                    </tbody>
                </table>
            </div>
        </details>
    {% empty %}<p>No fiscal framework lines were extracted.</p>{% endfor %}
</section>

<section class="panel" style="margin-top: 24px; padding: 20px;">
    <h2>Sector Allocation Schedules</h2>
    <p>Sector-level personnel, overhead and capital figures are displayed as they appear in the supplied schedules. These are not automatically recast as MDA ceilings.</p>
    {% for year_group in official_sector_groups %}
        <details style="margin:12px 0;">
            <summary><strong>FY{{ year_group.year }} — sector allocation schedules</strong></summary>
            {% for category_group in year_group.categories %}
                <h4>{{ category_group.category }}</h4>
                <div style="overflow-x:auto;">
                    <table style="width:100%; border-collapse:collapse;">
                        <thead><tr><th>Sector</th><th>Ceiling amount (NGN)</th><th>Share (%)</th><th>Source</th><th>Review</th></tr></thead>
                        <tbody>
                        {% for row in category_group.rows %}
                            <tr>
                                <td>{{ row.sector_name }}</td>
                                <td>{% if row.ceiling_amount != None %}{{ row.ceiling_amount|floatformat:2 }}{% else %}Not numeric{% endif %}</td>
                                <td>{% if row.share_pct != None %}{{ row.share_pct|floatformat:2 }}{% else %}Not stated{% endif %}</td>
                                <td><small>{{ row.source_sheet }}!{{ row.source_cell }}</small></td>
                                <td>{% if row.requires_review %}<strong>Review required</strong><br><small>{{ row.review_note }}</small>{% else %}Source value{% endif %}</td>
                            </tr>
                        {% endfor %}
                        </tbody>
                    </table>
                </div>
            {% endfor %}
        </details>
    {% empty %}<p>No sector-level rows were supplied in the source workbook.</p>{% endfor %}
</section>

<section class="panel" style="margin-top: 24px; padding: 20px;">
    <h2>Sector Schedule Reconciliation</h2>
    <p>Comparison of sector schedule totals with the corresponding macro-fiscal framework totals. Differences are preserved for review.</p>
    <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse;">
            <thead><tr><th>Fiscal year</th><th>Schedule</th><th>Rows</th><th>Schedule total (NGN)</th><th>Macro framework total (NGN)</th><th>Difference (%)</th></tr></thead>
            <tbody>
            {% for row in official_sector_summary_rows %}
                <tr>
                    <td>{{ row.year }}</td><td>{{ row.sheet }}</td><td>{{ row.populated_rows }}</td>
                    <td>{{ row.sum_named_and_unlabelled_rows|default:"—" }}</td>
                    <td>{{ row.macro_framework_total|default:"—" }}</td>
                    <td>{% if row.difference_percent != None %}{{ row.difference_percent }}{% else %}Not comparable{% endif %}</td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
    </div>
</section>

<section class="panel" style="margin-top: 24px; padding: 20px;">
    <h2>Source Data Quality and Review Items</h2>
    <p>These items must be checked before the framework is approved or its documents are made public.</p>
    <ol>
        {% for issue in official_quality_issues %}<li style="margin-bottom:8px;">{{ issue }}</li>
        {% empty %}<li>No extraction quality issues were recorded.</li>{% endfor %}
    </ol>
</section>
<!-- OFFICIAL MTEF SOURCE DATA END -->
{% endif %}
'''


def backup(path: Path) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = path.with_name(path.name + f".pre_official_mtef_patch-{stamp}.bak")
    shutil.copy2(path, backup_path)
    print(f"Backup created: {backup_path.name}")


def patch_models() -> bool:
    text = MODELS.read_text(encoding="utf-8")
    if "official_source_data = models.JSONField" in text:
        print("Model field already exists; leaving mtef/models.py unchanged.")
        return False

    class_start = text.find("class MTEFFramework(models.Model):")
    if class_start < 0:
        raise RuntimeError("Could not find MTEFFramework in mtef/models.py")
    next_class = text.find("\nclass ", class_start + 1)
    if next_class < 0:
        next_class = len(text)
    block = text[class_start:next_class]
    match = re.search(r"^    notes\s*=\s*models\.TextField\(blank=True\)\s*$", block, re.M)
    if not match:
        raise RuntimeError("Could not find the MTEFFramework notes field; no model file changes made.")
    insert_at = class_start + match.end()
    updated = text[:insert_at] + "\n\n    # Source-traceable official EFU-FSP-BPS extraction data.\n    official_source_data = models.JSONField(default=dict, blank=True)" + text[insert_at:]
    backup(MODELS)
    MODELS.write_text(updated, encoding="utf-8")
    print("Added MTEFFramework.official_source_data JSON field.")
    return True


def patch_views() -> bool:
    text = VIEWS.read_text(encoding="utf-8")
    helper_name = "def _official_mtef_workspace_context(framework):"
    changed = False
    if helper_name not in text:
        anchor = "@login_required\ndef framework_detail(request, pk):"
        if anchor not in text:
            raise RuntimeError("Could not find framework_detail() in mtef/views.py")
        text = text.replace(anchor, HELPER + "\n\n" + anchor, 1)
        changed = True

    start = text.find("def framework_detail(request, pk):")
    if start < 0:
        raise RuntimeError("Could not find framework_detail() after helper insertion")
    end_candidates = [x for x in [text.find("\n\n@login_required", start + 1), text.find("\n\n@permission_required", start + 1)] if x >= 0]
    end = min(end_candidates) if end_candidates else len(text)
    function = text[start:end]
    if "context.update(_official_mtef_workspace_context(framework))" not in function:
        pattern = r"(\n\s*return render\(\s*\n\s*request,\s*\n\s*[\"']mtef/framework_detail\.html[\"'],\s*\n\s*context\s*\n\s*\))"
        match = re.search(pattern, function)
        if not match:
            raise RuntimeError("Could not safely locate framework_detail render() call; no view file changes made.")
        function = function[:match.start()] + "\n    context.update(_official_mtef_workspace_context(framework))\n" + function[match.start():]
        text = text[:start] + function + text[end:]
        changed = True

    if changed:
        backup(VIEWS)
        VIEWS.write_text(text, encoding="utf-8")
        print("Connected official source data to the MTEF framework detail view.")
    else:
        print("MTEF view integration already exists; leaving mtef/views.py unchanged.")
    return changed


def patch_template() -> bool:
    text = TEMPLATE.read_text(encoding="utf-8")
    if "OFFICIAL MTEF SOURCE DATA START" in text:
        print("Official source-data display already exists; leaving template unchanged.")
        return False
    endblock = text.rfind("{% endblock %}")
    if endblock < 0:
        raise RuntimeError("Could not find the final endblock in framework_detail.html")

    # Clarify that the legacy assumption fields are state-specific.
    text = text.replace("GDP Growth (%)", "State GDP Growth (%)")
    text = text.replace("Inflation (%)", "State Inflation (%)")
    if "{% load humanize %}" not in text:
        first_line_end = text.find("\n")
        if text.startswith("{% extends") and first_line_end >= 0:
            text = text[:first_line_end + 1] + "{% load humanize %}\n" + text[first_line_end + 1:]

    endblock = text.rfind("{% endblock %}")
    updated = text[:endblock] + TEMPLATE_BLOCK + "\n" + text[endblock:]
    backup(TEMPLATE)
    TEMPLATE.write_text(updated, encoding="utf-8")
    print("Added source macro data, fiscal framework, sector schedules and review tables to the MTEF workspace.")
    return True


def main() -> int:
    required = [ROOT / "manage.py", MODELS, VIEWS, TEMPLATE]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.exists()]
    if missing:
        print("ERROR: This does not look like the project root. Missing: " + ", ".join(missing), file=sys.stderr)
        return 2

    data_source = Path(__file__).resolve().parent / "mtef" / "data" / "official_mtef_data.json"
    command_source = Path(__file__).resolve().parent / "mtef" / "management" / "commands" / "load_official_mtef_data.py"
    if not data_source.exists() or not command_source.exists():
        print("ERROR: Patch data or management command is missing from the extracted patch folder.", file=sys.stderr)
        return 2

    # Copy payload into the existing Django app without deleting existing files.
    target_data = ROOT / "mtef" / "data" / "official_mtef_data.json"
    target_command = ROOT / "mtef" / "management" / "commands" / "load_official_mtef_data.py"
    target_data.parent.mkdir(parents=True, exist_ok=True)
    target_command.parent.mkdir(parents=True, exist_ok=True)
    (target_command.parent / "__init__.py").touch(exist_ok=True)
    (target_command.parent.parent / "__init__.py").touch(exist_ok=True)
    if data_source.resolve() != target_data.resolve():
        shutil.copy2(data_source, target_data)
    if command_source.resolve() != target_command.resolve():
        shutil.copy2(command_source, target_command)
    print("Official MTEF source manifest and load_official_mtef_data management command are in place.")

    try:
        patch_models()
        patch_views()
        patch_template()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("No database changes have been made. Check the listed files and their backups before retrying.", file=sys.stderr)
        return 1

    print("\nPatch files installed. The database has NOT been changed by this script.")
    print("Next: run makemigrations mtef, inspect the generated migration, then migrate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
