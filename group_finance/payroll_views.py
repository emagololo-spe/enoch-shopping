"""ETG payroll and employee payout-profile API."""
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    EmployeePaymentProfile, FinanceAuditEvent, PayrollLine, PayrollRun,
    StaffCompensation,
)
from .permissions import ETGFinancePermission, ETGFinanceSupervisorPermission
from .payroll import (
    approve_payroll_run, approve_staff_compensation, create_payroll_run,
    deactivate_staff_compensation, settle_payroll_line,
)

User = get_user_model()


def _profile_data(profile):
    return {
        "method": profile.method,
        "masked_destination": profile.masked_destination,
        "is_verified": profile.is_verified,
        "verified_at": profile.verified_at.isoformat() if profile.verified_at else None,
    }


def _run_data(run):
    return {
        "id": run.pk,
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "pay_date": run.pay_date.isoformat(),
        "currency": run.currency,
        "total_amount": str(run.total_amount),
        "status": run.status,
        "created_by": run.created_by.username,
        "approved_by": run.approved_by.username if run.approved_by_id else None,
        "lines": [{
            "id": line.pk,
            "employee_id": line.employee_id,
            "employee": line.employee.get_full_name() or line.employee.username,
            "gross_amount": str(line.gross_amount),
            "deductions": str(line.deductions),
            "net_amount": str(line.net_amount),
            "status": line.status,
        } for line in run.lines.select_related("employee").all()],
    }


class EmployeePaymentProfileSelfView(APIView):
    """Staff can submit only a masked destination; Finance verifies it separately."""
    permission_classes = [permissions.IsAuthenticated]

    def _allowed(self, request):
        return bool(request.user.is_authenticated and request.user.is_active
                    and request.user.is_staff and not request.user.is_superuser)

    def get(self, request):
        if not self._allowed(request):
            return Response({"detail": "Active ETG staff access is required."}, status=403)
        profile = EmployeePaymentProfile.objects.filter(user=request.user).first()
        return Response(_profile_data(profile) if profile else None)

    @transaction.atomic
    def put(self, request):
        if not self._allowed(request):
            return Response({"detail": "Active ETG staff access is required."}, status=403)
        method = str(request.data.get("method") or "").strip().lower()
        masked = str(request.data.get("masked_destination") or "").strip()
        if method not in EmployeePaymentProfile.Method.values or not masked:
            return Response({"detail": "Choose MTN MoMo, Airtel Money or bank transfer and provide a masked destination."}, status=400)
        import re
        if len(re.sub(r"\D", "", masked)) > 8:
            return Response({"detail": "Enter a masked destination only; do not submit a full phone or bank account number."}, status=400)
        profile, created = EmployeePaymentProfile.objects.select_for_update().get_or_create(
            user=request.user,
            defaults={"method": method, "masked_destination": masked},
        )
        if created:
            FinanceAuditEvent.objects.create(
                entity_type="staff_payment_profile", object_id=profile.pk,
                action="destination_submitted", actor=request.user,
                note="Staff member submitted a masked payroll destination for Finance verification.",
                metadata={"method": method},
            )
        if profile.method != method or profile.masked_destination != masked:
            profile.method = method
            profile.masked_destination = masked
            profile.provider_recipient_reference = ""
            profile.is_verified = False
            profile.verified_by = None
            profile.verified_at = None
            try:
                profile.save()
            except DjangoValidationError as exc:
                return Response({"detail": exc.messages}, status=400)
            FinanceAuditEvent.objects.create(
                entity_type="staff_payment_profile", object_id=profile.pk,
                action="destination_changed", actor=request.user,
                note="Staff member changed their masked payroll destination; prior verification was revoked.",
                metadata={"method": method},
            )
        return Response(_profile_data(profile))


class FinancePaymentProfileVerificationView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def get(self, request):
        profiles = EmployeePaymentProfile.objects.select_related(
            "user", "verified_by"
        ).order_by("is_verified", "user__username")
        return Response([{
            "employee_id": profile.user_id,
            "employee": profile.user.get_full_name() or profile.user.username,
            **_profile_data(profile),
        } for profile in profiles])

    @transaction.atomic
    def post(self, request, user_id):
        profile = EmployeePaymentProfile.objects.select_for_update().filter(user_id=user_id).first()
        if profile is None:
            return Response({"detail": "Employee payment profile not found."}, status=404)
        raw_recipient_reference = request.data.get("provider_recipient_reference")
        if not isinstance(raw_recipient_reference, str):
            return Response({"detail": "Provider recipient reference must be text."}, status=400)
        recipient_reference = raw_recipient_reference.strip()
        if (
            not recipient_reference
            or len(recipient_reference) > 180
            or any(ord(character) < 32 or ord(character) == 127 for character in recipient_reference)
        ):
            return Response({"detail": "A valid opaque recipient reference from the payout provider is required (1–180 characters, without control characters)."}, status=400)
        if profile.user_id == request.user.pk:
            return Response({"detail": "You cannot verify your own payroll destination."}, status=403)
        if EmployeePaymentProfile.objects.filter(
            provider_recipient_reference=recipient_reference, is_verified=True
        ).exclude(pk=profile.pk).exists():
            return Response({"detail": "This provider recipient reference is already linked to another staff member."}, status=409)
        profile.provider_recipient_reference = recipient_reference
        profile.is_verified = True
        profile.verified_by = request.user
        profile.verified_at = timezone.now()
        try:
            profile.save()
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        FinanceAuditEvent.objects.create(
            entity_type="staff_payment_profile", object_id=profile.pk,
            action="destination_verified", actor=request.user,
            note="Payroll destination verified against the provider's recipient record.",
            metadata={"employee_id": profile.user_id, "method": profile.method},
        )
        return Response({"employee_id": profile.user_id, "is_verified": True})


