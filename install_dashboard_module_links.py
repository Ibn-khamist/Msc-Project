#!/usr/bin/env python3
"""Install a role-aware, grouped system-module directory on the main dashboard.

Safe, repeatable, no database changes. Backups are created for every edited file.
Run from the Django project root (the directory containing manage.py).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
import sys

MARKER = "ZAMFARA_DASHBOARD_MODULE_DIRECTORY_V1"
CSS_NAME = "dashboard_module_links.css"
CSS_LINK_MARKER = "dashboard_module_links.css?v=20261121-dashboard-modules"

MODULE_SECTION = r'''        <!-- ZAMFARA_DASHBOARD_MODULE_DIRECTORY_V1 -->
        <section class="dashboard-module-directory" id="system-module-directory" aria-labelledby="module-directory-title">
            <div class="module-directory-heading">
                <div>
                    <span class="eyebrow">SYSTEM NAVIGATION</span>
                    <h2 id="module-directory-title">Explore all system modules</h2>
                    <p>Open each workspace, management area, report and public portal from this dashboard.</p>
                </div>
                <div class="module-directory-actions">
                    {% if can_manage_imports %}
                        <a class="module-action-primary" href="/imports/upload/">＋ Upload new budget</a>
                    {% endif %}
                    {% if perms.mtef.add_mtefframework %}
                        <a class="module-action-secondary" href="/mtef/create/">＋ New MTEF period</a>
                    {% endif %}
                </div>
            </div>

            <div class="module-directory-groups">
                <section class="module-group" aria-labelledby="module-budget-title">
                    <div class="module-group-heading">
                        <span class="module-group-icon">▤</span>
                        <div><h3 id="module-budget-title">Budget and data management</h3><p>Browse annual budgets, institutions and imported financial records.</p></div>
                    </div>
                    <div class="module-link-grid">
                        {% if can_view_workspace_data %}
                            <a class="module-link-card" href="/#mda-budget-section"><span class="module-card-icon">▦</span><span class="module-card-copy"><strong>MDA Budget Overview</strong><small>Review statewide allocations by institution</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_view_import_batches %}
                            <a class="module-link-card" href="/imports/"><span class="module-card-icon">⇧</span><span class="module-card-copy"><strong>Data Imports</strong><small>Inspect uploaded batches and their status</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_manage_imports %}
                            <a class="module-link-card" href="/imports/upload/"><span class="module-card-icon">＋</span><span class="module-card-copy"><strong>Upload New Budget</strong><small>Select, inspect and stage a workbook</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_view_financial_records %}
                            <a class="module-link-card" href="/financial-records/"><span class="module-card-icon">▣</span><span class="module-card-copy"><strong>Financial Records</strong><small>Search approved and recorded transactions</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_view_mda_directory %}
                            <a class="module-link-card" href="/mdas/"><span class="module-card-icon">▥</span><span class="module-card-copy"><strong>MDA Directory</strong><small>Browse ministries, departments and agencies</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_view_fiscal_years %}
                            <a class="module-link-card" href="/fiscal-years/"><span class="module-card-icon">▦</span><span class="module-card-copy"><strong>Fiscal Years</strong><small>View and manage available budget years</small></span><span class="module-card-arrow">→</span></a>
                            <a class="module-link-card" href="/fiscal-years/add/"><span class="module-card-icon">＋</span><span class="module-card-copy"><strong>Add Fiscal Year</strong><small>Create a new fiscal-year register entry</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                    </div>
                </section>

                <section class="module-group" aria-labelledby="module-mtef-title">
                    <div class="module-group-heading">
                        <span class="module-group-icon">▧</span>
                        <div><h3 id="module-mtef-title">Medium-term planning</h3><p>Access planning periods, assumptions, projections and source schedules.</p></div>
                    </div>
                    <div class="module-link-grid">
                        <a class="module-link-card" href="/mtef/"><span class="module-card-icon">▧</span><span class="module-card-copy"><strong>MTEF Planning Periods</strong><small>Open 2025–2027, 2026–2028 and 2027–2029</small></span><span class="module-card-arrow">→</span></a>
                        {% if perms.mtef.add_mtefframework %}
                            <a class="module-link-card" href="/mtef/create/"><span class="module-card-icon">＋</span><span class="module-card-copy"><strong>Create MTEF Framework</strong><small>Start a new three-year planning period</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                    </div>
                </section>

                {% if can_view_reports %}
                <section class="module-group" aria-labelledby="module-analysis-title">
                    <div class="module-group-heading">
                        <span class="module-group-icon">⌁</span>
                        <div><h3 id="module-analysis-title">Analysis and reporting</h3><p>Review budget summaries, comparisons and downloadable reports.</p></div>
                    </div>
                    <div class="module-link-grid">
                        {% if can_view_reports %}
                            <a class="module-link-card" href="/reports/"><span class="module-card-icon">⌁</span><span class="module-card-copy"><strong>Budget Reports</strong><small>Analyse expenditure, revenue and MDA totals</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                    </div>
                </section>
                {% endif %}

                {% if can_manage_publications or can_view_audit_logs or can_manage_users or can_access_admin %}
                <section class="module-group" aria-labelledby="module-governance-title">
                    <div class="module-group-heading">
                        <span class="module-group-icon">▣</span>
                        <div><h3 id="module-governance-title">Governance and administration</h3><p>Manage publication workflow, access, accountability and system administration.</p></div>
                    </div>
                    <div class="module-link-grid">
                        {% if can_manage_publications %}
                            <a class="module-link-card" href="/governance/publications/"><span class="module-card-icon">▤</span><span class="module-card-copy"><strong>Publications</strong><small>Manage budget publication records and documents</small></span><span class="module-card-arrow">→</span></a>
                            <a class="module-link-card" href="/governance/publications/create/"><span class="module-card-icon">＋</span><span class="module-card-copy"><strong>Create Publication</strong><small>Register a publication for review</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_view_audit_logs %}
                            <a class="module-link-card" href="/audit-logs/"><span class="module-card-icon">◷</span><span class="module-card-copy"><strong>Audit and Activity</strong><small>Inspect recorded administrative actions</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_manage_users %}
                            <a class="module-link-card" href="/users/"><span class="module-card-icon">♙</span><span class="module-card-copy"><strong>Users and Permissions</strong><small>Manage accounts and application roles</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                        {% if can_access_admin %}
                            <a class="module-link-card" href="/admin/"><span class="module-card-icon">⚙</span><span class="module-card-copy"><strong>Django Administration</strong><small>Access registered administrative models</small></span><span class="module-card-arrow">→</span></a>
                        {% endif %}
                    </div>
                </section>
                {% endif %}

                <section class="module-group module-group-public" aria-labelledby="module-public-title">
                    <div class="module-group-heading">
                        <span class="module-group-icon">◎</span>
                        <div><h3 id="module-public-title">Public access</h3><p>Preview the information and documents available to public visitors.</p></div>
                    </div>
                    <div class="module-link-grid">
                        <a class="module-link-card" href="/governance/public/"><span class="module-card-icon">◉</span><span class="module-card-copy"><strong>Public Budget Portal</strong><small>Browse published annual budgets and PDF documents</small></span><span class="module-card-arrow">→</span></a>
                        <a class="module-link-card" href="/mtef/public/"><span class="module-card-icon">▧</span><span class="module-card-copy"><strong>Public MTEF Documents</strong><small>Browse released MTEF, EFU-FSP-BPS source files</small></span><span class="module-card-arrow">→</span></a>
                    </div>
                </section>
            </div>
        </section>
        <!-- END ZAMFARA_DASHBOARD_MODULE_DIRECTORY_V1 -->

'''

CSS = r'''/* ZAMFARA_DASHBOARD_MODULE_LINKS_V1 */
.dashboard-module-directory {
    margin: 0 0 22px;
    padding: 23px;
    background: #fff;
    border: 1px solid #e8edf5;
    border-radius: 16px;
    box-shadow: 0 6px 22px rgba(16, 29, 59, .045);
    min-width: 0;
}
.dashboard-module-directory,
.dashboard-module-directory * { min-width: 0; }
.module-directory-heading {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 18px;
    margin-bottom: 20px;
}
.module-directory-heading h2 {
    margin: 6px 0 5px;
    color: #172744;
    font-size: 19px;
    line-height: 1.3;
}
.module-directory-heading p {
    color: #7d899d;
    font-size: 11px;
    line-height: 1.6;
}
.module-directory-actions {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
}
.module-action-primary,
.module-action-secondary {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 36px;
    padding: 9px 13px;
    border-radius: 9px;
    font-size: 10px;
    font-weight: 700;
    white-space: nowrap;
    transition: transform .18s ease, box-shadow .18s ease, background .18s ease;
}
.module-action-primary { background: #3157c8; color: #fff; box-shadow: 0 5px 13px rgba(49,87,200,.17); }
.module-action-secondary { background: #eef3ff; color: #3157b3; border: 1px solid #dce6ff; }
.module-action-primary:hover,
.module-action-secondary:hover { transform: translateY(-1px); box-shadow: 0 7px 16px rgba(29,52,103,.12); }
.module-directory-groups {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
}
.module-group {
    padding: 16px;
    border: 1px solid #edf0f6;
    border-radius: 12px;
    background: #fbfcff;
    min-width: 0;
}
.module-group-public { background: #f8fbff; }
.module-group-heading {
    display: flex;
    align-items: center;
    gap: 11px;
    margin-bottom: 13px;
}
.module-group-icon {
    display: grid;
    place-items: center;
    flex: 0 0 36px;
    width: 36px;
    height: 36px;
    color: #3157c8;
    background: #eaf0ff;
    border-radius: 10px;
    font-size: 17px;
    font-weight: 700;
}
.module-group-heading h3 { color: #253653; font-size: 12px; line-height: 1.4; }
.module-group-heading p { color: #8b96a8; font-size: 9px; line-height: 1.5; margin-top: 3px; }
.module-link-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
}
.module-link-card {
    display: flex;
    align-items: center;
    gap: 9px;
    min-height: 62px;
    padding: 10px;
    border: 1px solid #e9eef7;
    border-radius: 10px;
    background: #fff;
    color: #243550;
    transition: border-color .18s ease, transform .18s ease, box-shadow .18s ease;
}
.module-link-card:hover,
.module-link-card:focus-visible {
    border-color: #b9c9f6;
    box-shadow: 0 5px 14px rgba(31,57,112,.07);
    transform: translateY(-1px);
    outline: none;
}
.module-card-icon {
    display: grid;
    place-items: center;
    flex: 0 0 31px;
    width: 31px;
    height: 31px;
    border-radius: 9px;
    background: #f0f4ff;
    color: #3157c8;
    font-size: 15px;
}
.module-card-copy { display: block; flex: 1 1 auto; overflow-wrap: anywhere; }
.module-card-copy strong { display: block; color: #273852; font-size: 10px; line-height: 1.35; }
.module-card-copy small { display: block; margin-top: 3px; color: #8b96a8; font-size: 8px; line-height: 1.4; }
.module-card-arrow { flex: 0 0 auto; color: #9aa8c0; font-size: 15px; margin-left: auto; }
.module-link-card:hover .module-card-arrow { color: #3157c8; }
@media (max-width: 1100px) {
    .module-directory-groups { grid-template-columns: 1fr; }
}
@media (max-width: 850px) {
    .dashboard-module-directory { padding: 18px; }
    .module-directory-heading { flex-direction: column; }
    .module-directory-actions { justify-content: flex-start; }
}
@media (max-width: 560px) {
    .module-link-grid { grid-template-columns: 1fr; }
    .module-group { padding: 13px; }
    .module-action-primary, .module-action-secondary { flex: 1 1 100%; }
}
/* END ZAMFARA_DASHBOARD_MODULE_LINKS_V1 */
'''


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = path.with_name(f"{path.name}.backup-dashboard-links-{stamp}")
    shutil.copy2(path, backup_path)
    print(f"Backup created: {backup_path.relative_to(Path.cwd())}")
    return backup_path


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    root = Path.cwd()
    if not (root / "manage.py").is_file():
        print("ERROR: Run this installer from the project root (the folder containing manage.py).", file=sys.stderr)
        return 2

    dashboard_candidates = [
        root / "templates" / "core" / "dashboard.html",
        root / "core" / "templates" / "core" / "dashboard.html",
    ]
    dashboard = next((p for p in dashboard_candidates if p.is_file()), None)
    base_candidates = [root / "templates" / "base.html"]
    base = next((p for p in base_candidates if p.is_file()), None)
    if dashboard is None:
        print("ERROR: Could not locate templates/core/dashboard.html or core/templates/core/dashboard.html.", file=sys.stderr)
        return 3
    if base is None:
        print("ERROR: Could not locate templates/base.html.", file=sys.stderr)
        return 4

    # Patch the dashboard once, anchored before the charts section.
    dashboard_text = dashboard.read_text(encoding="utf-8")
    if MARKER in dashboard_text:
        print("Dashboard module directory is already installed; no duplicate section added.")
    else:
        anchor = '        <section class="content-grid analytics-grid">'
        if anchor not in dashboard_text:
            print("ERROR: Expected dashboard insertion point was not found. No dashboard file changed.", file=sys.stderr)
            return 5
        backup(dashboard)
        dashboard_text = dashboard_text.replace(anchor, MODULE_SECTION + anchor, 1)
        write_text(dashboard, dashboard_text)
        print(f"Dashboard module directory installed in: {dashboard.relative_to(root)}")

    # Link the isolated stylesheet from the shared base template.
    base_text = base.read_text(encoding="utf-8")
    if CSS_LINK_MARKER in base_text or "dashboard_module_links.css" in base_text:
        print("Dashboard module stylesheet is already linked; no duplicate link added.")
    else:
        anchor = "</head>"
        if anchor not in base_text:
            print("ERROR: </head> was not found in templates/base.html.", file=sys.stderr)
            return 6
        backup(base)
        stylesheet_link = '    <link rel="stylesheet" href="{% static \'css/dashboard_module_links.css\' %}?v=20261121-dashboard-modules">\n'
        base_text = base_text.replace(anchor, stylesheet_link + anchor, 1)
        write_text(base, base_text)
        print("Dashboard module stylesheet linked from shared base template.")

    css_path = root / "static" / "css" / CSS_NAME
    if css_path.exists():
        css_text = css_path.read_text(encoding="utf-8")
        if "ZAMFARA_DASHBOARD_MODULE_LINKS_V1" not in css_text:
            backup(css_path)
            write_text(css_path, css_text.rstrip() + "\n\n" + CSS)
            print("Dashboard module styles appended to existing stylesheet.")
        else:
            print("Dashboard module styles already exist; no duplicate CSS added.")
    else:
        write_text(css_path, CSS)
        print(f"Created stylesheet: {css_path.relative_to(root)}")

    print("\nSUCCESS: Dashboard module directory installed.")
    print("No database, migration, budget or uploaded-media changes were made.")
    print("Next: run python manage.py check, then restart runserver and refresh with Ctrl+Shift+R.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
