from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from group_finance.permissions import ETGFinancePermission, ETGFinanceSupervisorPermission
from shipping.models import Shipment
from .cod_services import (
    approve_cod_reconciliation, create_cod_reconciliation,
    record_cod_central_deposit, reject_cod_reconciliation,
    submit_cod_cash_declaration, reverse_cod_deposit,
    add_cod_deposit_allocation, decide_cod_deposit_allocation,
)
from .models import CODCashDeclaration, CODDeposit, CODReconciliation, CODDepositAllocation


class CODDeclarationInput(serializers.Serializer):
    shipment_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    currency = serializers.CharField(max_length=10)
    collected_at = serializers.DateTimeField()
    evidence_reference = serializers.CharField(max_length=240)

class CODDepositInput(serializers.Serializer):
    provider = serializers.CharField(max_length=40)
    provider_reference = serializers.CharField(max_length=160)
    destination_code = serializers.CharField(max_length=64)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    currency = serializers.CharField(max_length=10)
    deposited_at = serializers.DateTimeField()
    statement_evidence_reference = serializers.CharField(max_length=240)

class CODReconciliationInput(serializers.Serializer):
    declaration_id = serializers.IntegerField(min_value=1)
    deposit_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"), required=False)

class CODAllocationInput(serializers.Serializer):
    deposit_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))

class CODAllocationDecisionInput(serializers.Serializer):
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)

class CODDecisionInput(serializers.Serializer):
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


def _reconciliation_data(item):
    from django.db.models import Sum
    active = item.allocations.filter(status__in=["pending", "approved"]).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    approved = item.allocations.filter(status="approved").aggregate(total=Sum("amount"))["total"] or Decimal("0")
    expected = item.declaration.expected_order_total
    return {
        "id": item.pk, "order_id": item.declaration.order_id, "status": item.status,
        "amount": str(item.matched_amount), "allocated_amount": str(active),
        "approved_amount": str(approved), "expected_order_total": str(expected),
        "remaining_amount": str(max(Decimal("0"), expected - active)),
        "currency": item.currency, "declaration_id": item.declaration_id,
        "deposit_id": item.deposit_id,
        "allocations": [{
            "id": a.pk, "deposit_id": a.deposit_id, "amount": str(a.amount),
            "currency": a.currency, "status": a.status, "created_by_id": a.created_by_id,
            "approved_by_id": a.approved_by_id, "provider_reference": a.provider_reference_snapshot,
        } for a in item.allocations.select_related("deposit").order_by("pk")],
        "recorded_by_id": item.recorded_by_id,
        "approved_by_id": item.approved_by_id, "approved_at": item.approved_at,
        "payment_id": item.payment_id, "decision_note": item.decision_note,
        "created_at": item.created_at,
    }


class CODCashDeclarationCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = CODDeclarationInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item = submit_cod_cash_declaration(courier=request.user, **data.validated_data)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        except Shipment.DoesNotExist:
            return Response({"detail": "Shipment not found."}, status=404)
        except IntegrityError:
            return Response({"detail": "A cash declaration already exists or conflicts with this shipment."}, status=409)
        return Response({
            "id": item.pk, "order_id": item.order_id, "shipment_id": item.shipment_id,
            "declared_amount": str(item.declared_amount), "currency": item.currency,
            "expected_order_total": str(item.expected_order_total),
            "submitted_at": item.submitted_at,
            "status": "declaration_only_not_payment_confirmation",
        }, status=201)


class CODDepositCreateView(APIView):
    permission_classes = [ETGFinancePermission]

    def post(self, request):
        data = CODDepositInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item = record_cod_central_deposit(actor=request.user, **data.validated_data)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        except IntegrityError:
            return Response({"detail": "This provider deposit reference has already been recorded."}, status=409)
        return Response({
            "id": item.pk, "provider": item.provider, "provider_reference": item.provider_reference,
            "destination_code": item.destination_code, "amount": str(item.amount),
            "currency": item.currency, "recorded_at": item.recorded_at,
            "status": "deposit_recorded_awaiting_reconciliation",
        }, status=201)


