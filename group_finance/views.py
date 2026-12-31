from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, F, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import ETGFinancePermission, ETGFinanceSupervisorPermission

from commissions.models import CommissionEntry, RefundAdjustment
from orders.models import Order, RefundRequest
from payments.models import Payment
from sellers.models import SellerPayout, SellerProfile

from .models import AccountingPeriod, JournalLine, BusinessDivision, ExpenseCategory, Budget, Expense, FinanceAuditEvent, IncomeRecord, AssetRecord, AssetEvent, LedgerAccount, JournalEntry
from .serializers import (
    BusinessDivisionSerializer, ExpenseCategorySerializer,
    BudgetSerializer, ExpenseSerializer, FinanceAuditEventSerializer, IncomeRecordSerializer, AssetRecordSerializer, AssetEventSerializer,
    LedgerAccountSerializer, JournalEntryWriteSerializer, JournalEntryReadSerializer,
)
from .services import approve_budget, review_expense, settle_expense, review_income_record, review_asset_event, post_journal_entry, close_accounting_period, post_marketplace_delivery_fee_entry


ZERO = Decimal("0.00")


class StaffAPIView(APIView):
    permission_classes = [ETGFinancePermission]


class DivisionListView(generics.ListAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = BusinessDivisionSerializer
    queryset = BusinessDivision.objects.filter(is_active=True)


class ExpenseCategoryListView(generics.ListAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = ExpenseCategorySerializer
    queryset = ExpenseCategory.objects.filter(is_active=True)


class BudgetListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = BudgetSerializer
    queryset = Budget.objects.select_related("division", "category", "created_by", "approved_by")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class BudgetApproveView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            budget = approve_budget(pk, request.user)
        except Budget.DoesNotExist:
            return Response({"detail": "Budget not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(BudgetSerializer(budget).data)


class ExpenseListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = ExpenseSerializer
    queryset = Expense.objects.select_related(
        "division", "category", "submitted_by", "reviewed_by", "paid_by"
    )

    def get_queryset(self):
        queryset = super().get_queryset()
        for field in ("division", "status", "currency"):
            value = self.request.query_params.get(field)
            if value:
                lookup = "division_id" if field == "division" else field
                queryset = queryset.filter(**{lookup: value.upper() if field == "currency" else value})
        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")
        if start:
            queryset = queryset.filter(expense_date__gte=start)
        if end:
            queryset = queryset.filter(expense_date__lte=end)
        return queryset

    def perform_create(self, serializer):
        serializer.save(submitted_by=self.request.user, status=Expense.Status.SUBMITTED)


class ExpenseReviewView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            expense = review_expense(
                pk, request.user,
                request.data.get("decision", ""),
                request.data.get("review_note", ""),
            )
        except Expense.DoesNotExist:
            return Response({"detail": "Expense not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(ExpenseSerializer(expense).data)


class ExpenseSettleView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            expense = settle_expense(
                pk, request.user,
                request.data.get("payment_reference", ""),
                request.data.get("evidence_reference", ""),
            )
        except Expense.DoesNotExist:
            return Response({"detail": "Expense not found."}, status=404)
        except (DjangoValidationError, AttributeError) as exc:
            messages = exc.messages if isinstance(exc, DjangoValidationError) else ["Invalid expense request."]
            return Response({"detail": messages}, status=400)
        return Response(ExpenseSerializer(expense).data)


class FinanceAuditEventListView(generics.ListAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = FinanceAuditEventSerializer
    queryset = FinanceAuditEvent.objects.select_related("actor")


class SellerPayoutReviewView(StaffAPIView):
    """Finance supervisor review of a seller payout request."""

    etg_sensitive_action = True

    def post(self, request, pk):
        from sellers.models import SellerPayout
        from .services import review_seller_payout

        try:
            payout = review_seller_payout(
                pk, request.user, request.data.get("decision", ""),
                request.data.get("note", ""),
            )
        except SellerPayout.DoesNotExist:
            return Response({"detail": "Seller payout not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": payout.pk, "status": payout.status,
            "reviewed_by": payout.reviewed_by.username,
            "reviewed_at": payout.reviewed_at.isoformat(),
        })


class SellerPayoutSettleView(StaffAPIView):
    """Record externally completed seller payment with evidence and ledger posting."""

    etg_sensitive_action = True

    def post(self, request, pk):
        from sellers.models import SellerPayout
        from .services import settle_seller_payout_with_evidence

        try:
            payout = settle_seller_payout_with_evidence(
                pk, request.user,
                request.data.get("provider_reference", ""),
                request.data.get("evidence_reference", ""),
                request.data.get("refund_reconciliation_reference", ""),
            )
        except SellerPayout.DoesNotExist:
            return Response({"detail": "Seller payout not found."}, status=404)
        except (DjangoValidationError, ValueError) as exc:
            messages = exc.messages if isinstance(exc, DjangoValidationError) else ["Invalid seller payout request."]
            return Response({"detail": messages}, status=400)
        return Response({
            "id": payout.pk, "status": payout.status,
            "amount": str(payout.amount), "currency": payout.currency,
            "provider_reference": payout.provider_reference,
            "settlement_evidence_reference": payout.settlement_evidence_reference,
            "refund_reconciliation_reference": payout.refund_reconciliation_reference,
            "settled_by": payout.settled_by.username,
            "settled_at": payout.settled_at.isoformat(),
            "ledger_posted": True,
        })


class FinanceOperationsQueueView(StaffAPIView):
    """Read-only combined refund and seller-payout queues for Finance staff."""

    def get(self, request):
        try:
            limit = int(request.query_params.get("limit", "50"))
        except (TypeError, ValueError):
            return Response({"detail": "limit must be an integer from 1 to 100."}, status=400)
        if limit < 1 or limit > 100:
            return Response({"detail": "limit must be between 1 and 100."}, status=400)

        status_filter = request.query_params.get("status", "").strip()
        refund_status = request.query_params.get("refund_status", status_filter).strip()
        payout_status = request.query_params.get("payout_status", status_filter).strip()

        refunds = RefundRequest.objects.select_related(
            "order_item", "order_item__order", "customer", "reviewed_by"
        ).prefetch_related("events__actor").order_by("-created_at")
        payouts = SellerPayout.objects.select_related(
            "seller", "seller__user", "reviewed_by", "settled_by"
        ).prefetch_related("events__actor").order_by("-created_at")
        if refund_status:
            refunds = refunds.filter(status=refund_status)
        if payout_status:
            payouts = payouts.filter(status=payout_status)

        refund_rows = []
        for item in refunds[:limit]:
            refund_rows.append({
                "id": item.pk,
                "order_id": item.order_item.order_id,
                "product_name": item.order_item.product_name,
                "customer": item.customer.username,
                "amount": format(item.requested_amount, ".2f"),
                "currency": item.order_item.order.currency,
                "status": item.status,
                "provider_refund_confirmed": item.status == RefundRequest.Status.REFUNDED,
                "settlement_stage": (
                    "provider_confirmed"
                    if item.status == RefundRequest.Status.REFUNDED
                    else "awaiting_provider_refund"
                    if item.status == RefundRequest.Status.APPROVED
                    else "finance_review_required"
                    if item.status == RefundRequest.Status.PENDING
                    else "closed_without_refund"
                ),
                "reason": item.reason,
                "review_note": item.review_note,
                "reviewed_by": item.reviewed_by.username if item.reviewed_by_id else None,
                "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
                "created_at": item.created_at.isoformat(),
                "history": [{
                    "from_status": event.from_status,
                    "to_status": event.to_status,
                    "action": event.action,
                    "actor": event.actor.username if event.actor_id else None,
                    "note": event.note,
                    "created_at": event.created_at.isoformat(),
                } for event in item.events.all()[:10]],
            })

        payout_rows = []
        for item in payouts[:limit]:
            payout_rows.append({
                "id": item.pk,
                "seller": item.seller.store_name,
                "seller_username": item.seller.user.username,
                "amount": format(item.amount, ".2f"),
                "currency": item.currency,
                "status": item.status,
                "payout_method": item.payout_method,
                "provider_reference": item.provider_reference,
                "settlement_evidence_reference": item.settlement_evidence_reference,
                "refund_reconciliation_reference": item.refund_reconciliation_reference,
                "reviewed_by": item.reviewed_by.username if item.reviewed_by_id else None,
                "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
                "settled_by": item.settled_by.username if item.settled_by_id else None,
                "settled_at": item.settled_at.isoformat() if item.settled_at else None,
                "created_at": item.created_at.isoformat(),
                "history": [{
                    "event_type": event.event_type,
                    "previous_status": event.previous_status,
                    "new_status": event.new_status,
                    "actor": event.actor.username,
                    "note": event.note,
                    "created_at": event.created_at.isoformat(),
                } for event in item.events.all()[:10]],
            })

        def totals_by_currency(queryset, amount_field, currency_field):
            grouped = queryset.annotate(
                queue_currency=F(currency_field)
            ).values("queue_currency", "status").annotate(
                records=Count("id"), amount=Sum(amount_field)
            ).order_by("queue_currency", "status")
            return [{
                "currency": row["queue_currency"],
                "status": row["status"],
                "records": row["records"],
                "amount": format(row["amount"] or Decimal("0.00"), ".2f"),
            } for row in grouped]

        return Response({
            "read_only": True,
            "limit_per_queue": limit,
            "filters": {
                "refund_status": refund_status or None,
                "payout_status": payout_status or None,
            },
            "refunds": refund_rows,
            "seller_payouts": payout_rows,
            "refund_totals_by_currency_and_status": totals_by_currency(
                RefundRequest.objects.select_related("order_item__order"),
                "requested_amount", "order_item__order__currency"
            ),
            "payout_totals_by_currency_and_status": totals_by_currency(
                SellerPayout.objects.all(), "amount", "currency"
            ),
            "safety_notes": [
                "This endpoint is read-only; review and settlement actions remain in their separately permissioned workflows.",
                "Refund approval is not a provider-confirmed refund, and payout approval is not proof of payment.",
                "provider_refund_confirmed is true only for a refund record explicitly moved to the provider-confirmed refunded state; this read-only queue cannot perform a refund or mark one paid.",
                "Payout destination references and payment credentials are intentionally excluded.",
                "Amounts are grouped by currency and are never added across currencies.",
            ],
        })


class SellerSettlementReadinessView(APIView):
    """Read-only seller balances earned on delivered orders, grouped by currency."""
    permission_classes = [ETGFinanceSupervisorPermission]

    def get(self, request):
        try:
            limit = int(request.query_params.get("limit", "100"))
        except (TypeError, ValueError):
            return Response({"detail": "limit must be an integer from 1 to 200."}, status=400)
        if limit < 1 or limit > 200:
            return Response({"detail": "limit must be between 1 and 200."}, status=400)

        eligible = CommissionEntry.objects.filter(
            status=CommissionEntry.Status.APPROVED,
            order_item__order__status=Order.Status.DELIVERED,
        )
        earned_rows = list(
            eligible.values(
                "seller_id", "seller__store_name", "seller__user__username", "currency",
            ).annotate(
                earned=Sum("seller_net_amount"), entries=Count("id"),
            ).order_by("seller__store_name", "currency")[:limit]
        )
        if not earned_rows:
            return Response({"results": [], "read_only": True})

        seller_ids = {row["seller_id"] for row in earned_rows}
        currencies = {row["currency"] for row in earned_rows}
        reversal_rows = RefundAdjustment.objects.filter(
            commission_entry__in=eligible,
            commission_entry__seller_id__in=seller_ids,
            currency__in=currencies,
        ).values(
            "commission_entry__seller_id", "currency",
        ).annotate(reversed=Sum("seller_net_reversal_amount"))
        reversals = {
            (row["commission_entry__seller_id"], row["currency"]): row["reversed"] or ZERO
            for row in reversal_rows
        }
        reservation_rows = SellerPayout.objects.filter(
            seller_id__in=seller_ids,
            currency__in=currencies,
            status__in=[
                SellerPayout.Status.PENDING,
                SellerPayout.Status.PROCESSING,
                SellerPayout.Status.PAID,
            ],
        ).values("seller_id", "currency").annotate(reserved=Sum("amount"))
        reservations = {
            (row["seller_id"], row["currency"]): row["reserved"] or ZERO
            for row in reservation_rows
        }
        profiles = {
            item.pk: item
            for item in SellerProfile.objects.select_related("payout_destination").filter(pk__in=seller_ids)
        }

        results = []
        for row in earned_rows:
            key = (row["seller_id"], row["currency"])
            earned = row["earned"] or ZERO
            reversed_amount = reversals.get(key, ZERO)
            reserved = reservations.get(key, ZERO)
            available = earned - reversed_amount - reserved
            profile = profiles.get(row["seller_id"])
            destination = getattr(profile, "payout_destination", None) if profile else None
            results.append({
                "seller_id": row["seller_id"],
                "seller": row["seller__store_name"],
                "seller_username": row["seller__user__username"],
                "currency": row["currency"],
                "delivered_commission_entries": row["entries"],
                "earned": format(earned, ".2f"),
                "refund_reversals": format(reversed_amount, ".2f"),
                "payouts_reserved_or_paid": format(reserved, ".2f"),
                "available_for_payout_review": format(max(available, ZERO), ".2f"),
                "negative_balance_exception": available < ZERO,
                "destination": {
                    "status": destination.status if destination else "not_registered",
                    "method": destination.method if destination else None,
                    "provider_name": destination.provider_name if destination else None,
                    "masked_destination": destination.masked_destination if destination else None,
                    "verified": bool(destination and destination.status == destination.Status.VERIFIED),
                },
            })
        return Response({
            "read_only": True,
            "basis": "Approved seller commission entries for delivered orders, less confirmed seller-net refund reversals and pending, processing or paid payout reservations.",
            "results": results,
            "safety_notes": [
                "Balances are grouped by seller and currency; different currencies are never combined.",
                "This is a readiness report, not an approval or instruction to transfer money.",
                "Only masked payout destination details are shown; provider recipient tokens are excluded.",
                "Negative balances are flagged for Finance investigation and are not treated as payable.",
            ],
        })


class GroupFinanceDashboardView(StaffAPIView):
    def get(self, request):
        divisions = BusinessDivision.objects.filter(is_active=True).order_by("name")
        rows = []
        for division in divisions:
            currencies = set(Budget.objects.filter(
                division=division, status=Budget.Status.APPROVED
            ).values_list("currency", flat=True))
            currencies.update(IncomeRecord.objects.filter(division=division, status=IncomeRecord.Status.VERIFIED).values_list("currency", flat=True))
            currencies.update(Expense.objects.filter(
                division=division
            ).values_list("currency", flat=True))
            for currency in sorted(currencies):
                verified_income = IncomeRecord.objects.filter(
                    division=division, currency=currency, status=IncomeRecord.Status.VERIFIED
                ).aggregate(total=Sum("amount"))["total"] or ZERO
                budgets = Budget.objects.filter(
                    division=division, currency=currency, status=Budget.Status.APPROVED
                )
                expenses = Expense.objects.filter(division=division, currency=currency)
                allocated = budgets.aggregate(total=Sum("amount"))["total"] or ZERO
                submitted = expenses.filter(status=Expense.Status.SUBMITTED).aggregate(total=Sum("amount"))["total"] or ZERO
                approved = expenses.filter(status=Expense.Status.APPROVED).aggregate(total=Sum("amount"))["total"] or ZERO
                paid = expenses.filter(status=Expense.Status.PAID).aggregate(total=Sum("amount"))["total"] or ZERO
                rows.append({
                    "division_code": division.code,
                    "division": division.name,
                    "currency": currency,
                    "verified_income": format(verified_income, ".2f"),
                    "approved_budget": format(allocated, ".2f"),
                    "submitted_for_review": format(submitted, ".2f"),
                    "approved_unpaid_expenses": format(approved, ".2f"),
                    "paid_expenses": format(paid, ".2f"),
                    "approved_budget_remaining_after_approved_and_paid": format(allocated - approved - paid, ".2f"),
                })
        commission_currencies = set(CommissionEntry.objects.values_list("currency", flat=True))
        commission_currencies.update(RefundAdjustment.objects.values_list("currency", flat=True))
        commission_rows = []
        for currency in sorted(commission_currencies):
            entries = CommissionEntry.objects.filter(currency=currency)
            adjustments = RefundAdjustment.objects.filter(currency=currency)
            gross = entries.aggregate(total=Sum("gross_amount"))["total"] or ZERO
            commission = entries.aggregate(total=Sum("commission_amount"))["total"] or ZERO
            seller_net = entries.aggregate(total=Sum("seller_net_amount"))["total"] or ZERO
            commission_reversed = adjustments.aggregate(total=Sum("commission_reversal_amount"))["total"] or ZERO
            seller_net_reversed = adjustments.aggregate(total=Sum("seller_net_reversal_amount"))["total"] or ZERO
            commission_rows.append({
                "currency": currency,
                "entry_count": entries.count(),
                "gross_order_value": format(gross, ".2f"),
                "commission_snapshot_total": format(commission, ".2f"),
                "commission_reversals": format(commission_reversed, ".2f"),
                "net_commission_after_refunds": format(commission - commission_reversed, ".2f"),
                "seller_net_snapshot_total": format(seller_net, ".2f"),
                "seller_net_refund_reversals": format(seller_net_reversed, ".2f"),
                "seller_net_after_refunds": format(seller_net - seller_net_reversed, ".2f"),
            })
        return Response({
            "company": "ENOCK TECHNOLOGIES GROUP",
            "accounting_basis": "Approved budgets and expense records in the ETG group finance ledger.",
            "division_balances": rows,
            "marketplace_commission_balances": commission_rows,
            "limitations": [
                "This is an operational management report, not audited profit or a statutory financial statement.",
                "Tax, depreciation, inventory valuation, payroll and bank reconciliation are not yet implemented. Verified income is an evidence-backed register, not a double-entry general ledger.",
                "Expenses are not transferred automatically; a paid status requires staff-entered payment and evidence references.",
            ],
        })


class IncomeRecordListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = IncomeRecordSerializer
    queryset = IncomeRecord.objects.select_related("division", "recorded_by", "verified_by")

    def get_queryset(self):
        queryset = super().get_queryset()
        for field in ("division", "status", "currency"):
            value = self.request.query_params.get(field)
            if value:
                key = "division_id" if field == "division" else field
                queryset = queryset.filter(**{key: value.upper() if field == "currency" else value})
        start, end = self.request.query_params.get("start"), self.request.query_params.get("end")
        if start:
            queryset = queryset.filter(income_date__gte=start)
        if end:
            queryset = queryset.filter(income_date__lte=end)
        return queryset

    def perform_create(self, serializer):
        serializer.save(recorded_by=self.request.user, status=IncomeRecord.Status.RECORDED)


class IncomeRecordReviewView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            record = review_income_record(pk, request.user, request.data.get("decision", ""),
                                          request.data.get("verification_note", ""))
        except IncomeRecord.DoesNotExist:
            return Response({"detail": "Income record not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(IncomeRecordSerializer(record).data)


class AssetRecordListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = AssetRecordSerializer
    queryset = AssetRecord.objects.select_related("division", "recorded_by")

    def get_queryset(self):
        queryset = super().get_queryset()
        for field in ("division", "condition", "asset_type", "currency"):
            value = self.request.query_params.get(field)
            if value:
                lookup = "division_id" if field == "division" else field
                queryset = queryset.filter(**{lookup: value.upper() if field == "currency" else value})
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        asset = serializer.save(recorded_by=self.request.user)
        FinanceAuditEvent.objects.create(
            entity_type="asset", object_id=asset.pk, action="recorded",
            actor=self.request.user,
            note="Asset acquisition added to the ETG register.",
            metadata={
                "division": asset.division.code, "asset_tag": asset.asset_tag,
                "asset_type": asset.asset_type, "acquisition_cost": str(asset.acquisition_cost),
                "currency": asset.currency, "source_reference": asset.source_reference,
                "evidence_reference": asset.evidence_reference,
            },
        )

class AssetEventListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = AssetEventSerializer
    queryset = AssetEvent.objects.select_related("asset", "submitted_by", "reviewed_by")

    def get_queryset(self):
        queryset = super().get_queryset()
        for field in ("asset", "event_type", "status"):
            value = self.request.query_params.get(field)
            if value:
                lookup = "asset_id" if field == "asset" else field
                queryset = queryset.filter(**{lookup: value})
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        event = serializer.save(submitted_by=self.request.user, status=AssetEvent.Status.PENDING)
        FinanceAuditEvent.objects.create(
            entity_type="asset_event", object_id=event.pk, action="recorded",
            actor=self.request.user, note="Asset lifecycle event submitted for independent review.",
            metadata={"asset_tag": event.asset.asset_tag, "event_type": event.event_type,
                      "source_reference": event.source_reference, "evidence_reference": event.evidence_reference},
        )


class AssetEventReviewView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            event = review_asset_event(pk, request.user, request.data.get("decision", ""),
                                       request.data.get("review_note", ""))
        except AssetEvent.DoesNotExist:
            return Response({"detail": "Asset event not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(AssetEventSerializer(event).data)


class LedgerAccountListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    serializer_class = LedgerAccountSerializer
    queryset = LedgerAccount.objects.all()


class JournalEntryListCreateView(generics.ListCreateAPIView):
    permission_classes = [ETGFinancePermission]
    queryset = JournalEntry.objects.select_related("created_by", "posted_by").prefetch_related("lines__account")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return JournalEntryWriteSerializer
        return JournalEntryReadSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        status_value = self.request.query_params.get("status")
        currency = self.request.query_params.get("currency")
        if status_value:
            queryset = queryset.filter(status=status_value)
        if currency:
            queryset = queryset.filter(currency=currency.strip().upper())
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        journal = serializer.save()
        return Response(JournalEntryReadSerializer(journal).data, status=status.HTTP_201_CREATED)


class JournalEntryPostView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            journal = JournalEntry.objects.get(pk=pk)
            if journal.created_by_id == request.user.pk:
                return Response(
                    {"detail": "A different Finance staff member must post this manually created journal."},
                    status=400,
                )
            journal = post_journal_entry(pk, request.user)
        except JournalEntry.DoesNotExist:
            return Response({"detail": "Journal entry not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(JournalEntryReadSerializer(journal).data)


def _posted_ledger_rows(start_date=None, end_date=None, as_of=None, exclude_closing=False):
    rows = JournalLine.objects.filter(journal__status=JournalEntry.Status.POSTED)
    if exclude_closing:
        rows = rows.filter(journal__is_closing_entry=False)
    if start_date:
        rows = rows.filter(journal__entry_date__gte=start_date)
    if end_date:
        rows = rows.filter(journal__entry_date__lte=end_date)
    if as_of:
        rows = rows.filter(journal__entry_date__lte=as_of)
    return rows.values(
        "account_id", "account__code", "account__name",
        "account__account_type", "account__normal_balance", "journal__currency",
    ).annotate(debit_total=Sum("debit"), credit_total=Sum("credit")).order_by(
        "journal__currency", "account__code"
    )


def _statement_date(request, key, default):
    raw = request.query_params.get(key)
    if not raw:
        return default
    value = parse_date(raw)
    if value is None:
        raise ValueError(f"{key} must use YYYY-MM-DD.")
    return value


class LedgerProfitAndLossView(StaffAPIView):
    def get(self, request):
        today = timezone.localdate()
        try:
            start = _statement_date(request, "start_date", today.replace(month=1, day=1))
            end = _statement_date(request, "end_date", today)
        except ValueError:
            return Response({"detail": "Date values must use the YYYY-MM-DD format."}, status=status.HTTP_400_BAD_REQUEST)
        if start > end:
            return Response({"detail": "start_date must not be later than end_date."}, status=status.HTTP_400_BAD_REQUEST)
        totals = {}
        accounts = []
        for row in _posted_ledger_rows(start_date=start, end_date=end, exclude_closing=True):
            currency = row["journal__currency"]
            bucket = totals.setdefault(currency, {"revenue": ZERO, "expenses": ZERO})
            debit, credit = row["debit_total"] or ZERO, row["credit_total"] or ZERO
            account_type = row["account__account_type"]
            if account_type not in {"income", "expense"}:
                continue
            amount = credit - debit if account_type == "income" else debit - credit
            bucket["revenue" if account_type == "income" else "expenses"] += amount
            accounts.append({
                "code": row["account__code"], "account": row["account__name"],
                "account_type": account_type, "currency": currency, "amount": format(amount, ".2f"),
            })
        summary = [{
            "currency": currency, "revenue": format(value["revenue"], ".2f"),
            "expenses": format(value["expenses"], ".2f"),
            "net_profit": format(value["revenue"] - value["expenses"], ".2f"),
        } for currency, value in sorted(totals.items())]
        return Response({
            "basis": "Posted operating journals only; period-closing journals are excluded so closed-period performance remains visible. Amounts remain separated by currency.",
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "summary_by_currency": summary, "accounts": accounts,
        })


class LedgerBalanceSheetView(StaffAPIView):
    def get(self, request):
        try:
            as_of = _statement_date(request, "as_of", timezone.localdate())
        except ValueError:
            return Response({"detail": "Date values must use the YYYY-MM-DD format."}, status=status.HTTP_400_BAD_REQUEST)
        totals = {}
        accounts = []
        for row in _posted_ledger_rows(as_of=as_of):
            currency = row["journal__currency"]
            bucket = totals.setdefault(currency, {"assets": ZERO, "liabilities": ZERO, "equity": ZERO, "earnings": ZERO})
            debit, credit = row["debit_total"] or ZERO, row["credit_total"] or ZERO
            account_type = row["account__account_type"]
            if account_type not in {"asset", "liability", "equity", "income", "expense"}:
                continue
            if account_type == "asset":
                amount = debit - credit
                bucket["assets"] += amount
            elif account_type == "liability":
                amount = credit - debit
                bucket["liabilities"] += amount
            elif account_type == "equity":
                amount = credit - debit
                bucket["equity"] += amount
            elif account_type == "income":
                amount = credit - debit
                bucket["earnings"] += amount
            else:
                # Expenses reduce accumulated earnings; keep the displayed
                # expense balance positive while subtracting it from equity.
                amount = debit - credit
                bucket["earnings"] -= amount
            accounts.append({
                "code": row["account__code"], "account": row["account__name"],
                "account_type": account_type, "currency": currency, "amount": format(amount, ".2f"),
            })
        summary = []
        for currency, value in sorted(totals.items()):
            total_equity = value["equity"] + value["earnings"]
            liabilities_equity = value["liabilities"] + total_equity
            summary.append({
                "currency": currency, "assets": format(value["assets"], ".2f"),
                "liabilities": format(value["liabilities"], ".2f"),
                "recorded_equity": format(value["equity"], ".2f"),
                "unclosed_earnings": format(value["earnings"], ".2f"),
                "total_equity_including_unclosed_earnings": format(total_equity, ".2f"),
                "liabilities_and_equity": format(liabilities_equity, ".2f"),
                "balanced": value["assets"] == liabilities_equity,
            })
        return Response({
            "basis": "Posted journals through the selected date, including posted period-closing journals. Amounts remain separated by currency.",
            "as_of": as_of.isoformat(), "summary_by_currency": summary, "accounts": accounts,
            "limitations": ["This operational statement is not an audited statutory balance sheet.", "Tax, depreciation, audited statutory reporting and formal period-close approval controls remain outside this operational report."],
        })


class LedgerTrialBalanceView(StaffAPIView):
    def get(self, request):
        rows = JournalLine.objects.filter(
            journal__status=JournalEntry.Status.POSTED
        ).values(
            "account_id", "account__code", "account__name",
            "account__account_type", "account__normal_balance", "journal__currency",
        ).annotate(
            debit_total=Sum("debit"), credit_total=Sum("credit")
        ).order_by("journal__currency", "account__code")
        balances = []
        totals = {}
        for row in rows:
            debit = row["debit_total"] or ZERO
            credit = row["credit_total"] or ZERO
            currency = row["journal__currency"]
            bucket = totals.setdefault(currency, {"debits": ZERO, "credits": ZERO})
            bucket["debits"] += debit
            bucket["credits"] += credit
            balances.append({
                "account_id": row["account_id"], "code": row["account__code"],
                "account": row["account__name"], "account_type": row["account__account_type"],
                "normal_balance": row["account__normal_balance"], "currency": currency,
                "debits": format(debit, ".2f"), "credits": format(credit, ".2f"),
                "net_debit": format(max(debit - credit, ZERO), ".2f"),
                "net_credit": format(max(credit - debit, ZERO), ".2f"),
            })
        totals_by_currency = [{
            "currency": currency, "debits": format(values["debits"], ".2f"),
            "credits": format(values["credits"], ".2f"),
            "balanced": values["debits"] == values["credits"],
        } for currency, values in sorted(totals.items())]
        return Response({
            "basis": "Posted journal entries only; draft journals are excluded.",
            "balances": balances,
            "totals_by_currency": totals_by_currency,
        })




class DeliveryCostDiscoveryView(StaffAPIView):
    """Read-only source discovery for delivery fees and courier costs; never creates allocations."""

    etg_sensitive_action = True

    def get(self, request):
        from shipping.models import CourierEarning, DeliveryProof, OrderDeliveryLeg, Shipment

        try:
            limit = int(request.query_params.get("limit", "100"))
        except (TypeError, ValueError):
            return Response({"detail": "Limit must be an integer between 1 and 200."}, status=400)
        if limit < 1 or limit > 200:
            return Response({"detail": "Limit must be between 1 and 200."}, status=400)

        legs = list(
            OrderDeliveryLeg.objects.select_related("order", "seller", "seller__user")
            .order_by("-created_at", "-pk")[:limit]
        )
        earnings = list(
            CourierEarning.objects.select_related("shipment", "courier_user", "rate", "delivery_proof")
            .order_by("-created_at", "-pk")[:limit]
        )
        leg_rows = []
        earning_rows = []
        discrepancies = []
        totals = {}
        delivery_journal_checks = {}

        def bucket(currency):
            return totals.setdefault(currency, {
                "delivery_fee_source_total": ZERO,
                "courier_earning_source_total": ZERO,
                "approved_courier_cost": ZERO,
                "paid_courier_cost": ZERO,
                "delivery_legs": 0,
                "courier_earnings": 0,
            })

        def journal_check(reference, currency, amount, side):
            journal = JournalEntry.objects.filter(reference=reference).prefetch_related("lines").first()
            if journal is None:
                return "missing", ["missing_journal"]
            lines = list(journal.lines.all())
            debits = sum((line.debit for line in lines), ZERO)
            credits = sum((line.credit for line in lines), ZERO)
            issues = []
            if journal.status != JournalEntry.Status.POSTED:
                issues.append("journal_not_posted")
            if journal.currency != currency:
                issues.append("currency_mismatch")
            if debits != credits:
                issues.append("journal_unbalanced")
            if (debits if side == "debit" else credits) != amount:
                issues.append("amount_mismatch")
            return journal.status, issues

        for leg in legs:
            order = leg.order
            payments_confirmed = Payment.objects.filter(
                order_id=order.pk, status=Payment.Status.SUCCEEDED,
            ).exists()
            reference = f"AUTO-DELIVERY-FEE-ORDER-{order.pk}"
            if order.pk not in delivery_journal_checks:
                order_leg_total = sum(
                    OrderDeliveryLeg.objects.filter(order_id=order.pk).values_list("fee", flat=True),
                    ZERO,
                )
                journal_status, order_issues = journal_check(
                    reference, order.currency, order.shipping_fee, "credit",
                )
                if order_leg_total != order.shipping_fee:
                    order_issues.append("delivery_leg_total_differs_from_order_shipping_fee")
                delivery_journal_checks[order.pk] = (journal_status, order_issues)
            journal_status, issues = delivery_journal_checks[order.pk]
            issues = list(issues)
            shipment = Shipment.objects.filter(order_id=order.pk).first()
            if not payments_confirmed:
                issues.append("order_payment_not_confirmed")
            if shipment is None:
                issues.append("shipment_missing")
            elif shipment.status != Shipment.Status.DELIVERED or not DeliveryProof.objects.filter(shipment_id=shipment.pk).exists():
                issues.append("delivery_proof_or_delivered_status_missing")
            row = {
                "delivery_leg_id": leg.pk, "order_id": order.pk,
                "seller": leg.seller.store_name, "currency": leg.currency,
                "delivery_fee": format(leg.fee, ".2f"),
                "order_payment_confirmed": payments_confirmed,
                "delivery_fee_journal_reference": reference,
                "delivery_fee_journal_status": journal_status,
                "shipment_id": shipment.pk if shipment else None,
                "shipment_status": shipment.status if shipment else "missing",
                "mapping_status": "shipment_available" if shipment else "no_shipment",
                "eligible_for_allocation": not issues and journal_status == JournalEntry.Status.POSTED,
                "eligibility_issues": issues,
            }
            if issues:
                discrepancies.append({"source_type": "delivery_leg", "source_id": leg.pk, "issues": issues})
            leg_rows.append(row)
            values = bucket(leg.currency)
            values["delivery_fee_source_total"] += leg.fee
            values["delivery_legs"] += 1

        for earning in earnings:
            reference = f"AUTO-COURIER-EARNING-{earning.pk}-ACCRUAL"
            settlement_reference = f"AUTO-COURIER-EARNING-{earning.pk}-SETTLEMENT"
            amount = earning.amount or ZERO
            accrual_status, accrual_issues = journal_check(reference, earning.currency, amount, "credit") if amount > 0 and earning.currency else ("not_ready", ["earning_not_approved"])
            settlement_status = "not_applicable"
            settlement_issues = []
            if earning.status == CourierEarning.Status.PAID:
                settlement_status, settlement_issues = journal_check(settlement_reference, earning.currency, amount, "debit")
            row_order_paid = Payment.objects.filter(
                order_id=earning.shipment.order_id, status=Payment.Status.SUCCEEDED,
            ).exists()
            issues = list(accrual_issues) + list(settlement_issues)
            if earning.status not in (CourierEarning.Status.APPROVED, CourierEarning.Status.PAID):
                issues.append("courier_earning_not_approved")
            if earning.shipment.status != Shipment.Status.DELIVERED or not earning.delivery_proof_id:
                issues.append("delivery_proof_or_delivered_status_missing")
            if not row_order_paid:
                issues.append("order_payment_not_confirmed")
            if earning.status == CourierEarning.Status.PAID and settlement_status != JournalEntry.Status.POSTED:
                issues.append("courier_settlement_journal_not_posted")
            row = {
                "earning_id": earning.pk, "shipment_id": earning.shipment_id,
                "order_id": earning.shipment.order_id,
                "courier": earning.courier_user.username,
                "currency": earning.currency or None,
                "amount": format(amount, ".2f") if amount else None,
                "status": earning.status,
                "accrual_journal_status": accrual_status,
                "settlement_journal_status": settlement_status,
                "eligible_for_allocation": not issues and amount > 0,
                "eligibility_issues": issues,
            }
            if issues:
                discrepancies.append({"source_type": "courier_earning", "source_id": earning.pk, "issues": sorted(set(issues))})
            earning_rows.append(row)
            if earning.currency:
                values = bucket(earning.currency)
                values["courier_earning_source_total"] += amount
                if earning.status in (CourierEarning.Status.APPROVED, CourierEarning.Status.PAID):
                    values["approved_courier_cost"] += amount
                if earning.status == CourierEarning.Status.PAID:
                    values["paid_courier_cost"] += amount
                values["courier_earnings"] += 1

        summary = []
        for currency, values in sorted(totals.items()):
            summary.append({
                "currency": currency,
                **{key: format(value, ".2f") if isinstance(value, Decimal) else value for key, value in values.items()},
                "unmatched_source_total_difference_not_margin": format(values["delivery_fee_source_total"] - values["approved_courier_cost"], ".2f"),
            })
        return Response({
            "read_only": True,
            "basis": "Bounded source-record discovery only. Delivery legs and courier earnings are not allocated to each other by inference.",
            "limits": {"requested": limit, "delivery_legs_returned": len(leg_rows), "courier_earnings_returned": len(earning_rows)},
            "summary_by_currency": summary,
            "delivery_legs": leg_rows,
            "courier_earnings": earning_rows,
            "discrepancies": discrepancies,
            "limitations": [
                "No delivery-leg-to-courier allocation is created or inferred.",
                "Order-level delivery contribution is not calculated; the provisional unallocated fee is a source-total difference only.",
                "Delivery-fee journal is checked once per order against the aggregate order shipping total and seller-leg sum.",
                "This report does not verify external bank/mobile-money statements or execute transfers.",
            ],
        })



class DeliveryCostAllocationView(StaffAPIView):
    """Finance-supervisor queue and creation endpoint for delivery-cost allocations."""

    etg_sensitive_action = True

    def get(self, request):
        from shipping.models import DeliveryCostAllocation

        try:
            limit = int(request.query_params.get("limit", "100"))
        except (TypeError, ValueError):
            return Response({"detail": "Limit must be an integer between 1 and 200."}, status=400)
        if limit < 1 or limit > 200:
            return Response({"detail": "Limit must be between 1 and 200."}, status=400)
        rows = DeliveryCostAllocation.objects.select_related(
            "delivery_leg", "delivery_leg__order", "delivery_leg__seller",
            "courier_earning", "courier_earning__courier_user", "created_by", "reviewed_by",
        ).order_by("-created_at", "-pk")[:limit]
        return Response({
            "results": [{
                "id": row.pk,
                "delivery_leg_id": row.delivery_leg_id,
                "order_id": row.delivery_leg.order_id,
                "seller": row.delivery_leg.seller.store_name,
                "courier_earning_id": row.courier_earning_id,
                "courier": row.courier_earning.courier_user.username,
                "currency": row.currency,
                "amount": format(row.amount, ".2f"),
                "status": row.status,
                "created_by": row.created_by.username,
                "reviewed_by": row.reviewed_by.username if row.reviewed_by_id else None,
                "review_note": row.review_note,
                "created_at": row.created_at,
                "reviewed_at": row.reviewed_at,
            } for row in rows],
            "read_only": True,
        })

    def post(self, request):
        from shipping.delivery_cost_allocations import create_delivery_cost_allocation

        try:
            allocation = create_delivery_cost_allocation(
                delivery_leg_id=request.data.get("delivery_leg_id"),
                courier_earning_id=request.data.get("courier_earning_id"),
                amount=request.data.get("amount"),
                actor=request.user,
            )
        except (DjangoValidationError, ValueError, TypeError) as exc:
            detail = exc.messages if isinstance(exc, DjangoValidationError) else "Invalid delivery-cost allocation input."
            return Response({"detail": detail}, status=400)
        except Exception as exc:
            from django.core.exceptions import ObjectDoesNotExist
            if isinstance(exc, ObjectDoesNotExist):
                return Response({"detail": "Delivery leg or courier earning was not found."}, status=404)
            raise
        return Response({"id": allocation.pk, "status": allocation.status, "currency": allocation.currency,
                         "amount": format(allocation.amount, ".2f")}, status=201)


class DeliveryCostAllocationDecisionView(StaffAPIView):
    """Independent Finance supervisor decision on one pending allocation."""

    etg_sensitive_action = True

    def post(self, request, pk, decision):
        from shipping.delivery_cost_allocations import decide_delivery_cost_allocation

        try:
            allocation = decide_delivery_cost_allocation(
                allocation_id=pk, actor=request.user, decision=decision,
                note=request.data.get("note", ""),
            )
        except (DjangoValidationError, ValueError, TypeError) as exc:
            detail = exc.messages if isinstance(exc, DjangoValidationError) else "Invalid delivery-cost decision."
            return Response({"detail": detail}, status=400)
        except Exception as exc:
            from django.core.exceptions import ObjectDoesNotExist
            if isinstance(exc, ObjectDoesNotExist):
                return Response({"detail": "Allocation was not found."}, status=404)
            raise
        return Response({"id": allocation.pk, "status": allocation.status,
                         "reviewed_at": allocation.reviewed_at})


class DisbursementInstructionView(StaffAPIView):
    """Finance-supervisor queue and preparation endpoint; no provider send action."""

    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def get(self, request):
        from .models import DisbursementInstruction

        try:
            limit = int(request.query_params.get("limit", "100"))
        except (TypeError, ValueError):
            return Response({"detail": "Limit must be an integer between 1 and 200."}, status=400)
        if not 1 <= limit <= 200:
            return Response({"detail": "Limit must be between 1 and 200."}, status=400)
        rows = DisbursementInstruction.objects.select_related(
            "created_by", "approved_by", "submitted_by"
        ).prefetch_related("events", "attempts").order_by("-created_at", "-pk")[:limit]
        return Response({
            "results": [{
                "id": row.pk,
                "source_kind": row.source_kind,
                "source_id": row.source_id,
                "source_reference": row.source_reference,
                "amount": format(row.amount, ".2f"),
                "currency": row.currency,
                "provider": row.provider,
                "recipient_masked": row.recipient_masked,
                "status": row.status,
                "created_by": row.created_by.username,
                "approved_by": row.approved_by.username if row.approved_by_id else None,
                "submitted_by": row.submitted_by.username if row.submitted_by_id else None,
                "created_at": row.created_at,
                "approved_at": row.approved_at,
                "submitted_at": row.submitted_at,
                "attempt_count": row.attempts.count(),
                "events": [{
                    "action": event.action, "detail": event.detail,
                    "created_at": event.created_at,
                } for event in row.events.all()],
            } for row in rows],
            "provider_submission_enabled": False,
        })

    def post(self, request):
        from .disbursements import prepare_disbursement_instruction
        from .models import DisbursementInstruction

        try:
            instruction = prepare_disbursement_instruction(
                source_kind=request.data.get("source_kind", ""),
                source_id=request.data.get("source_id"),
                actor=request.user,
                idempotency_key=request.data.get("idempotency_key"),
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        except Exception as exc:
            from django.core.exceptions import ObjectDoesNotExist
            if isinstance(exc, ObjectDoesNotExist):
                return Response({"detail": "The payable source or verified recipient was not found."}, status=404)
            if isinstance(exc, (ValueError, TypeError)):
                return Response({"detail": "Invalid disbursement instruction input."}, status=400)
            raise
        return Response({
            "id": instruction.pk, "status": instruction.status,
            "source_reference": instruction.source_reference,
            "amount": format(instruction.amount, ".2f"),
            "currency": instruction.currency, "provider": instruction.provider,
            "recipient_masked": instruction.recipient_masked,
            "provider_submission_enabled": False,
        }, status=201)


class DisbursementInstructionApproveView(StaffAPIView):
    """Independent Finance-supervisor approval; this does not transfer money."""

    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def post(self, request, pk):
        from .disbursements import approve_disbursement_instruction
        from .models import DisbursementInstruction

        try:
            instruction = approve_disbursement_instruction(
                instruction_id=pk, actor=request.user,
            )
        except DisbursementInstruction.DoesNotExist:
            return Response({"detail": "Disbursement instruction not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": instruction.pk, "status": instruction.status,
            "approved_at": instruction.approved_at,
            "provider_submission_enabled": False,
        })


class LedgerReconciliationView(StaffAPIView):
    etg_sensitive_action = True
    """Read-only source-to-ledger checks for marketplace financial events."""

    def get(self, request):
        from sellers.models import SellerPayout

        checks = []
        expected_refs = set()
        source_totals = {}

        def inspect_source(kind, source_id, reference, currency, amount, expected_side):
            journal = JournalEntry.objects.filter(reference=reference).prefetch_related("lines").first()
            expected_refs.add(reference)
            key = (currency, kind)
            bucket = source_totals.setdefault(key, {"records": 0, "source_amount": ZERO, "posted_amount": ZERO})
            bucket["records"] += 1
            bucket["source_amount"] += amount
            issues = []
            if journal is None:
                issues.append("missing_journal")
                journal_status = "missing"
            else:
                journal_status = journal.status
                if journal.status != JournalEntry.Status.POSTED:
                    issues.append("journal_not_posted")
                if journal.currency != currency:
                    issues.append("currency_mismatch")
                lines = list(journal.lines.all())
                debits = sum((line.debit for line in lines), ZERO)
                credits = sum((line.credit for line in lines), ZERO)
                if debits != credits:
                    issues.append("journal_unbalanced")
                observed = debits if expected_side == "debit" else credits
                if observed != amount:
                    issues.append("amount_mismatch")
                if journal.status == JournalEntry.Status.POSTED and not issues:
                    bucket["posted_amount"] += observed
            if issues:
                checks.append({
                    "source_type": kind, "source_id": source_id,
                    "source_reference": reference, "currency": currency,
                    "source_amount": format(amount, ".2f"),
                    "journal_status": journal_status, "issues": issues,
                })

        for entry in CommissionEntry.objects.all().only("id", "currency", "gross_amount").iterator():
            inspect_source(
                "commission", entry.pk, f"AUTO-MARKETPLACE-COMMISSION-{entry.pk}",
                entry.currency, entry.gross_amount, "debit",
            )
        for adjustment in RefundAdjustment.objects.all().only("id", "currency", "refunded_gross_amount").iterator():
            inspect_source(
                "refund", adjustment.pk, f"AUTO-MARKETPLACE-REFUND-{adjustment.pk}",
                adjustment.currency, adjustment.refunded_gross_amount, "credit",
            )
        for payout in SellerPayout.objects.filter(status=SellerPayout.Status.PAID).only("id", "currency", "amount").iterator():
            inspect_source(
                "seller_payout", payout.pk, f"AUTO-SELLER-PAYOUT-{payout.pk}",
                payout.currency, payout.amount, "debit",
            )

        orphan_journals = []
        prefixes = (
            "AUTO-MARKETPLACE-COMMISSION-",
            "AUTO-MARKETPLACE-REFUND-",
            "AUTO-SELLER-PAYOUT-",
        )
        for journal in JournalEntry.objects.filter(reference__startswith="AUTO-").only("reference", "status", "currency").iterator():
            if not journal.reference.startswith(prefixes):
                continue
            if journal.reference not in expected_refs and journal.status == JournalEntry.Status.POSTED:
                orphan_journals.append({
                    "reference": journal.reference, "currency": journal.currency,
                    "status": journal.status, "issue": "source_record_not_found",
                })

        totals = [
            {
                "currency": currency, "source_type": kind,
                "records": values["records"],
                "source_amount": format(values["source_amount"], ".2f"),
                "amount_in_clean_posted_journals": format(values["posted_amount"], ".2f"),
            }
            for (currency, kind), values in sorted(source_totals.items())
        ]
        return Response({
            "basis": "Read-only comparison of marketplace source records with deterministic posted journal references.",
            "read_only": True,
            "summary": {
                "source_records_checked": sum(row["records"] for row in totals),
                "discrepancy_count": len(checks) + len(orphan_journals),
                "missing_or_invalid_source_journals": len(checks),
                "orphan_posted_journals": len(orphan_journals),
            },
            "totals_by_currency_and_source": totals,
            "discrepancies": checks,
            "orphan_journals": orphan_journals,
            "limitations": [
                "This report does not verify bank or mobile-money statements and does not prove cash settlement.",
                "It does not compare individual seller wallet balances; seller-level wallet-to-ledger allocation is not yet available in the ledger structure.",
                "It does not create, repair, backfill or post journals. Review every discrepancy before any separately approved correction.",
                "Historical source records without deterministic journals are reported; no opening balances or missing entries are invented.",
            ],
        })


class AccountingPeriodListCreateView(StaffAPIView):
    def get(self, request):
        periods = AccountingPeriod.objects.select_related(
            "created_by", "closed_by", "retained_earnings_account",
        ).all()
        return Response([{
            "id": period.pk, "code": period.code, "name": period.name,
            "start_date": period.start_date.isoformat(),
            "end_date": period.end_date.isoformat(), "status": period.status,
            "closed_by": period.closed_by.username if period.closed_by_id else None,
            "closed_at": period.closed_at.isoformat() if period.closed_at else None,
            "retained_earnings_account": period.retained_earnings_account.code if period.retained_earnings_account_id else None,
        } for period in periods])

    def post(self, request):
        code = str(request.data.get("code", "")).strip().upper()
        name = str(request.data.get("name", "")).strip()
        start_date = parse_date(str(request.data.get("start_date", "")))
        end_date = parse_date(str(request.data.get("end_date", "")))
        if not code or not name or not start_date or not end_date:
            return Response({"detail": "Code, name, start date and end date are required (dates use YYYY-MM-DD)."}, status=400)
        if end_date < start_date:
            return Response({"detail": "End date must not precede start date."}, status=400)
        if AccountingPeriod.objects.filter(start_date__lte=end_date, end_date__gte=start_date).exists():
            return Response({"detail": "Accounting periods cannot overlap; adjust the date range."}, status=400)
        if AccountingPeriod.objects.filter(code=code).exists():
            return Response({"detail": "An accounting period with this code already exists."}, status=400)
        try:
            period = AccountingPeriod.objects.create(
                code=code, name=name, start_date=start_date, end_date=end_date,
                created_by=request.user,
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": period.pk, "code": period.code, "name": period.name,
            "start_date": period.start_date.isoformat(), "end_date": period.end_date.isoformat(),
            "status": period.status,
        }, status=201)


class AccountingPeriodCloseView(StaffAPIView):
    etg_sensitive_action = True
    def post(self, request, pk):
        try:
            retained_account_id = int(request.data.get("retained_earnings_account"))
        except (TypeError, ValueError):
            return Response({"detail": "A valid retained-earnings equity account ID is required."}, status=400)
        try:
            period, closing_refs = close_accounting_period(
                pk, request.user, retained_account_id,
            )
        except AccountingPeriod.DoesNotExist:
            return Response({"detail": "Accounting period not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": period.pk, "code": period.code, "status": period.status,
            "closed_at": period.closed_at.isoformat(),
            "closing_journals": closing_refs,
            "message": "Period closed. Posted closing journals are immutable; corrections require reversal journals.",
        })

class DeliveryFeePostingView(StaffAPIView):
    """Finance-supervisor retry for delivery fees pending ledger configuration."""

    etg_sensitive_action = True

    def post(self, request, order_id):
        order = Order.objects.filter(pk=order_id).first()
        if order is None:
            return Response({"detail": "Order not found."}, status=404)
        if not Payment.objects.filter(
            order=order, status=Payment.Status.SUCCEEDED
        ).exists():
            return Response(
                {"detail": "Delivery fees can be recognised only after authenticated payment confirmation."},
                status=409,
            )
        if not order.delivery_legs.exists():
            return Response({"detail": "This order has no seller delivery fees."}, status=409)
        try:
            journal = post_marketplace_delivery_fee_entry(order, request.user)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        FinanceAuditEvent.objects.create(
            entity_type="order", object_id=order.pk,
            action="delivery_fee_posted", actor=request.user,
            note="Finance recognised centrally collected delivery fees in the general ledger.",
            metadata={
                "journal_reference": journal.reference,
                "currency": journal.currency,
                "delivery_fee": str(order.shipping_fee),
            },
        )
        return Response({
            "order_id": order.pk,
            "journal_reference": journal.reference,
            "status": journal.status,
            "currency": journal.currency,
            "delivery_fee": str(order.shipping_fee),
        }, status=200)

