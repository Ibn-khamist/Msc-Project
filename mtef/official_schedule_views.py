from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from budget.models import MDA, EconomicCode
from .models import MTEFFramework
from .official_mtef_models import (
    MTEFOfficialScheduleLine,
    MTEFOfficialMappingRule,
    MTEFOfficialReviewFlag,
)


def _can_manage_official_mtef(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    if user.has_perm("mtef.change_mtefofficialmappingrule"):
        return True
    try:
        return user.groups.filter(name__iregex=r"^(admin|administrator|data[_ -]?officer|approver)$").exists()
    except Exception:
        return False


def _redirect_review(framework):
    return redirect("mtef:official_schedule_review", pk=framework.pk)


@login_required
def official_schedule_review(request, pk):
    framework = get_object_or_404(MTEFFramework, pk=pk)
    if not _can_manage_official_mtef(request.user):
        return HttpResponseForbidden("You need an administrator, data officer or authorised approver role to manage official MTEF mappings.")
    if framework.status != "DRAFT" and request.method == "POST":
        return HttpResponseForbidden("Official source mappings can only be changed while the MTEF framework is Draft.")

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        try:
            with transaction.atomic():
                if action == "save_mapping":
                    packed = request.POST.get("source_choice", "")
                    if "::" not in packed:
                        raise ValueError("Select a source label and mapping type.")
                    mapping_type, source_label = packed.split("::", 1)
                    target = request.POST.get("target_choice", "")
                    if "::" not in target:
                        raise ValueError("Select a destination MDA or economic code.")
                    target_type, target_id = target.split("::", 1)
                    source_label = source_label.strip()
                    if not source_label:
                        raise ValueError("Source label cannot be blank.")
                    if mapping_type == MTEFOfficialMappingRule.MappingType.SECTOR_MDA:
                        if target_type != "MDA":
                            raise ValueError("Sector labels must map to an MDA.")
                        exists = MTEFOfficialScheduleLine.objects.filter(framework=framework, line_type__startswith="SECTOR_", sector_name=source_label).exists()
                        if not exists:
                            raise ValueError("That sector label does not exist in this framework's source schedules.")
                        obj = MDA.objects.get(pk=int(target_id))
                        rule, _ = MTEFOfficialMappingRule.objects.update_or_create(
                            framework=framework, mapping_type=mapping_type, source_label=source_label,
                            defaults={"mda": obj, "economic_code": None, "status": "CONFIRMED", "created_by": request.user, "confirmed_by": request.user, "confirmed_at": timezone.now(), "suggestion_reason": "Administrator-confirmed source-to-MDA mapping."},
                        )
                    elif mapping_type == MTEFOfficialMappingRule.MappingType.REVENUE_CODE:
                        if target_type != "ECONOMIC_CODE":
                            raise ValueError("Revenue lines must map to an economic code.")
                        exists = MTEFOfficialScheduleLine.objects.filter(framework=framework, line_type="REVENUE", item_label=source_label, is_aggregate=False).exists()
                        if not exists:
                            raise ValueError("That revenue label does not exist as an eligible source line in this framework.")
                        obj = EconomicCode.objects.get(pk=int(target_id))
                        if obj.category not in {"REVENUE", "CAPITAL_RECEIPTS"}:
                            raise ValueError("Choose an economic code classified as REVENUE or CAPITAL_RECEIPTS.")
                        rule, _ = MTEFOfficialMappingRule.objects.update_or_create(
                            framework=framework, mapping_type=mapping_type, source_label=source_label,
                            defaults={"economic_code": obj, "mda": None, "status": "CONFIRMED", "created_by": request.user, "confirmed_by": request.user, "confirmed_at": timezone.now(), "suggestion_reason": "Administrator-confirmed source-to-economic-code mapping."},
                        )
                    else:
                        raise ValueError("Unknown mapping type.")
                    messages.success(request, f"Confirmed mapping: {source_label} → {rule.mda or rule.economic_code}.")

                elif action == "confirm_suggestion":
                    rule = get_object_or_404(MTEFOfficialMappingRule, pk=int(request.POST.get("mapping_id", 0)), framework=framework)
                    rule.status = "CONFIRMED"
                    rule.confirmed_by = request.user
                    rule.confirmed_at = timezone.now()
                    rule.save(update_fields=["status", "confirmed_by", "confirmed_at", "updated_at"])
                    messages.success(request, f"Confirmed mapping: {rule.source_label} → {rule.mda or rule.economic_code}.")

                elif action == "remove_mapping":
                    rule = get_object_or_404(MTEFOfficialMappingRule, pk=int(request.POST.get("mapping_id", 0)), framework=framework)
                    rule.delete()
                    messages.success(request, "Mapping rule removed. Source schedule values were preserved.")

                elif action == "confirm_all_suggestions":
                    suggestions = MTEFOfficialMappingRule.objects.select_for_update().filter(
                        framework=framework, status=MTEFOfficialMappingRule.Status.SUGGESTED
                    )
                    count = suggestions.update(
                        status=MTEFOfficialMappingRule.Status.CONFIRMED,
                        confirmed_by=request.user,
                        confirmed_at=timezone.now(),
                        updated_at=timezone.now(),
                        notes="Bulk-confirmed by an authorised administrator after review of the source label and supplied MDA/economic-code register.",
                    )
                    messages.success(request, f"Confirmed {count} suggested mapping rules. This does not approve or publish the MTEF framework.")

                elif action == "build_mapped_records":
                    from django.core.management import call_command
                    from django.core.management.base import CommandError
                    from io import StringIO

                    if not framework.official_source_data:
                        messages.warning(
                            request,
                            "Mapped records cannot be built for this framework because its official EFU-FSP-BPS source data has not been loaded. No planning records were created.",
                        )
                    else:
                        output = StringIO()
                        try:
                            call_command("build_mtef_planning_records", apply=True, framework=framework.pk, stdout=output)
                        except CommandError as exc:
                            messages.error(request, f"Mapped-record build was not completed: {exc}")
                        else:
                            summary = output.getvalue().strip().splitlines()
                            messages.success(request, "Mapped-record build finished. " + " | ".join(summary[-8:]))

                elif action == "review_group":
                    year = int(request.POST.get("fiscal_year", 0))
                    line_type = request.POST.get("line_type", "").strip()
                    decision = request.POST.get("decision", "VERIFIED")
                    note = request.POST.get("reviewer_notes", "").strip()
                    if len(note) < 12:
                        raise ValueError("Enter a review note of at least 12 characters to record the decision.")
                    if not (framework.start_year <= year <= framework.end_year):
                        raise ValueError("Fiscal year is outside this MTEF period.")
                    if decision not in {"VERIFIED", "REJECTED"}:
                        raise ValueError("Invalid review decision.")
                    rows = list(MTEFOfficialScheduleLine.objects.select_for_update().filter(
                        framework=framework, fiscal_year=year, line_type=line_type, requires_review=True,
                    ))
                    if not rows:
                        raise ValueError("No flagged source rows were found for that year and schedule.")
                    now = timezone.now()
                    for row in rows:
                        row.review_status = decision
                        row.reviewer = request.user
                        row.reviewed_at = now
                        row.reviewer_notes = note
                        row.updated_at = now
                    MTEFOfficialScheduleLine.objects.bulk_update(rows, ["review_status", "reviewer", "reviewed_at", "reviewer_notes", "updated_at"])
                    messages.success(request, f"Recorded {decision.lower()} for {len(rows)} {line_type} source rows in FY{year}. The source values and reconciliation warning remain visible.")

                elif action == "acknowledge_flag":
                    flag = get_object_or_404(MTEFOfficialReviewFlag, pk=int(request.POST.get("flag_id", 0)), framework=framework)
                    note = request.POST.get("resolution_note", "").strip()
                    if len(note) < 12:
                        raise ValueError("Enter an acknowledgement note of at least 12 characters.")
                    flag.status = MTEFOfficialReviewFlag.Status.ACKNOWLEDGED
                    flag.reviewer = request.user
                    flag.reviewed_at = timezone.now()
                    flag.resolution_note = note
                    flag.save(update_fields=["status", "reviewer", "reviewed_at", "resolution_note", "updated_at"])
                    messages.success(request, "Source-quality issue acknowledged. The original warning remains recorded for audit.")
                else:
                    raise ValueError("Unknown review action.")
        except (ValueError, TypeError, MDA.DoesNotExist, EconomicCode.DoesNotExist) as exc:
            messages.error(request, str(exc))
        return _redirect_review(framework)

    lines = list(MTEFOfficialScheduleLine.objects.filter(framework=framework).order_by("fiscal_year", "line_type", "item_label", "sector_name"))
    rules = list(MTEFOfficialMappingRule.objects.filter(framework=framework).select_related("mda", "economic_code", "confirmed_by", "created_by"))
    rule_lookup = {(r.mapping_type, r.source_label): r for r in rules}
    grouped = defaultdict(list)
    for line in lines:
        label = line.sector_name or line.item_label
        mapping_type = "SECTOR_MDA" if line.line_type.startswith("SECTOR_") else ("REVENUE_CODE" if line.line_type == "REVENUE" else "")
        rule = rule_lookup.get((mapping_type, label)) if mapping_type else None
        grouped[(line.fiscal_year, line.line_type)].append({"line": line, "mapping_rule": rule})
    schedule_groups = [
        {"year": key[0], "line_type": key[1], "rows": rows, "flagged_count": sum(1 for item in rows if item["line"].requires_review and item["line"].review_status == "PENDING")}
        for key, rows in sorted(grouped.items())
    ]

    source_choices = []
    seen = set()
    for line in lines:
        if line.line_type == "REVENUE" and not line.is_aggregate:
            key = ("REVENUE_CODE", line.item_label)
            label = f"Revenue — {line.item_label}"
        elif line.line_type.startswith("SECTOR_") and line.sector_name and not line.sector_name.lower().startswith("unlabelled"):
            key = ("SECTOR_MDA", line.sector_name)
            label = f"Sector — {line.sector_name}"
        else:
            continue
        if key not in seen:
            source_choices.append({"value": key[0] + "::" + key[1], "label": label, "mapping_type": key[0]})
            seen.add(key)
    source_choices.sort(key=lambda item: item["label"].lower())

    flags = list(MTEFOfficialReviewFlag.objects.filter(framework=framework).select_related("reviewer"))
    context = {
        "framework": framework,
        "page_title": "Official MTEF Schedule Review",
        "schedule_groups": schedule_groups,
        "mapping_rules": rules,
        "source_choices": source_choices,
        "mdas": MDA.objects.filter(is_active=True).order_by("code"),
        "economic_codes": EconomicCode.objects.filter(category__in=["REVENUE", "CAPITAL_RECEIPTS"]).order_by("code"),
        "review_flags": flags,
        "line_count": len(lines),
        "mapping_confirmed_count": sum(1 for r in rules if r.status == "CONFIRMED"),
        "mapping_suggested_count": sum(1 for r in rules if r.status == "SUGGESTED"),
        "unreviewed_flag_count": sum(1 for f in flags if f.status == "OPEN"),
        "flagged_line_count": sum(1 for l in lines if l.requires_review and l.review_status == "PENDING"),
        "existing_revenue_records": framework.revenue_projections.count(),
        "existing_ceiling_records": framework.expenditure_ceilings.count(),
    }
    return render(request, "mtef/official_schedule_review.html", context)
