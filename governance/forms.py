from django import forms

from .models import PublicationDocument


class PublicationDocumentForm(forms.ModelForm):
    class Meta:
        model = PublicationDocument
        fields = ["title", "document_type", "file", "is_public"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "maxlength": 255}),
            "document_type": forms.Select(attrs={"class": "form-control"}),
            "file": forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".pdf,application/pdf"}),
        }
