from django.db import transaction
from rest_framework import serializers

from .models import BusinessDivision, ExpenseCategory, Budget, Expense, FinanceAuditEvent


class BusinessDivisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessDivision
        fields = ["id", "code", "name", "description", "is_active", "created_at"]
        read_only_fields = fields


class ExpenseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ["id", "code", "name", "description", "is_active"]
        read_only_fields = fields


class BudgetSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source="division.name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Budget
        fields = [
            "id", "division", "division_name", "category", "category_name",
            "period_start", "period_end", "amount", "currency", "status",
            "created_by", "approved_by", "approved_at", "created_at",
        ]
        read_only_fields = ["id", "status", "created_by", "approved_by", "approved_at", "created_at"]

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ASCII currency code.")
        return value

    def validate(self, attrs):
        start = attrs.get("period_start", getattr(self.instance, "period_start", None))
        end = attrs.get("period_end", getattr(self.instance, "period_end", None))
        if start and end and end < start:
            raise serializers.ValidationError({"period_end": "The budget end date cannot be earlier than its start date."})
        division = attrs.get("division", getattr(self.instance, "division", None))
        category = attrs.get("category", getattr(self.instance, "category", None))
        if division and not division.is_active:
            raise serializers.ValidationError({"division": "Select an active business division."})
        if category and not category.is_active:
            raise serializers.ValidationError({"category": "Select an active expense category."})
        return attrs


class ExpenseSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source="division.name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    submitted_by_name = serializers.CharField(source="submitted_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True)
    paid_by_name = serializers.CharField(source="paid_by.username", read_only=True)

    class Meta:
        model = Expense
        fields = [
            "id", "division", "division_name", "category", "category_name",
            "description", "amount", "currency", "expense_date", "status",
            "submitted_by", "submitted_by_name", "reviewed_by", "reviewed_by_name",
            "reviewed_at", "review_note", "paid_by", "paid_by_name", "paid_at",
            "payment_reference", "evidence_reference", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "status", "submitted_by", "reviewed_by", "reviewed_by_name",
            "reviewed_at", "review_note", "paid_by", "paid_by_name", "paid_at",
            "payment_reference", "evidence_reference", "created_at", "updated_at",
        ]

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ASCII currency code.")
        return value

    def validate(self, attrs):
        division = attrs.get("division")
        category = attrs.get("category")
        if division and not division.is_active:
            raise serializers.ValidationError({"division": "Select an active business division."})
        if category and not category.is_active:
            raise serializers.ValidationError({"category": "Select an active expense category."})
        return attrs


class FinanceAuditEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = FinanceAuditEvent
        fields = ["id", "entity_type", "object_id", "action", "actor", "actor_name", "note", "metadata", "created_at"]
        read_only_fields = fields


from .models import IncomeRecord


class IncomeRecordSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source="division.name", read_only=True)
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True)
    verified_by_name = serializers.CharField(source="verified_by.username", read_only=True)

    class Meta:
        model = IncomeRecord
        fields = ["id", "division", "division_name", "description", "amount", "currency",
                  "income_date", "source_reference", "evidence_reference", "status",
                  "recorded_by", "recorded_by_name", "verified_by", "verified_by_name",
                  "verified_at", "verification_note", "created_at"]
        read_only_fields = ["id", "status", "recorded_by", "recorded_by_name", "verified_by",
                            "verified_by_name", "verified_at", "verification_note", "created_at"]

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ASCII currency code.")
        return value

    def validate_division(self, value):
        if not value.is_active:
            raise serializers.ValidationError("Select an active business division.")
        return value

    def validate_evidence_reference(self, value):
        return value.strip()


from .models import AssetRecord


class AssetRecordSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source="division.name", read_only=True)
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True)

    class Meta:
        model = AssetRecord
        fields = [
            "id", "division", "division_name", "asset_tag", "asset_type", "name",
            "description", "manufacturer", "model_number", "serial_number",
            "acquired_on", "acquisition_cost", "currency", "condition", "location",
            "custodian_name", "source_reference", "evidence_reference",
            "recorded_by", "recorded_by_name", "created_at",
        ]
        read_only_fields = ["id", "recorded_by", "recorded_by_name", "created_at"]

    def validate_asset_tag(self, value):
        return value.strip().upper()

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ASCII currency code.")
        return value

    def validate_division(self, value):
        if not value.is_active:
            raise serializers.ValidationError("Select an active business division.")
        return value

    def validate(self, attrs):
        if not attrs.get("source_reference", "").strip():
            raise serializers.ValidationError({"source_reference": "A purchase or acquisition reference is required."})
        if not attrs.get("evidence_reference", "").strip():
            raise serializers.ValidationError({"evidence_reference": "An evidence reference is required."})
        return attrs

from .models import AssetEvent


