from django.core.exceptions import ValidationError
from django.db import models


class OrderTaxSnapshot(models.Model):
    """Immutable record of the tax assessment state captured when an order is placed."""

    class Status(models.TextChoices):
        NOT_CONFIGURED = "not_configured", "Not configured"
        ASSESSED = "assessed", "Assessed"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    order = models.OneToOneField(
        "orders.Order", on_delete=models.PROTECT, related_name="tax_snapshot"
    )
    jurisdiction_country = models.CharField(max_length=100)
    currency = models.CharField(max_length=10)
    taxable_subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    taxable_shipping = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.NOT_CONFIGURED
    )
    rule_code = models.CharField(max_length=48, blank=True)
    rule_name = models.CharField(max_length=160, blank=True)
    tax_type = models.CharField(max_length=16, blank=True)
    rate = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    is_inclusive = models.BooleanField(default=False)
    source_reference = models.CharField(max_length=240, blank=True)
    evidence_reference = models.CharField(max_length=240, blank=True)
    assessment_note = models.TextField(blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(taxable_subtotal__gte=0),
                name="orders_tax_subtotal_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(taxable_shipping__gte=0),
                name="orders_tax_shipping_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_amount__gte=0),
                name="orders_tax_amount_nonnegative",
            ),
        ]

    def clean(self):
        if self.status == self.Status.ASSESSED:
            required = {
                "rule_code": self.rule_code,
                "rule_name": self.rule_name,
                "tax_type": self.tax_type,
                "source_reference": self.source_reference,
                "evidence_reference": self.evidence_reference,
            }
            errors = {
                field: "An assessed tax snapshot requires approved rule and evidence details."
                for field, value in required.items()
                if not value or not value.strip()
            }
            if self.rate is None or self.rate < 0 or self.rate > 100:
                errors["rate"] = "An assessed tax snapshot requires a rate from 0 to 100."
            if errors:
                raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and OrderTaxSnapshot.objects.filter(pk=self.pk).exists():
            raise ValidationError("Order tax snapshots are immutable.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Order tax snapshots cannot be deleted.")

    def __str__(self):
        return f"Tax snapshot for order #{self.order_id} ({self.status})"
