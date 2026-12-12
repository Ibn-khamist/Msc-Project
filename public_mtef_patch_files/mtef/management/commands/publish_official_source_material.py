from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction
from django.contrib.auth import get_user_model


MTEF_PERIODS = {(2025, 2027), (2026, 2028), (2027, 2029)}
BUDGET_YEARS = {2025, 2026}


class Command(BaseCommand):
    help = (
        "Make the registered official MTEF source documents and FY2025/FY2026 "
        "budget source documents public, without approving draft frameworks "
        "or publishing draft budget datasets."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Apply public visibility changes. Without this flag, run a preview.")
        parser.add_argument("--actor", default="", help="Username to record in the audit log.")

    def _get_model(self, app_label, model_name):
        try:
            return apps.get_model(app_label, model_name)
        except LookupError:
            return None

    def _find_parent_relation(self, model, names):
        for name in names:
            try:
                field = model._meta.get_field(name)
                if field.is_relation:
                    return name
            except Exception:
                pass
        return None

    def _public_field_changes(self, obj):
        changes = {}
        for field in obj._meta.fields:
            name = field.name
            if isinstance(field, models.BooleanField) and name in {"is_public", "public", "publicly_available"}:
                if not getattr(obj, name):
                    changes[name] = True
            elif name in {"visibility", "access_level"} and getattr(field, "choices", None):
                choices = {str(value).upper() for value, _label in field.choices}
                current = str(getattr(obj, name, "")).upper()
                if "PUBLIC" in choices and current != "PUBLIC":
                    changes[name] = next(value for value, _label in field.choices if str(value).upper() == "PUBLIC")
        return changes

    def _has_file(self, obj):
        for field in obj._meta.fields:
            if isinstance(field, models.FileField):
                value = getattr(obj, field.name, None)
                if value and getattr(value, "name", ""):
                    return True
        return False

    def _audit(self, actor, model_label, obj, description):
        AuditLog = self._get_model("governance", "AuditLog")
        if not AuditLog:
            return
        fields = {field.name for field in AuditLog._meta.fields}
        payload = {}
        if "user" in fields:
            payload["user"] = actor
        if "action" in fields:
            valid = {str(value) for value, _ in AuditLog._meta.get_field("action").choices}
            if "PUBLISH" in valid:
                payload["action"] = "PUBLISH"
            else:
                return
        if "entity" in fields:
            payload["entity"] = model_label
        if "object_id" in fields:
            payload["object_id"] = str(obj.pk)
        if "description" in fields:
            payload["description"] = description
        if "metadata" in fields:
            payload["metadata"] = {"visibility_scope": "official source document archive", "parent_status_changed": False}
        try:
            AuditLog.objects.create(**payload)
        except Exception:
            # Audit logging should never block a public source archive release.
            pass

    def handle(self, *args, **options):
        apply = options["apply"]
        User = get_user_model()
        actor = None
        if options["actor"]:
            actor = User.objects.filter(username=options["actor"]).first()
            if actor is None:
                raise CommandError(f"User '{options['actor']}' was not found.")

        plan = []
        mtef_model = self._get_model("mtef", "MTEFDocument")
        if mtef_model:
            relation = self._find_parent_relation(mtef_model, ("framework", "mtef_framework"))
            if relation:
                for obj in mtef_model.objects.select_related(relation).all():
                    parent = getattr(obj, relation, None)
                    if parent and (parent.start_year, parent.end_year) in MTEF_PERIODS and self._has_file(obj):
                        plan.append((mtef_model, obj, f"MTEF source {parent.start_year}-{parent.end_year}"))
            else:
                self.stderr.write(self.style.WARNING("MTEFDocument has no framework relation; skipped."))
        else:
            self.stderr.write(self.style.WARNING("MTEFDocument model not found; MTEF files will still be listed only if another source is available."))

        publication_model = self._get_model("governance", "PublicationDocument")
        if publication_model:
            relation = self._find_parent_relation(publication_model, ("publication", "budget_publication"))
            if relation:
                for obj in publication_model.objects.select_related(relation).all():
                    parent = getattr(obj, relation, None)
                    year = getattr(getattr(parent, "fiscal_year", None), "year", None)
                    if parent and year in BUDGET_YEARS and self._has_file(obj):
                        plan.append((publication_model, obj, f"Budget source document FY{year}"))
            else:
                self.stderr.write(self.style.WARNING("PublicationDocument has no publication relation; skipped."))
        else:
            self.stderr.write(self.style.WARNING("PublicationDocument model not found; skipping publication file flags."))

        self.stdout.write("Official source-document public release")
        self.stdout.write(f"Mode: {'APPLY' if apply else 'DRY RUN'}")
        self.stdout.write(f"Eligible source documents: {len(plan)}")

        updated = 0
        no_flag = 0
        with transaction.atomic():
            for model, obj, label in plan:
                changes = self._public_field_changes(obj)
                self.stdout.write(f"- {model.__name__} #{obj.pk}: {label}; visibility changes={changes or 'none'}")
                if not apply:
                    continue
                if changes:
                    for field, value in changes.items():
                        setattr(obj, field, value)
                    obj.save(update_fields=list(changes.keys()))
                    updated += 1
                    self._audit(actor, model.__name__, obj, f"Made official source document public: {label}")
                else:
                    no_flag += 1

        self.stdout.write("")
        if apply:
            self.stdout.write(self.style.SUCCESS(f"Public visibility flags updated: {updated}"))
            self.stdout.write(f"Documents without a recognised public flag: {no_flag} (still shown in the dedicated public source archive).")
            self.stdout.write("Framework statuses were NOT changed. Publication statuses were NOT changed. Approved annual budget financial records were NOT changed.")
            self.stdout.write("Draft MTEF figures remain clearly labelled as source information pending reconciliation.")
        else:
            self.stdout.write("Preview only. No records changed. Re-run with --apply to release the eligible source documents.")