class StaffCompensationListCreateView(APIView):
    permission_classes = [ETGFinancePermission]

    def get(self, request):
        rows = StaffCompensation.objects.select_related(
            "employee", "created_by", "approved_by"
        ).order_by("employee__username")
        return Response([{
            "id": item.pk, "employee_id": item.employee_id,
            "employee": item.employee.get_full_name() or item.employee.username,
            "base_salary": str(item.base_salary), "currency": item.currency,
            "frequency": item.frequency, "effective_from": item.effective_from.isoformat(),
            "is_active": item.is_active, "approved": bool(item.approved_by_id),
        } for item in rows])

    @transaction.atomic
    def post(self, request):
        try:
            employee = User.objects.get(
                pk=request.data.get("employee_id"), is_staff=True,
                is_active=True, is_superuser=False,
            )
            salary = Decimal(str(request.data.get("base_salary", "")))
            effective = parse_date(str(request.data.get("effective_from", "")))
            currency = str(request.data.get("currency") or "UGX").strip().upper()
            if not salary.is_finite() or salary <= 0 or effective is None:
                raise ValueError
            if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
                raise ValueError
            if StaffCompensation.objects.filter(employee=employee, is_active=True).exists():
                return Response({"detail": "Deactivate the current salary terms before creating a new effective salary record."}, status=409)
            item = StaffCompensation.objects.create(
                employee=employee, base_salary=salary, currency=currency,
                effective_from=effective, created_by=request.user,
            )
        except User.DoesNotExist:
            return Response({"detail": "Active non-owner ETG staff member not found."}, status=404)
        except (InvalidOperation, TypeError, ValueError, DjangoValidationError) as exc:
            detail = exc.messages if isinstance(exc, DjangoValidationError) else "Provide a valid positive salary, currency and effective date."
            return Response({"detail": detail}, status=400)
        return Response({"id": item.pk, "employee_id": item.employee_id,
                         "base_salary": str(item.base_salary), "currency": item.currency,
                         "effective_from": item.effective_from.isoformat(),
                         "status": "awaiting_independent_approval"}, status=201)


class StaffCompensationDeactivateView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def post(self, request, pk):
        try:
            item = deactivate_staff_compensation(pk, request.user)
        except StaffCompensation.DoesNotExist:
            return Response({"detail": "Salary terms not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({"id": item.pk, "is_active": False})


class StaffCompensationApproveView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def post(self, request, pk):
        try:
            item = approve_staff_compensation(pk, request.user)
        except StaffCompensation.DoesNotExist:
            return Response({"detail": "Salary terms not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response({"id": item.pk, "approved": True,
                         "approved_by": item.approved_by.username})


class PayrollRunListCreateView(APIView):
    permission_classes = [ETGFinancePermission]

    def get(self, request):
        runs = PayrollRun.objects.select_related("created_by", "approved_by").prefetch_related(
            "lines__employee"
        ).all()[:100]
        return Response([_run_data(run) for run in runs])

    def post(self, request):
        start = parse_date(str(request.data.get("period_start", "")))
        end = parse_date(str(request.data.get("period_end", "")))
        pay_date = parse_date(str(request.data.get("pay_date", "")))
        if not all((start, end, pay_date)):
            return Response({"detail": "Provide valid period_start, period_end and pay_date dates."}, status=400)
        try:
            run = create_payroll_run(
                period_start=start, period_end=end, pay_date=pay_date,
                currency=request.data.get("currency", "UGX"), actor=request.user,
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_run_data(run), status=201)


class PayrollRunApproveView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def post(self, request, pk):
        try:
            run = approve_payroll_run(pk, request.user)
        except PayrollRun.DoesNotExist:
            return Response({"detail": "Payroll run not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_run_data(run))


class PayrollLineSettleView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]
    etg_sensitive_action = True

    def post(self, request, pk):
        run = PayrollRun.objects.filter(lines__pk=pk).only(
            "created_by_id", "approved_by_id"
        ).first()
        if run and request.user.pk in {run.created_by_id, run.approved_by_id}:
            return Response(
                {"detail": "The payroll creator or approver cannot settle its payments."},
                status=403,
            )
        try:
            line = settle_payroll_line(
                line_id=pk, actor=request.user,
                payment_reference=request.data.get("payment_reference", ""),
                evidence_reference=request.data.get("evidence_reference", ""),
            )
        except PayrollLine.DoesNotExist:
            return Response({"detail": "Payroll line not found."}, status=404)
        except DjangoValidationError as exc:
            message = " ".join(exc.messages)
            if "creator or approver cannot settle" in message:
                return Response({"detail": exc.messages}, status=403)
            return Response({"detail": exc.messages}, status=400)
        return Response({
            "id": line.pk, "employee_id": line.employee_id,
            "status": line.status, "amount": str(line.net_amount),
            "currency": line.currency, "payment_reference": line.payment_reference,
            "paid_at": line.paid_at.isoformat(),
        })
