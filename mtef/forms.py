from django import forms
from django.core.exceptions import ValidationError

from .models import MTEFFramework


class MTEFFrameworkForm(forms.ModelForm):
    """
    Form for preparing a three-year MTEF framework.

    Frameworks created through this form begin as DRAFT.
    Approval is handled through a separate workflow.
    """

    class Meta:
        model = MTEFFramework

        fields = [
            "title",
            "start_year",
            "fiscal_strategy",
            "government_priorities",
            "fiscal_risks",
            "notes",
        ]

        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": (
                        "e.g. Zamfara State MTEF 2027-2029"
                    ),
                }
            ),
            "start_year": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "min": 1900,
                    "max": 9997,
                }
            ),
            "fiscal_strategy": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 5,
                }
            ),
            "government_priorities": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 5,
                }
            ),
            "fiscal_risks": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                }
            ),
        }

    def clean_start_year(self):
        year = self.cleaned_data["start_year"]

        if year < 1900 or year > 9997:
            raise ValidationError(
                "Enter a valid four-digit start year."
            )

        return year

    def clean(self):
        cleaned_data = super().clean()

        start_year = cleaned_data.get("start_year")

        if start_year is not None:
            end_year = start_year + 2

            if end_year > 9999:
                self.add_error(
                    "start_year",
                    "The three-year planning period "
                    "must remain within the four-digit fiscal-year range."
                )

        return cleaned_data

    def save(self, commit=True):
        framework = super().save(commit=False)

        framework.end_year = framework.start_year + 2

        if framework._state.adding:
            framework.status = "DRAFT"

        if commit:
            framework.full_clean()
            framework.save()
            self.save_m2m()

        return framework


from .models import MacroeconomicAssumption


class MacroeconomicAssumptionForm(forms.ModelForm):
    """
    Form for entering annual MTEF macroeconomic assumptions.
    """

    class Meta:
        model = MacroeconomicAssumption

        fields = [
            "fiscal_year",
            "gdp_growth_rate",
            "inflation_rate",
            "exchange_rate",
            "crude_oil_price",
            "oil_production",
            "notes",
        ]

        widgets = {
            "fiscal_year": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "min": "2020",
                    "max": "9999",
                }
            ),
            "gdp_growth_rate": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.01",
                }
            ),
            "inflation_rate": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.01",
                }
            ),
            "exchange_rate": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.01",
                    "min": "0",
                }
            ),
            "crude_oil_price": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.01",
                    "min": "0",
                }
            ),
            "oil_production": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.001",
                    "min": "0",
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                }
            ),
        }

    def __init__(self, *args, framework=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.framework = framework

        if framework is not None:
            self.fields["fiscal_year"].widget.attrs.update({
                "min": framework.start_year,
                "max": framework.end_year,
            })
        self.configure_economic_guidance()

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
                    "selected MTEF planning period."
                )

        return year

    def clean(self):
        cleaned_data = super().clean()

        for field in [
            "exchange_rate",
            "crude_oil_price",
            "oil_production",
        ]:
            value = cleaned_data.get(field)

            if value is not None and value < 0:
                self.add_error(
                    field,
                    "Value cannot be negative."
                )

        return cleaned_data


    def configure_economic_guidance(self):
        """Apply user-friendly labels and descriptions."""
        guidance = {
            "fiscal_year": (
                "Fiscal Year",
                "Select a year within the three-year MTEF period."
            ),
            "gdp_growth_rate": (
                "GDP Growth Rate (%)",
                "Enter the projected annual real GDP growth rate."
            ),
            "inflation_rate": (
                "Inflation Rate (%)",
                "Enter the projected annual inflation rate."
            ),
            "exchange_rate": (
                "Exchange Rate (NGN per USD)",
                "Enter the projected naira value of one US dollar."
            ),
            "crude_oil_price": (
                "Crude Oil Price (USD per barrel)",
                "Enter the projected crude oil benchmark price."
            ),
            "oil_production": (
                "Oil Production (million barrels per day)",
                "Enter the projected daily oil production in millions of barrels."
            ),
            "notes": (
                "Assumptions and Supporting Notes",
                "Record the source, date, and basis of the projections."
            ),
        }

        for name, (label, description) in guidance.items():
            if name in self.fields:
                self.fields[name].label = label
                self.fields[name].help_text = description



from .models import MTEFDocument


class MTEFDocumentForm(forms.ModelForm):
    class Meta:
        model = MTEFDocument
        fields = ["title", "description", "document_type", "file", "is_public"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "document_type": forms.Select(attrs={"class": "form-control"}),
            "file": forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".pdf,.xlsx,.xls,.docx,.doc"}),
        }