class CODReconciliationQueueView(APIView):
    permission_classes = [ETGFinancePermission]

    def get(self, request):
        qs = CODReconciliation.objects.select_related("declaration", "deposit").order_by("-created_at")[:100]
        declarations = CODCashDeclaration.objects.filter(
            reconciliation__isnull=True
        ).select_related("order", "shipment", "courier").order_by("-submitted_at")[:100]
        deposits = CODDeposit.objects.filter(
            status=CODDeposit.Status.RECORDED
        ).select_related("recorded_by").order_by("-deposited_at")[:100]
        return Response({
            "reconciliations": [_reconciliation_data(item) for item in qs],
            "unmatched_declarations": [
                {"id": item.pk, "order_id": item.order_id, "shipment_id": item.shipment_id,
                 "courier_id": item.courier_id, "declared_amount": str(item.declared_amount),
                 "expected_order_total": str(item.expected_order_total), "currency": item.currency,
                 "submitted_at": item.submitted_at, "evidence_reference": item.evidence_reference}
                for item in declarations
            ],
            "unallocated_deposits": [
                {"id": item.pk, "provider": item.provider, "provider_reference": item.provider_reference,
                 "destination_code": item.destination_code, "amount": str(item.amount),
                 "available_amount": str(item.available_amount),
                 "currency": item.currency, "recorded_by_id": item.recorded_by_id,
                 "status": item.status, "deposited_at": item.deposited_at, "statement_evidence_reference": item.statement_evidence_reference}
                for item in deposits
            ],
        })

    def post(self, request):
        data = CODReconciliationInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item = create_cod_reconciliation(actor=request.user, **data.validated_data)
        except (DjangoValidationError, CODCashDeclaration.DoesNotExist, CODDeposit.DoesNotExist) as exc:
            detail = exc.messages if isinstance(exc, DjangoValidationError) else "Declaration or deposit not found."
            return Response({"detail": detail}, status=400)
        except IntegrityError:
            return Response({"detail": "This declaration or deposit allocation conflicts with an existing record."}, status=409)
        return Response(_reconciliation_data(item), status=201)


class CODReconciliationApproveView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk):
        data = CODDecisionInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item = approve_cod_reconciliation(reconciliation_id=pk, actor=request.user, note=data.validated_data.get("note", ""))
        except CODReconciliation.DoesNotExist:
            return Response({"detail": "COD reconciliation not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_reconciliation_data(item))


class CODReconciliationRejectView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk):
        data = CODDecisionInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item = reject_cod_reconciliation(reconciliation_id=pk, actor=request.user, note=data.validated_data.get("note", ""))
        except CODReconciliation.DoesNotExist:
            return Response({"detail": "COD reconciliation not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_reconciliation_data(item))

class CODDepositReverseView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk):
        data = CODDecisionInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item = reverse_cod_deposit(
                deposit_id=pk, actor=request.user,
                note=data.validated_data.get("note", ""),
            )
        except CODDeposit.DoesNotExist:
            return Response({"detail": "COD deposit not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": item.pk, "status": item.status,
            "provider_reference": item.provider_reference,
            "amount": str(item.amount), "currency": item.currency,
        })



class CODDepositAllocationCreateView(APIView):
    permission_classes = [ETGFinancePermission]

    def post(self, request, pk):
        data = CODAllocationInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            allocation = add_cod_deposit_allocation(
                reconciliation_id=pk, actor=request.user, **data.validated_data
            )
        except CODReconciliation.DoesNotExist:
            return Response({"detail": "COD reconciliation not found."}, status=404)
        except (DjangoValidationError, CODDeposit.DoesNotExist) as exc:
            detail = exc.messages if isinstance(exc, DjangoValidationError) else "COD deposit not found."
            return Response({"detail": detail}, status=400)
        except IntegrityError:
            return Response({"detail": "This deposit is already allocated to this reconciliation."}, status=409)
        return Response({
            "id": allocation.pk, "reconciliation_id": allocation.reconciliation_id,
            "deposit_id": allocation.deposit_id, "amount": str(allocation.amount),
            "currency": allocation.currency, "status": allocation.status,
        }, status=201)


class CODDepositAllocationDecisionView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk, decision):
        if decision not in {"approve", "reject"}:
            return Response({"detail": "Invalid allocation decision."}, status=400)
        data = CODAllocationDecisionInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            allocation = decide_cod_deposit_allocation(
                allocation_id=pk, actor=request.user, decision=decision,
                note=data.validated_data.get("note", ""),
            )
        except CODDepositAllocation.DoesNotExist:
            return Response({"detail": "COD allocation not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": allocation.pk, "reconciliation_id": allocation.reconciliation_id,
            "deposit_id": allocation.deposit_id, "amount": str(allocation.amount),
            "currency": allocation.currency, "status": allocation.status,
            "approved_by_id": allocation.approved_by_id,
        })
