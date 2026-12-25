from django import forms
from django.utils import timezone

from .models import AdCampaign, Banner, ProductPromotion
from catalog.models import Product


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



class AdvertiserBannerForm(forms.ModelForm):
    class Meta:
        model = Banner
        fields = ("campaign", "title", "image", "link_url", "size", "placement")
        widgets = {
            "campaign": forms.Select(attrs={"class": "form-select"}),
            "title": forms.TextInput(attrs={"class": "form-control", "maxlength": 255}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
            "link_url": forms.URLInput(attrs={"class": "form-control", "placeholder": "https://"}),
            "size": forms.Select(attrs={"class": "form-select"}),
            "placement": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.is_authenticated:
            self.fields["campaign"].queryset = AdCampaign.objects.filter(
                advertiser=user, status__in=("draft", "rejected"),
            )
        else:
            self.fields["campaign"].queryset = AdCampaign.objects.none()



class AdvertiserProductPromotionForm(forms.ModelForm):
    class Meta:
        model = ProductPromotion
        fields = (
            "campaign", "product", "discount_type", "discount_value",
            "promotion_text", "badge_text",
        )
        widgets = {
            "campaign": forms.Select(attrs={"class": "form-select"}),
            "product": forms.Select(attrs={"class": "form-select"}),
            "discount_type": forms.Select(attrs={"class": "form-select"}),
            "discount_value": forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
            "promotion_text": forms.TextInput(attrs={"class": "form-control", "maxlength": 200}),
            "badge_text": forms.TextInput(attrs={"class": "form-control", "maxlength": 50}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.is_authenticated:
            self.fields["campaign"].queryset = AdCampaign.objects.filter(
                advertiser=user, status__in=("draft", "rejected"),
            )
            self.fields["product"].queryset = Product.objects.filter(
                seller__user=user,
                seller__status="verified",
                status=Product.Status.ACTIVE,
            ).order_by("name")
        else:
            self.fields["campaign"].queryset = AdCampaign.objects.none()
            self.fields["product"].queryset = Product.objects.none()

    def clean(self):
        cleaned = super().clean()
        discount_type = cleaned.get("discount_type")
        value = cleaned.get("discount_value")
        product = cleaned.get("product")
        if value is not None and value <= 0:
            self.add_error("discount_value", "Discount value must be greater than zero.")
        if discount_type == "percentage" and value is not None and value > 100:
            self.add_error("discount_value", "Percentage discount cannot exceed 100%.")
        if discount_type == "fixed" and product and value is not None and value > product.price:
            self.add_error("discount_value", "Fixed discount cannot exceed the product price.")
        return cleaned
