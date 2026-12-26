from django import forms
from .models import SupportTicket, TicketReply


class SupportTicketForm(forms.ModelForm):
    class Meta:
        model = SupportTicket
        fields = ("subject", "category")
        widgets = {
            "subject": forms.TextInput(attrs={"class": "form-control", "maxlength": 160}),
            "category": forms.Select(attrs={"class": "form-select"}),
        }


class TicketReplyForm(forms.ModelForm):
    class Meta:
        model = TicketReply
        fields = ("body",)
        widgets = {"body": forms.Textarea(attrs={"class": "form-control", "rows": 4, "maxlength": 5000, "placeholder": "Describe the issue or add an update..."})}