class AssetEventSerializer(serializers.ModelSerializer):
    asset_tag = serializers.CharField(source="asset.asset_tag", read_only=True)
    submitted_by_name = serializers.CharField(source="submitted_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True)

    class Meta:
        model = AssetEvent
        fields = [
            "id", "asset", "asset_tag", "event_type", "event_date", "description",
            "previous_custodian", "new_custodian", "previous_location", "new_location",
            "condition", "service_provider", "cost", "currency", "source_reference",
            "evidence_reference", "status", "submitted_by", "submitted_by_name",
            "reviewed_by", "reviewed_by_name", "reviewed_at", "review_note", "created_at",
        ]
        read_only_fields = [
            "id", "status", "submitted_by", "submitted_by_name", "reviewed_by",
            "reviewed_by_name", "reviewed_at", "review_note", "created_at",
        ]

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ASCII currency code.")
        return value

    def validate(self, attrs):
        event_type = attrs.get("event_type")
        if event_type == AssetEvent.EventType.CUSTODY_TRANSFER:
            if not attrs.get("new_custodian", "").strip() or not attrs.get("new_location", "").strip():
                raise serializers.ValidationError("A custody transfer requires the new custodian and location.")
        if event_type == AssetEvent.EventType.MAINTENANCE and not attrs.get("service_provider", "").strip():
            raise serializers.ValidationError({"service_provider": "Enter the maintenance provider."})
        if event_type == AssetEvent.EventType.CONDITION_REVIEW and not attrs.get("condition"):
            raise serializers.ValidationError({"condition": "Select the assessed condition."})
        if not attrs.get("source_reference", "").strip() or not attrs.get("evidence_reference", "").strip():
            raise serializers.ValidationError("Source and evidence references are required.")
        return attrs


from .models import LedgerAccount, JournalEntry, JournalLine


class LedgerAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = LedgerAccount
        fields = ["id", "code", "name", "account_type", "normal_balance", "description", "is_active", "is_system", "created_at"]
        read_only_fields = ["id", "is_system", "created_at"]

    def validate(self, attrs):
        account_type = attrs.get("account_type", getattr(self.instance, "account_type", None))
        normal = attrs.get("normal_balance", getattr(self.instance, "normal_balance", None))
        expected = "debit" if account_type in {"asset", "expense"} else "credit"
        if normal != expected:
            raise serializers.ValidationError({"normal_balance": "Normal balance must match account type."})
        if self.instance and self.instance.journal_lines.exists():
            for field in ("code", "account_type", "normal_balance"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError({field: "Used account coding cannot be changed."})
        return attrs


class JournalLineInputSerializer(serializers.Serializer):
    account = serializers.PrimaryKeyRelatedField(queryset=LedgerAccount.objects.filter(is_active=True))
    debit = serializers.DecimalField(max_digits=16, decimal_places=2, required=False, default="0.00", min_value=0)
    credit = serializers.DecimalField(max_digits=16, decimal_places=2, required=False, default="0.00", min_value=0)
    memo = serializers.CharField(max_length=240, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        debit, credit = attrs["debit"], attrs["credit"]
        if (debit > 0) == (credit > 0):
            raise serializers.ValidationError("Each journal line must contain either a positive debit or a positive credit, not both.")
        return attrs


class JournalEntryWriteSerializer(serializers.ModelSerializer):
    lines = JournalLineInputSerializer(many=True, write_only=True)

    class Meta:
        model = JournalEntry
        fields = ["id", "reference", "entry_date", "description", "currency", "lines"]
        read_only_fields = ["id"]

    def validate_reference(self, value):
        return value.strip().upper()

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ASCII currency code.")
        return value

    def validate_lines(self, value):
        if len(value) < 2:
            raise serializers.ValidationError("A journal requires at least two lines.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        lines = validated_data.pop("lines")
        journal = JournalEntry.objects.create(created_by=self.context["request"].user, **validated_data)
        JournalLine.objects.bulk_create([
            JournalLine(journal=journal, **line) for line in lines
        ])
        FinanceAuditEvent.objects.create(
            entity_type="journal", object_id=journal.pk, action="draft_created",
            actor=self.context["request"].user,
            note="Journal draft created; it has no effect on posted balances.",
            metadata={"reference": journal.reference, "currency": journal.currency, "line_count": len(lines)},
        )
        return journal


class JournalEntryReadSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)
    posted_by_name = serializers.CharField(source="posted_by.username", read_only=True)
    lines = serializers.SerializerMethodField()

    class Meta:
        model = JournalEntry
        fields = ["id", "reference", "entry_date", "description", "currency", "is_closing_entry", "status",
                  "created_by", "created_by_name", "posted_by", "posted_by_name",
                  "posted_at", "created_at", "lines"]

    def get_lines(self, obj):
        return [{
            "id": line.pk, "account": line.account_id, "account_code": line.account.code,
            "account_name": line.account.name, "debit": str(line.debit),
            "credit": str(line.credit), "memo": line.memo,
        } for line in obj.lines.select_related("account").all()]
