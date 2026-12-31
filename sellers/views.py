from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from catalog.models import Product
from orders.models import Order, OrderItem

from .models import SellerAppeal, SellerAppealEvent, SellerProfile, SellerVerificationEvent
from .permissions import SellerOwnerOrReadOnly
from .serializers import SellerProfileSerializer
from users.access_control import has_division_access


class SellerProfileViewSet(viewsets.ModelViewSet):
    queryset = SellerProfile.objects.select_related("user").all().order_by("-created_at")
    serializer_class = SellerProfileSerializer
    permission_classes = [SellerOwnerOrReadOnly]

    def get_queryset(self):
        queryset = SellerProfile.objects.select_related("user").all().order_by("-created_at")
        actor = self.request.user
        if actor.is_authenticated and self.action in {"store_location", "verify_store_location"} and has_division_access(
            actor, "logistics", "supervisor"
        ):
            # Logistics supervisors need this seller record only for the collection-point workflow.
            return queryset
        if actor.is_authenticated and (
            actor.is_superuser or has_division_access(actor, "shopping", "viewer")
        ):
            return queryset
        if actor.is_authenticated:
            return queryset.filter(Q(status=SellerProfile.Status.VERIFIED) | Q(user=actor)).distinct()
        return queryset.filter(status=SellerProfile.Status.VERIFIED)

    def perform_create(self, serializer):
        if not self.request.user.is_authenticated:
            raise PermissionDenied("Authentication is required to create a seller profile.")
        if hasattr(self.request.user, "seller_profile"):
            raise PermissionDenied("You already have a seller profile.")
        # The serializer makes verification status and commission rate read-only.
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["get", "patch"], url_path="store-location")
    def store_location(self, request, pk=None):
        seller = self.get_object()
        is_owner = seller.user_id == request.user.id
        can_review = (
            has_division_access(request.user, "shopping", "supervisor")
            or has_division_access(request.user, "logistics", "supervisor")
        )
        if not (is_owner or can_review):
            return Response({"detail": "This collection-point location is private to the seller and authorised ETG staff."}, status=403)
        if request.method == "PATCH":
            if not (is_owner or has_division_access(request.user, "shopping", "supervisor")):
                return Response({"detail": "Only the seller or an authorised Shopping supervisor can edit this location."}, status=403)
            serializer = self.get_serializer(seller, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            seller = serializer.save()
        return Response({
            "seller_id": seller.pk,
            "store_address": seller.store_address,
            "store_latitude": str(seller.store_latitude) if seller.store_latitude is not None else None,
            "store_longitude": str(seller.store_longitude) if seller.store_longitude is not None else None,
            "verified": seller.store_location_verified,
            "verified_at": seller.store_location_verified_at,
        })

    @action(detail=True, methods=["post"], url_path="verify-store-location")
    def verify_store_location(self, request, pk=None):
        if not (
            has_division_access(request.user, "logistics", "supervisor")
            or has_division_access(request.user, "shopping", "supervisor")
        ):
            return Response(
                {"detail": "Only an authorised Shopping or Logistics supervisor can verify seller collection points."},
                status=403,
            )
        seller = self.get_object()
        if not seller.store_address.strip() or seller.store_latitude is None or seller.store_longitude is None:
            return Response(
                {"detail": "The seller must submit a store address and both GPS coordinates first."},
                status=400,
            )
        seller.store_location_verified = True
        seller.store_location_verified_at = timezone.now()
        seller.store_location_verified_by = request.user
        seller.save()
        LogEntry.objects.create(
            user_id=request.user.pk,
            content_type=ContentType.objects.get_for_model(SellerProfile),
            object_id=str(seller.pk),
            object_repr=str(seller),
            action_flag=CHANGE,
            change_message="Verified seller store collection-point address and GPS coordinates.",
        )
        return Response({
            "verified": True,
            "seller_id": seller.pk,
            "verified_at": seller.store_location_verified_at,
            "detail": "Seller collection point verified. A later location edit will require verification again.",
        })


    @action(detail=True, methods=["post"], url_path="submit-appeal")
    def submit_appeal(self, request, pk=None):
        seller = self.get_object()
        if seller.user_id != request.user.id:
            return Response({"detail": "Only this seller can submit an appeal."}, status=403)
        if seller.status != SellerProfile.Status.SUSPENDED:
            return Response({"detail": "Appeals are available for suspended seller accounts."}, status=400)
        reason = request.data.get("reason")
        evidence_reference = request.data.get("evidence_reference", "")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1500:
            return Response({"detail": "Provide an appeal reason of up to 1500 characters."}, status=400)
        if not isinstance(evidence_reference, str) or len(evidence_reference) > 180:
            return Response({"detail": "Evidence reference must be text up to 180 characters."}, status=400)
        try:
            with transaction.atomic():
                appeal = SellerAppeal.objects.create(
                    seller=seller, submitted_by=request.user,
                    reason=reason.strip(), evidence_reference=evidence_reference.strip(),
                )
                SellerAppealEvent.objects.create(
                    appeal=appeal, actor=request.user, previous_status="",
                    new_status=appeal.status, note="Seller submitted an appeal.",
                )
        except IntegrityError:
            return Response({"detail": "An appeal is already open for this seller."}, status=409)
        return Response({
            "id": appeal.pk, "status": appeal.status,
            "created_at": appeal.created_at,
            "detail": "Your appeal has been submitted for independent review.",
        }, status=201)

    @action(detail=True, methods=["get"], url_path="appeals")
    def appeals(self, request, pk=None):
        seller = self.get_object()
        if seller.user_id != request.user.id and not request.user.is_superuser:
            return Response({"detail": "Appeal details are private to the seller and Group Owner."}, status=403)
        return Response([{
            "id": appeal.pk, "status": appeal.status,
            "reason": appeal.reason if appeal.submitted_by_id == request.user.id or request.user.is_superuser else "",
            "decision_note": appeal.decision_note,
            "created_at": appeal.created_at, "reviewed_at": appeal.reviewed_at,
        } for appeal in seller.appeals.all()])

    @action(detail=True, methods=["post"], url_path="review-appeal")
    def review_appeal(self, request, pk=None):
        if not request.user.is_superuser:
            return Response({"detail": "Only the Group Owner can decide seller appeals."}, status=403)
        seller = self.get_object()
        appeal_id = request.data.get("appeal_id")
        outcome = request.data.get("outcome")
        note = request.data.get("note")
        if not isinstance(outcome, str) or outcome not in {
            SellerAppeal.Status.IN_REVIEW, SellerAppeal.Status.UPHELD,
            SellerAppeal.Status.REINSTATED, SellerAppeal.Status.CLOSED,
        }:
            return Response({"detail": "Unsupported appeal outcome."}, status=400)
        if not isinstance(note, str) or not note.strip() or len(note) > 1500:
            return Response({"detail": "A written review finding of up to 1500 characters is required."}, status=400)
        reinstatement_checks = {
            "identity_checked": request.data.get("identity_checked") is True,
            "business_checked": request.data.get("business_checked") is True,
            "contact_checked": request.data.get("contact_checked") is True,
            "location_checked": request.data.get("location_checked") is True,
        }
        reinstatement_evidence = request.data.get("verification_evidence_reference", "")
        if outcome == SellerAppeal.Status.REINSTATED and (
            not all(reinstatement_checks.values())
            or not isinstance(reinstatement_evidence, str)
            or not reinstatement_evidence.strip()
            or len(reinstatement_evidence) > 180
        ):
            return Response({
                "detail": "Reinstatement requires fresh identity, business, contact and location checks plus a verification evidence reference."
            }, status=400)
        with transaction.atomic():
            appeal = SellerAppeal.objects.select_for_update().filter(
                pk=appeal_id, seller=seller
            ).first()
            if appeal is None:
                return Response({"detail": "Appeal not found."}, status=404)
            if appeal.status not in {SellerAppeal.Status.SUBMITTED, SellerAppeal.Status.IN_REVIEW}:
                return Response({"detail": "This appeal has already been decided."}, status=409)
            if outcome == SellerAppeal.Status.IN_REVIEW and appeal.status == SellerAppeal.Status.IN_REVIEW:
                return Response({"detail": "This appeal is already in review. Choose a final outcome when the review is complete."}, status=409)
            if outcome == SellerAppeal.Status.REINSTATED and seller.status != SellerProfile.Status.SUSPENDED:
                return Response({"detail": "Only a currently suspended seller can be reinstated through an appeal."}, status=409)
            previous = appeal.status
            appeal.status = outcome
            appeal.reviewer = request.user
            appeal.decision_note = note.strip()
            appeal.reviewed_at = None if outcome == SellerAppeal.Status.IN_REVIEW else timezone.now()
            appeal.save(update_fields=[
                "status", "reviewer", "decision_note", "reviewed_at",
            ])
            if outcome == SellerAppeal.Status.REINSTATED:
                seller.status = SellerProfile.Status.VERIFIED
                seller.save(update_fields=["status", "updated_at"])
                SellerVerificationEvent.objects.create(
                    seller=seller, actor=request.user,
                    previous_status=SellerProfile.Status.SUSPENDED,
                    new_status=SellerProfile.Status.VERIFIED,
                    reason=note.strip(),
                    evidence_reference=reinstatement_evidence.strip(),
                    **reinstatement_checks,
                )
            SellerAppealEvent.objects.create(
                appeal=appeal, actor=request.user, previous_status=previous,
                new_status=outcome, note=note.strip(),
            )
            from notifications.services import create_notification
            create_notification(
                seller.user, "Seller appeal update",
                f"Your appeal for {seller.store_name} is now {appeal.get_status_display()}. Review note: {note.strip()}",
                notification_type="account", related_id=appeal.pk,
                related_type="seller_appeal",
            )
        return Response({"id": appeal.pk, "status": appeal.status})


    @action(detail=True, methods=["post"], url_path="suspend-seller")
    def suspend_seller(self, request, pk=None):
        if not request.user.is_superuser:
            return Response({"detail": "Only the Group Owner can suspend a seller."}, status=403)
        seller = self.get_object()
        if seller.status != SellerProfile.Status.VERIFIED:
            return Response({"detail": "Only a verified seller can be suspended."}, status=409)
        reason = request.data.get("reason")
        evidence_reference = request.data.get("evidence_reference")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            return Response({"detail": "A written suspension reason is required."}, status=400)
        if not isinstance(evidence_reference, str) or not evidence_reference.strip() or len(evidence_reference) > 180:
            return Response({"detail": "A non-sensitive evidence reference is required."}, status=400)
        with transaction.atomic():
            seller = SellerProfile.objects.select_for_update().get(pk=seller.pk)
            if seller.status != SellerProfile.Status.VERIFIED:
                return Response({"detail": "Seller status changed; refresh and review again."}, status=409)
            seller.status = SellerProfile.Status.SUSPENDED
            seller.save(update_fields=["status", "updated_at"])
            SellerVerificationEvent.objects.create(
                seller=seller, actor=request.user,
                previous_status=SellerProfile.Status.VERIFIED,
                new_status=SellerProfile.Status.SUSPENDED,
                reason=reason.strip(), evidence_reference=evidence_reference.strip(),
            )
            from notifications.services import create_notification
            create_notification(
                seller.user, "Seller account suspended",
                f"Your seller account {seller.store_name} has been suspended. Reason: {reason.strip()} You may review the decision and submit an appeal in Seller Centre.",
                notification_type="account", related_id=seller.pk,
                related_type="seller_profile",
            )
        return Response({
            "seller_id": seller.pk, "status": seller.status,
            "detail": "Seller suspended. The seller may submit an appeal.",
        })

    @action(detail=True, methods=["post"], url_path="verify-seller")
    def verify_seller(self, request, pk=None):
        if not request.user.is_superuser:
            return Response({"detail": "Only the Group Owner can verify seller applications."}, status=403)
        seller = self.get_object()
        if seller.status != SellerProfile.Status.PENDING:
            return Response({"detail": "Only pending seller applications can be verified."}, status=409)
        reason = request.data.get("reason")
        evidence_reference = request.data.get("evidence_reference")
        checks = {
            "identity_checked": request.data.get("identity_checked") is True,
            "business_checked": request.data.get("business_checked") is True,
            "contact_checked": request.data.get("contact_checked") is True,
            "location_checked": request.data.get("location_checked") is True,
        }
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            return Response({"detail": "A verification decision reason is required."}, status=400)
        if not isinstance(evidence_reference, str) or not evidence_reference.strip() or len(evidence_reference) > 180:
            return Response({"detail": "A non-sensitive evidence reference is required."}, status=400)
        if not all(checks.values()):
            return Response({"detail": "Identity, business, contact and location checks must all be confirmed before verification."}, status=400)
        with transaction.atomic():
            seller = SellerProfile.objects.select_for_update().get(pk=seller.pk)
            if seller.status != SellerProfile.Status.PENDING:
                return Response({"detail": "Seller status changed; refresh and review again."}, status=409)
            seller.status = SellerProfile.Status.VERIFIED
            seller.save(update_fields=["status", "updated_at"])
            SellerVerificationEvent.objects.create(
                seller=seller, actor=request.user, previous_status=SellerProfile.Status.PENDING,
                new_status=SellerProfile.Status.VERIFIED, reason=reason.strip(),
                evidence_reference=evidence_reference.strip(), **checks,
            )
            from notifications.services import create_notification
            create_notification(
                seller.user, "Seller account verified",
                f"Your seller account {seller.store_name} has been verified. You can now access Seller Centre and submit product listings for review.",
                notification_type="account", related_id=seller.pk,
                related_type="seller_profile",
            )
        return Response({"seller_id": seller.pk, "status": seller.status, "detail": "Seller verification recorded."})

    @action(detail=False, methods=["get"], url_path="dashboard")
    def dashboard(self, request):
        if not request.user.is_authenticated:
            return Response({"detail": "Authentication required."}, status=401)
        try:
            seller = request.user.seller_profile
        except SellerProfile.DoesNotExist:
            return Response({"detail": "Create a seller profile first."}, status=400)

        products = Product.objects.filter(seller=seller)
        item_qs = OrderItem.objects.filter(product__seller=seller)
        order_ids = item_qs.values_list("order_id", flat=True).distinct()
        orders = Order.objects.filter(id__in=order_ids)

        # Gross merchandise value from paid/fulfilled orders only.
        # Multiply saved unit price by quantity; exclude pending, cancelled
        # and refunded orders from this seller revenue snapshot.
        revenue = item_qs.filter(
            order__status__in=[
                Order.Status.PAID,
                Order.Status.PROCESSING,
                Order.Status.SHIPPED,
                Order.Status.DELIVERED,
            ]
        ).aggregate(
            total=Sum(F("unit_price") * F("quantity"))
        )["total"] or 0
        return Response({
            "seller": SellerProfileSerializer(seller).data,
            "metrics": {
                "products": products.count(),
                "stock_units": products.aggregate(total=Sum("stock_quantity"))["total"] or 0,
                "orders": orders.count(),
                "revenue_snapshot": str(revenue),
            },
            "products": list(products.values(
                "id", "name", "price", "currency", "stock_quantity", "status"
            )[:50]),
        })
