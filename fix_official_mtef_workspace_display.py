#!/usr/bin/env python3
"""Fix MTEF source-data sections in the template Django actually renders.

Run from the project root (folder containing manage.py), with the project's
virtual environment active. Creates backups; does not touch the database.
"""
from __future__ import annotations
import os
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd().resolve()

DISPLAY_BLOCK = r'''

<!-- OFFICIAL MTEF SOURCE DATA START -->
<section class="panel official-mtef-panel" style="margin:28px 0;padding:22px;border:1px solid #d8e3df;border-radius:12px;background:#fff;">
  <h2>Official EFU-FSP-BPS Source Data</h2>
  {% if official_source_available %}
    <p><strong>Source workbook:</strong> {{ official_source_workbook|default:"Not recorded" }}</p>
    <p><strong>Supporting report:</strong> {{ official_source_document|default:"Not recorded" }}</p>
    <p style="color:#53645d;">The following schedules are transcribed from the supplied source files. Worksheet and cell references are retained for verification.</p>

    <h3>Macroeconomic assumptions from official source</h3>
    <div style="overflow-x:auto;">
      <table style="width:100%;border-collapse:collapse;min-width:900px;">
        <thead><tr><th>Year</th><th>National GDP growth (%)</th><th>National inflation (%)</th><th>State GDP growth (%)</th><th>State inflation (%)</th><th>Nominal state GDP</th><th>Oil benchmark ($/barrel)</th><th>Oil production (mbpd)</th><th>Exchange rate (NGN/$)</th><th>Source cells</th></tr></thead>
        <tbody>
        {% for row in official_macro_rows %}
          <tr>
            <td>{{ row.fiscal_year }}</td>
            <td>{% if row.national_gdp_growth_pct != None %}{{ row.national_gdp_growth_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td>{% if row.national_inflation_pct != None %}{{ row.national_inflation_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td>{% if row.state_gdp_growth_pct != None %}{{ row.state_gdp_growth_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td>{% if row.state_inflation_pct != None %}{{ row.state_inflation_pct|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td>{% if row.state_gdp_nominal != None %}{{ row.state_gdp_nominal|floatformat:2 }} <small>(unit not stated)</small>{% else %}Not reported{% endif %}</td>
            <td>{% if row.oil_price_benchmark != None %}{{ row.oil_price_benchmark|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td>{% if row.oil_production_benchmark != None %}{{ row.oil_production_benchmark|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td>{% if row.exchange_rate != None %}{{ row.exchange_rate|floatformat:2 }}{% else %}Not reported{% endif %}</td>
            <td><small>{{ row.source_sheet }}: {{ row.source_cells }}</small></td>
          </tr>
        {% empty %}<tr><td colspan="10">No macroeconomic source rows were supplied.</td></tr>{% endfor %}
        </tbody>
      </table>
    </div>
    <p><small>National and state indicators are deliberately displayed separately. A blank state cell is not filled using a national assumption.</small></p>

    <h3 style="margin-top:26px;">Aggregate Fiscal Framework</h3>
    <p>Revenue, expenditure, financing and other fiscal framework entries, grouped by fiscal year.</p>
    {% for year_group in official_fiscal_groups %}
      <details style="margin:12px 0;border:1px solid #e2e8e5;border-radius:8px;padding:12px;" {% if forloop.first %}open{% endif %}>
        <summary><strong>FY{{ year_group.year }} — {{ year_group.lines|length }} source lines</strong></summary>
        <div style="overflow-x:auto;margin-top:12px;">
          <table style="width:100%;border-collapse:collapse;min-width:760px;">
            <thead><tr><th>Section</th><th>Item</th><th>Amount / value</th><th>Unit</th><th>Source</th><th>Review</th></tr></thead>
            <tbody>
            {% for line in year_group.lines %}
              <tr>
                <td>{{ line.section }}</td><td>{{ line.item_label }}</td>
                <td>{% if line.value != None %}{{ line.value|floatformat:2 }}{% else %}Non-numeric source value{% endif %}</td>
                <td>{{ line.unit|default:"—" }}</td>
                <td><small>{{ line.source_sheet }}!{{ line.source_cell }}</small></td>
                <td>{% if line.requires_review %}<strong>Review required</strong><br><small>{{ line.review_note }}</small>{% else %}Source value{% endif %}</td>
              </tr>
            {% endfor %}
            </tbody>
          </table>
        </div>
      </details>
    {% empty %}<p>No aggregate fiscal framework rows were extracted.</p>{% endfor %}

    <h3 style="margin-top:26px;">Sector Allocation Schedules</h3>
    <p>Source schedule lines are shown as supplied; they are not represented as MDA expenditure ceilings.</p>
    {% for year_group in official_sector_groups %}
      <details style="margin:12px 0;border:1px solid #e2e8e5;border-radius:8px;padding:12px;">
        <summary><strong>FY{{ year_group.year }} — sector schedules</strong></summary>
        {% for category_group in year_group.categories %}
          <h4>{{ category_group.category }}</h4>
          <div style="overflow-x:auto;">
            <table style="width:100%;border-collapse:collapse;min-width:700px;">
              <thead><tr><th>Sector</th><th>Ceiling amount (NGN)</th><th>Share (%)</th><th>Source</th><th>Review</th></tr></thead>
              <tbody>
              {% for row in category_group.rows %}
                <tr>
                  <td>{{ row.sector_name|default:"Unlabelled source row" }}</td>
                  <td>{% if row.ceiling_amount != None %}{{ row.ceiling_amount|floatformat:2 }}{% else %}Non-numeric source value{% endif %}</td>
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
    {% empty %}<p>No sector-level rows were supplied for this planning period.</p>{% endfor %}

    <h3 style="margin-top:26px;">Sector Schedule Reconciliation</h3>
    <div style="overflow-x:auto;">
      <table style="width:100%;border-collapse:collapse;min-width:720px;">
        <thead><tr><th>Year</th><th>Schedule</th><th>Populated rows</th><th>Schedule total (NGN)</th><th>Macro framework total (NGN)</th><th>Difference (%)</th></tr></thead>
        <tbody>
        {% for row in official_sector_summary_rows %}
          <tr><td>{{ row.year }}</td><td>{{ row.sheet }}</td><td>{{ row.populated_rows }}</td><td>{{ row.sum_named_and_unlabelled_rows|default:"—" }}</td><td>{{ row.macro_framework_total|default:"—" }}</td><td>{{ row.difference_percent|default:"Not comparable" }}</td></tr>
        {% empty %}<tr><td colspan="6">No sector reconciliation summaries are available.</td></tr>{% endfor %}
        </tbody>
      </table>
    </div>

    <h3 style="margin-top:26px;">Source Data Quality and Review Items ({{ official_quality_issues|length }})</h3>
    <p>These issues must be resolved or formally acknowledged before the framework is approved or its documents are made public.</p>
    <ol>{% for issue in official_quality_issues %}<li style="margin:8px 0;">{{ issue }}</li>{% empty %}<li>No source quality issues were recorded.</li>{% endfor %}</ol>

    {% if official_source_fiscal_risks %}
      <h3 style="margin-top:26px;">Extracted Fiscal Risks</h3>
      <div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;min-width:650px;">
        <thead><tr><th>Risk</th><th>Likelihood</th><th>Response</th></tr></thead>
        <tbody>{% for risk in official_source_fiscal_risks %}<tr><td>{{ risk.risk }}</td><td>{{ risk.likelihood }}</td><td>{{ risk.response }}</td></tr>{% endfor %}</tbody>
      </table></div>
    {% endif %}
  {% else %}
    <p><strong>Official MTEF source data is not available in this page's context.</strong> The template is rendering, but the framework view has not supplied the source-data context.</p>
  {% endif %}
</section>
<!-- OFFICIAL MTEF SOURCE DATA END -->
'''


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    target = path.with_name(path.name + f'.before_display_fix-{stamp}.bak')
    shutil.copy2(path, target)
    return target


