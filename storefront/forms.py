from django import forms

from catalog.models import Category, Product


class SellerProductForm(forms.ModelForm):
    """Seller-editable fields only; ownership, SKU, price currency and status are server-controlled."""

    class Meta:
        model = Product
        fields = ["name", "description", "category", "price", "stock_quantity"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "maxlength": 220}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "min": "0", "step": "0.01"}),
            "stock_quantity": forms.NumberInput(attrs={"class": "form-control", "min": "0", "step": "1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            is_active=True
        ).order_by("name")
