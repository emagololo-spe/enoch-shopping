from django import forms
from django.utils import timezone

from .models import AdCampaign


class AdvertiserCampaignForm(forms.ModelForm):
    class Meta:
        model = AdCampaign
        fields = (
            "name", "description", "budget", "start_date",
            "end_date", "target_country",
        )
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "maxlength": 255}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3, "maxlength": 5000}),
            "budget": forms.NumberInput(attrs={"class": "form-control", "min": "1", "step": "0.01"}),
            "start_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "end_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "target_country": forms.TextInput(attrs={"class": "form-control", "maxlength": 100}),
        }

    def clean_budget(self):
        value = self.cleaned_data["budget"]
        if value <= 0:
            raise forms.ValidationError("Budget must be greater than zero.")
        return value

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end:
            if end <= start:
                self.add_error("end_date", "End date must be after start date.")
            if end <= timezone.now():
                self.add_error("end_date", "Campaign end date must be in the future.")
        return cleaned