def main() -> int:
    if not (ROOT / 'manage.py').exists():
        print('ERROR: Run this script from the MTEF project root (the folder containing manage.py).')
        return 2

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.template.loader import get_template

    selected = get_template('mtef/framework_detail.html')
    template_path = Path(selected.origin.name).resolve()
    print(f'Django is actually rendering: {template_path}')
    if not template_path.is_file():
        print('ERROR: Django template origin is not a local file; no changes made.')
        return 3

    views_path = ROOT / 'mtef' / 'views.py'
    views = views_path.read_text(encoding='utf-8')
    if 'def _official_mtef_workspace_context(framework):' not in views:
        print('ERROR: Official MTEF context helper is missing from mtef/views.py; no changes made.')
        return 4
    start = views.find('def framework_detail(request, pk):')
    if start < 0:
        print('ERROR: framework_detail() not found in mtef/views.py; no changes made.')
        return 5
    next_def = views.find('\n@login_required', start + 1)
    next_def2 = views.find('\ndef ', start + 1)
    ends = [x for x in (next_def, next_def2) if x >= 0]
    function = views[start:min(ends) if ends else len(views)]
    if 'context.update(_official_mtef_workspace_context(framework))' not in function:
        print('ERROR: framework_detail() does not pass official source data into its context; no changes made.')
        return 6

    current = template_path.read_text(encoding='utf-8')
    marker_start = '<!-- OFFICIAL MTEF SOURCE DATA START -->'
    marker_end = '<!-- OFFICIAL MTEF SOURCE DATA END -->'
    if marker_start in current and marker_end in current:
        print('The active template already contains the official-data display block.')
        print('No duplicate was added. Check the diagnostic message in the page if it says source data is unavailable.')
        return 0

    if marker_start in current or marker_end in current:
        print('ERROR: Incomplete display markers found in active template; no changes made.')
        return 7

    endblock = current.rfind('{% endblock %}')
    if endblock < 0:
        endblock = current.rfind('{% endblock content %}')
    if endblock < 0:
        print('ERROR: Could not find the final template block terminator; no changes made.')
        return 8

    saved = backup(template_path)
    updated = current[:endblock] + DISPLAY_BLOCK + '\n' + current[endblock:]
    template_path.write_text(updated, encoding='utf-8')
    print(f'Backup created: {saved}')
    print('Inserted the official MTEF data tables into the template Django actually renders.')
    print('Database was not changed.')
    print('Next run: python manage.py check')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
