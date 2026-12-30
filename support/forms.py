from django import forms
from django.core.exceptions import ValidationError
from .models import SupportTicket, TicketReply
from orders.models import Order


class SupportTicketForm(forms.ModelForm):
    description = forms.CharField(
        min_length=10, max_length=5000,
        widget=forms.Textarea(attrs={
            "class": "form-control", "rows": 5, "maxlength": 5000,
            "placeholder": "Explain what happened, what you need help with, and any useful reference details.",
        }),
        help_text="Please provide at least 10 characters. Do not include passwords, PINs or one-time codes.",
    )

    def clean_description(self):
        value = self.cleaned_data["description"].strip()
        if len(value) < 10:
            raise ValidationError("Please provide at least 10 characters describing the issue.")
        return value

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["related_order"].required = False
        self.fields["related_order"].queryset = (
            Order.objects.filter(user=user).order_by("-created_at")
            if user and user.is_authenticated else
            Order.objects.none()
        )
        self.fields["related_order"].label = "Related order (optional)"
        self.fields["related_order"].empty_label = "Not related to a specific order"
        self.fields["related_order"].widget.attrs.update({"class": "form-select"})

    class Meta:
        model = SupportTicket
        fields = ("subject", "category", "related_order")
        widgets = {
            "subject": forms.TextInput(attrs={"class": "form-control", "maxlength": 160}),
            "category": forms.Select(attrs={"class": "form-select"}),
        }


class TicketReplyForm(forms.ModelForm):
    class Meta:
        model = TicketReply
        fields = ("body",)
        widgets = {"body": forms.Textarea(attrs={"class": "form-control", "rows": 4, "maxlength": 5000, "placeholder": "Describe the issue or add an update..."})}
