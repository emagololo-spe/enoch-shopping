
from decimal import Decimal
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator,
)
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="children",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending", "Pending approval"
        ACTIVE = "active", "Active"
        REJECTED = "rejected", "Rejected"
        ARCHIVED = "archived", "Archived"

    name = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True)
    description = models.TextField(blank=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )

    # NULL means the product belongs to Enock Shopping Center.
    # A seller profile means it belongs to an outside seller.
    seller = models.ForeignKey(
        "sellers.SellerProfile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="products",
    )

    sku = models.CharField(max_length=80, unique=True)

    price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="UGX")

    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
        help_text="Percentage charged on outside-seller sales.",
    )

    stock_quantity = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(
        default=5,
        validators=[MinValueValidator(0), MaxValueValidator(100000)],
        help_text="Notify the seller when available stock reaches this quantity or lower.",
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "category"]),
            models.Index(fields=["currency", "status"]),
        ]

    @property
    def is_platform_owned(self):
        return self.seller_id is None

    def commission_for_amount(self, amount):
        # Enock's own products always have zero commission.
        if self.is_platform_owned:
            return Decimal("0.00")

        amount = Decimal(str(amount))

        return (
            amount * self.commission_rate / Decimal("100")
        ).quantize(Decimal("0.01"))

    def __str__(self):
        return self.name



class ProductImage(models.Model):
    """A catalogue image may reference only a fully released safe media asset."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="images",
    )
    asset = models.OneToOneField(
        "integrations.GeneralMediaAsset",
        on_delete=models.PROTECT,
        related_name="catalogue_image",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_catalogue_images",
    )
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-is_primary", "created_at", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("product",),
                condition=models.Q(is_primary=True),
                name="catalog_one_primary_image",
            ),
        ]

    def clean(self):
        super().clean()
        asset = self.asset
        if asset.asset_type != asset.AssetType.PRODUCT_IMAGE:
            raise ValidationError({"asset": "Only product-image media can be attached to a product."})
        if asset.parent_type != "catalog_product" or asset.parent_id != self.product_id:
            raise ValidationError({"asset": "The image must have been uploaded for this exact catalogue product."})
        if (
            asset.processing_status != asset.ProcessingStatus.RELEASED
            or asset.moderation_status != asset.ModerationStatus.APPROVED
            or not asset.scanned_at
            or not asset.moderation_reviewed_at
            or not asset.released_at
        ):
            raise ValidationError({"asset": "The image must pass malware scanning, moderation and release before catalogue use."})
        if asset.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise ValidationError({"asset": "Only JPEG, PNG and WebP product images are supported."})
        if asset.storage_backend != "s3-media-quarantine":
            raise ValidationError({"asset": "The image must remain in the verified private media store."})
        if self.product.seller_id:
            seller_user_id = self.product.seller.user_id
            if asset.owner_id != seller_user_id or self.created_by_id != seller_user_id:
                raise ValidationError("A seller may attach only their own released image to their product.")
        else:
            if not self.created_by_id or not self.created_by.is_staff:
                raise ValidationError("Only authorised staff may attach images to platform-owned products.")
            if asset.owner_id not in (None, self.created_by_id):
                raise ValidationError({"asset": "The platform image owner does not match the authorised staff actor."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Image for {self.product_id} (asset {self.asset_id})"


class StockMovement(models.Model):
    """Append-only audit record for every available-stock balance change."""

    class MovementType(models.TextChoices):
        SELLER_ADJUSTMENT = "seller_adjustment", "Seller adjustment"
        COUNT_RECONCILIATION = "count_reconciliation", "Approved count reconciliation"
        ORDER_RESERVED = "order_reserved", "Order stock reserved"
        RESERVATION_RELEASED = "reservation_released", "Reservation released"
        RETURN_RESTOCK = "return_restock", "Approved return restock"

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="stock_movements"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="catalog_stock_movements",
    )
    quantity_delta = models.IntegerField()
    quantity_before = models.PositiveIntegerField()
    quantity_after = models.PositiveIntegerField()
    reason = models.CharField(max_length=300)
    movement_type = models.CharField(
        max_length=24, choices=MovementType.choices,
        default=MovementType.SELLER_ADJUSTMENT,
    )
    source_reference = models.CharField(max_length=100, blank=True, db_index=True)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(quantity_delta=0),
                name="catalog_stock_movement_nonzero",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_after__gte=0),
                name="catalog_stock_movement_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=("product", "-created_at"), name="catalog_sto_product_7c0a21_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Stock movement records are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Stock movement records cannot be deleted.")

    def __str__(self):
        return f"Stock movement for product #{self.product_id}: {self.quantity_delta:+d}"


class InventoryAdjustmentRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="inventory_adjustment_requests"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="inventory_adjustment_requests",
    )
    quantity_delta = models.IntegerField()
    reason = models.CharField(max_length=300)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="reviewed_inventory_adjustments",
    )
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(quantity_delta=0),
                name="catalog_inventory_request_nonzero",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="cat_invreq_status_created_idx"),
        ]

    def __str__(self):
        return f"Inventory adjustment request #{self.pk} ({self.status})"


class InventoryCountSubmission(models.Model):
    """Immutable seller count snapshot awaiting independent supervisor review.

    Quantities represent sellable/available stock only, not reserved orders or
    total physical stock. Review logic must compare the live balance with the
    captured system balance before applying any variance.
    """
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        STALE = "stale", "Stale — recount required"

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="inventory_count_submissions"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="inventory_count_submissions",
    )
    system_available_quantity = models.PositiveIntegerField()
    counted_available_quantity = models.PositiveIntegerField()
    variance = models.IntegerField()
    reason = models.CharField(max_length=500)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="reviewed_inventory_counts",
    )
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(variance=models.F("counted_available_quantity") - models.F("system_available_quantity")),
                name="catalog_count_variance_matches",
            ),
            models.UniqueConstraint(
                fields=("product",),
                condition=models.Q(status="pending"),
                name="catalog_one_pending_stock_count",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="cat_count_status_created_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            original = type(self).objects.filter(pk=self.pk).first()
            if original and any(
                getattr(original, field) != getattr(self, field)
                for field in (
                    "product_id", "actor_id", "system_available_quantity",
                    "counted_available_quantity", "variance", "reason",
                    "idempotency_key", "created_at",
                )
            ):
                raise ValidationError("Submitted inventory count evidence is immutable.")
        if self.variance != self.counted_available_quantity - self.system_available_quantity:
            raise ValidationError("Variance must equal counted available stock minus captured system stock.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Inventory count submissions cannot be deleted.")

    def __str__(self):
        return f"Inventory count #{self.pk} for product #{self.product_id} ({self.status})"
