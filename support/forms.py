from django import forms
from .models import SupportTicket, TicketReply


class SupportTicketForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["related_order"].required = False
        self.fields["related_order"].queryset = (
            __import__("orders.models", fromlist=["Order"]).Order.objects.filter(user=user).order_by("-created_at")
            if user and user.is_authenticated else
            __import__("orders.models", fromlist=["Order"]).Order.objects.none()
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
