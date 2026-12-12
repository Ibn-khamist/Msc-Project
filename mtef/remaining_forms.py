
from django import forms
from django.core.exceptions import ValidationError

from .models import (
    MTEFRevenueProjection,
    MTEFExpenditureCeiling,
)


class FrameworkBoundForm(forms.ModelForm):

    def __init__(self, *args, framework=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.framework = framework

        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-control"
            )

        if framework is not None:
            self.fields["fiscal_year"].widget.attrs.update({
                "min": framework.start_year,
                "max": framework.end_year,
            })

    def clean_fiscal_year(self):
        year = self.cleaned_data["fiscal_year"]

        if self.framework is not None:
            if not (
                self.framework.start_year
                <= year
                <= self.framework.end_year
            ):
                raise ValidationError(
                    "Fiscal year must fall within the "
                    "selected MTEF period."
                )

        return year

    def clean(self):
        cleaned = super().clean()

        amount_field = self.amount_field
        amount = cleaned.get(amount_field)

        if amount is not None and amount < 0:
            self.add_error(
                amount_field,
                "Amount cannot be negative."
            )

        return cleaned


class RevenueProjectionForm(FrameworkBoundForm):

    amount_field = "projected_amount"

    class Meta:
        model = MTEFRevenueProjection
        fields = [
            "fiscal_year",
            "economic_code",
            "revenue_category",
            "projected_amount",
            "assumptions",
            "notes",
        ]

        labels = {
            "fiscal_year": "Fiscal Year",
            "economic_code": "Revenue Economic Code",
            "revenue_category": "Revenue Category",
            "projected_amount": "Projected Revenue (NGN)",
            "assumptions": "Projection Assumptions",
            "notes": "Supporting Notes",
        }

        widgets = {
            "assumptions": forms.Textarea(
                attrs={"rows": 3}
            ),
            "notes": forms.Textarea(
                attrs={"rows": 3}
            ),
            "projected_amount": forms.NumberInput(
                attrs={"min": "0", "step": "0.01"}
            ),
        }

    def clean(self):
        cleaned = super().clean()

        if self.framework is not None:
            year = cleaned.get("fiscal_year")
            code = cleaned.get("economic_code")
            category = cleaned.get("revenue_category")

            if all(
                value is not None
                for value in (year, code, category)
            ):
                existing = MTEFRevenueProjection.objects.filter(
                    framework=self.framework,
                    fiscal_year=year,
                    economic_code=code,
                    revenue_category=category,
                )

                if self.instance.pk:
                    existing = existing.exclude(
                        pk=self.instance.pk
                    )

                if existing.exists():
                    self.add_error(
                        "economic_code",
                        "A projection already exists for "
                        "this year, code and category."
                    )

        return cleaned


class ExpenditureCeilingForm(FrameworkBoundForm):

    amount_field = "ceiling_amount"

    class Meta:
        model = MTEFExpenditureCeiling
        fields = [
            "fiscal_year",
            "mda",
            "expenditure_category",
            "ceiling_amount",
            "justification",
            "notes",
        ]

        labels = {
            "fiscal_year": "Fiscal Year",
            "mda": "Ministry, Department or Agency",
            "expenditure_category": "Expenditure Category",
            "ceiling_amount": "Expenditure Ceiling (NGN)",
            "justification": "Ceiling Justification",
            "notes": "Supporting Notes",
        }

        widgets = {
            "justification": forms.Textarea(
                attrs={"rows": 3}
            ),
            "notes": forms.Textarea(
                attrs={"rows": 3}
            ),
            "ceiling_amount": forms.NumberInput(
                attrs={"min": "0", "step": "0.01"}
            ),
        }

    def clean(self):
        cleaned = super().clean()

        if self.framework is not None:
            year = cleaned.get("fiscal_year")
            mda = cleaned.get("mda")
            category = cleaned.get("expenditure_category")

            if all(
                value is not None
                for value in (year, mda, category)
            ):
                existing = MTEFExpenditureCeiling.objects.filter(
                    framework=self.framework,
                    fiscal_year=year,
                    mda=mda,
                    expenditure_category=category,
                )

                if self.instance.pk:
                    existing = existing.exclude(
                        pk=self.instance.pk
                    )

                if existing.exists():
                    self.add_error(
                        "mda",
                        "A ceiling already exists for "
                        "this year, MDA and category."
                    )

        return cleaned
