import csv
from rest_framework import viewsets, permissions, status
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import get_object_or_404, redirect, render
from django.http import HttpResponse, StreamingHttpResponse
from django.views.decorators.http import require_http_methods, require_GET
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from django.conf import settings
from django.db.models import Q, Sum, Count
from django.core.exceptions import PermissionDenied, ValidationError
from users.access_control import has_division_access
from rest_framework.exceptions import PermissionDenied as ApiPermissionDenied, ValidationError as ApiValidationError, NotFound as ApiNotFound
from integrations.models import GeneralMediaAsset
from .models import (
    AdCampaign, VideoAd, Banner, ProductPromotion, AdBillingEvent,
    AdMetrics, Sponsorship, AdRequest
)
from .services import (submit_campaign, review_campaign, pause_campaign, issue_campaign_invoice, submit_campaign_payment_reference, verify_campaign_payment, activate_paid_campaign)
from .models import AdCampaignInvoice
from .forms import AdvertiserCampaignForm, AdvertiserBannerForm, AdvertiserProductPromotionForm, AdvertiserVideoAdForm
from .serializers import (
    AdCampaignSerializer, VideoAdSerializer, BannerSerializer,
    ProductPromotionSerializer, AdMetricsSerializer, SponsorshipSerializer,
    AdRequestSerializer
)






def _upload_and_attach_quarantined_ad_media(
    request, creative, *, creative_type, slot, asset_type,
):
    """Accept a bounded upload into private quarantine and attach it to a draft."""
    uploaded_file = request.FILES.get("file")
    if not uploaded_file:
        raise ApiValidationError({"file": "Choose a media file to upload."})
    if hasattr(creative, "campaign"):
        if creative.campaign.status not in {"draft", "rejected"} or creative.active:
            raise ApiValidationError("Media uploads are allowed only for inactive creatives in draft or rejected campaigns.")
    elif creative.active:
        raise ApiValidationError("Active sponsorships cannot change their logo.")
    slot_fields = {
        "banner_image": "media_asset",
        "video_file": "video_media_asset",
        "video_thumbnail": "thumbnail_media_asset",
        "sponsor_logo": "logo_media_asset",
    }
    current_field = slot_fields.get(slot)
    if not current_field:
        raise ApiValidationError({"slot": "The requested media slot is not supported."})
    if getattr(creative, f"{current_field}_id"):
        raise ApiValidationError("This media slot already has an asset. Use the approved replacement workflow.")
    if not (
        getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False)
        and getattr(settings, "ETG_MEDIA_SCAN_ENABLED", False)
    ):
        return Response(
            {"detail": "Private media storage and malware scanning are not enabled. No file was accepted.", "accepted": False},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    from integrations.general_media_storage import (
        GeneralMediaStorageError, store_quarantined_general_media_upload,
    )
    from .general_media import attach_general_media_to_advertising

    try:
        asset = store_quarantined_general_media_upload(
            uploaded_file, asset_type=asset_type,
            owner=request.user, created_by=request.user,
        )
    except GeneralMediaStorageError:
        return Response(
            {"detail": "Private media storage is temporarily unavailable. Please retry later.", "accepted": False},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    try:
        attach_general_media_to_advertising(
            asset.pk, actor=request.user, creative_type=creative_type,
            creative_id=creative.pk, slot=slot,
        )
    except (PermissionDenied, ValidationError) as exc:
        # Keep the object private and quarantined; never expose internal exception text.
        detail = exc.messages if isinstance(exc, ValidationError) else "You are not authorised to attach this media."
        return Response(
            {"asset_id": asset.pk, "processing_status": asset.processing_status,
             "detail": f"Upload is quarantined but was not attached: {detail}"},
            status=status.HTTP_409_CONFLICT,
        )

    return Response({
        "creative_id": creative.pk,
        "asset_id": asset.pk,
        "processing_status": asset.processing_status,
        "moderation_status": asset.moderation_status,
        "detail": "Upload accepted into private quarantine. It is not available for display until malware scanning, moderation and publication checks pass.",
    }, status=status.HTTP_202_ACCEPTED)

def _attach_quarantined_ad_media(request, creative, *, creative_type, slot):
    """Attach an already-uploaded private media asset; never publishes it."""
    asset_id = request.data.get("asset_id")
    if not str(asset_id or "").isdigit() or int(asset_id) < 1:
        raise ApiValidationError({"asset_id": "A valid positive media asset ID is required."})
    try:
        asset = GeneralMediaAsset.objects.only("id", "processing_status", "moderation_status").get(pk=int(asset_id))
    except GeneralMediaAsset.DoesNotExist as exc:
        raise ApiNotFound("Media asset was not found.") from exc
    from .general_media import attach_general_media_to_advertising

    try:
        attach_general_media_to_advertising(
            asset.pk, actor=request.user, creative_type=creative_type,
            creative_id=creative.pk, slot=slot,
        )
    except PermissionDenied as exc:
        raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
    except ValidationError as exc:
        raise ApiValidationError(exc.messages) from exc
    return Response({
        "creative_id": creative.pk,
        "asset_id": asset.pk,
        "processing_status": asset.processing_status,
        "moderation_status": asset.moderation_status,
        "detail": "Media attached to this draft. It remains private and cannot be displayed until scanning, moderation and publication checks pass.",
    }, status=status.HTTP_200_OK)

class AdCampaignViewSet(viewsets.ModelViewSet):
    """ViewSet for managing ad campaigns"""
    serializer_class = AdCampaignSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        if (
            has_division_access(user, "advertising", "supervisor")
            or has_division_access(user, "finance", "supervisor")
        ):
            return AdCampaign.objects.all()
        return AdCampaign.objects.filter(advertiser=user)
    
    def perform_create(self, serializer):
        serializer.save(advertiser=self.request.user)
    
    @action(detail=True, methods=['post'])
    def submit_for_review(self, request, pk=None):
        campaign = self.get_object()
        try:
            campaign = submit_campaign(campaign, request.user)
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({
            'status': campaign.status,
            'detail': 'Campaign submitted for staff review. It is not active and no advertising will run yet.',
        })

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAdminUser])
    def review(self, request, pk=None):
        campaign = self.get_object()
        try:
            campaign = review_campaign(
                campaign, request.user, request.data.get('decision'),
                request.data.get('reason', ''),
            )
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({
            'status': campaign.status,
            'detail': (
                'Campaign approved; billing verification and separate activation are still required.'
                if campaign.status == 'approved'
                else 'Campaign rejected. The advertiser may revise and resubmit it.'
            ),
        })

    @action(detail=True, methods=['post'])
    def pause(self, request, pk=None):
        """Pause a campaign"""
        campaign = self.get_object()
        try:
            campaign = pause_campaign(campaign, request.user)
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({'status': campaign.status})
    
    @action(detail=True, methods=['post'])
    def invoice(self, request, pk=None):
        campaign = self.get_object()
        try:
            invoice = issue_campaign_invoice(campaign, request.user)
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({
            "invoice_id": invoice.pk, "campaign_id": campaign.pk,
            "amount": str(invoice.amount), "currency": invoice.currency,
            "status": invoice.status, "issued_at": invoice.issued_at,
            "detail": "Invoice created. Payment must be made and independently verified by ETG finance staff.",
        })

    @action(detail=True, methods=['post'], url_path="submit-payment-reference")
    def submit_payment_reference(self, request, pk=None):
        campaign = self.get_object()
        try:
            invoice = AdCampaignInvoice.objects.get(campaign=campaign)
            invoice = submit_campaign_payment_reference(
                invoice, request.user,
                request.data.get("payment_method"),
                request.data.get("payment_reference"),
            )
        except AdCampaignInvoice.DoesNotExist:
            raise ApiValidationError("Request an invoice before submitting payment details.")
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({
            "invoice_id": invoice.pk, "status": invoice.status,
            "detail": "Payment reference recorded for finance review. Payment is not verified and the campaign remains inactive.",
        }, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAdminUser], url_path="verify-payment")
    def verify_payment(self, request, pk=None):
        campaign = self.get_object()
        try:
            invoice = AdCampaignInvoice.objects.get(campaign=campaign)
            invoice = verify_campaign_payment(
                invoice, request.user, request.data.get("payment_method"),
                request.data.get("payment_reference"),
            )
        except AdCampaignInvoice.DoesNotExist:
            raise ApiValidationError("Campaign invoice does not exist.")
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({
            "invoice_id": invoice.pk, "status": invoice.status,
            "verified_at": invoice.verified_at,
            "detail": "Payment recorded as verified by staff. Campaign activation remains separate.",
        })

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAdminUser])
    def activate(self, request, pk=None):
        campaign = self.get_object()
        try:
            campaign = activate_paid_campaign(campaign, request.user)
        except PermissionDenied as exc:
            raise ApiPermissionDenied("You are not authorised to perform this advertising action.") from None
        except ValidationError as exc:
            raise ApiValidationError(exc.messages)
        return Response({
            "status": campaign.status,
            "detail": "Campaign activated after payment verification and schedule checks.",
        })

    @action(detail=True, methods=['get'])
    def metrics(self, request, pk=None):
        """Get campaign metrics"""
        campaign = self.get_object()
        metrics = {
            'impressions': campaign.impressions,
            'clicks': campaign.clicks,
            'conversions': campaign.conversions,
            'ctr': campaign.ctr,
            'conversion_rate': campaign.conversion_rate,
            'roi': campaign.roi,
            'budget': str(campaign.budget),
            'spent': str(campaign.spent),
            'remaining': str(campaign.budget - campaign.spent),
        }
        return Response(metrics)


class VideoAdViewSet(viewsets.ModelViewSet):
    """ViewSet for video advertisements"""
    serializer_class = VideoAdSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        campaign_id = self.request.query_params.get('campaign', None)
        if campaign_id:
            return VideoAd.objects.filter(campaign__advertiser=self.request.user, campaign_id=campaign_id)
        return VideoAd.objects.filter(campaign__advertiser=self.request.user)
    
    @action(detail=True, methods=["post"], url_path="upload-media")
    def upload_media(self, request, pk=None):
        ad = self.get_object()
        requested_slot = request.data.get("slot", "video_file")
        upload_map = {
            "video_file": ("video_file", GeneralMediaAsset.AssetType.AD_VIDEO),
            "thumbnail": ("video_thumbnail", GeneralMediaAsset.AssetType.AD_THUMBNAIL),
        }
        if requested_slot not in upload_map:
            raise ApiValidationError({"slot": "Choose video_file or thumbnail."})
        slot, asset_type = upload_map[requested_slot]
        return _upload_and_attach_quarantined_ad_media(
            request, ad, creative_type="videoad", slot=slot, asset_type=asset_type,
        )

    @action(detail=True, methods=["post"], url_path="attach-media")
    def attach_media(self, request, pk=None):
        ad = self.get_object()
        requested_slot = request.data.get("slot", "video_file")
        slot_map = {"video_file": "video_file", "thumbnail": "video_thumbnail"}
        if requested_slot not in slot_map:
            raise ApiValidationError({"slot": "Choose video_file or thumbnail."})
        return _attach_quarantined_ad_media(
            request, ad, creative_type="videoad", slot=slot_map[requested_slot],
        )

    @action(detail=False, methods=['get'])
    def by_placement(self, request):
        """Get ads by placement"""
        placement = request.query_params.get('placement')
        if not placement:
            return Response({'error': 'placement parameter required'}, status=status.HTTP_400_BAD_REQUEST)
        
        ads = VideoAd.objects.filter(
            placement=placement,
            active=True,
            campaign__status='active',
            campaign__start_date__lte=timezone.now(),
            campaign__end_date__gte=timezone.now(),
        ).order_by('-priority')[:3]
        serializer = self.get_serializer(ads, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def track_view(self, request, pk=None):
        """Track video view"""
        ad = self.get_object()
        ad.views += 1
        ad.save()
        
        # Record metric
        AdMetrics.objects.create(
            campaign=ad.campaign,
            video_ad=ad,
            metric_type='view',
            user=request.user if request.user.is_authenticated else None,
            session_id=request.session.session_key or '',
            ip_address=self._get_client_ip(request),
            device_type=self._get_device_type(request)
        )
        
        return Response({'status': 'view tracked'})
    
    @action(detail=True, methods=['post'])
    def track_click(self, request, pk=None):
        """Track ad click"""
        ad = self.get_object()
        ad.clicks += 1
        ad.save()
        ad.campaign.clicks += 1
        ad.campaign.save()
        
        AdMetrics.objects.create(
            campaign=ad.campaign,
            video_ad=ad,
            metric_type='click',
            user=request.user if request.user.is_authenticated else None,
            session_id=request.session.session_key or '',
            ip_address=self._get_client_ip(request),
            device_type=self._get_device_type(request)
        )
        
        return Response({'status': 'click tracked'})
    
    @staticmethod
    def _get_client_ip(request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
    
    @staticmethod
    def _get_device_type(request):
        user_agent = request.META.get('HTTP_USER_AGENT', '').lower()
        if 'mobile' in user_agent or 'android' in user_agent:
            return 'mobile'
        elif 'tablet' in user_agent or 'ipad' in user_agent:
            return 'tablet'
        return 'desktop'


class BannerViewSet(viewsets.ModelViewSet):
    """ViewSet for banner advertisements"""
    serializer_class = BannerSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        campaign_id = self.request.query_params.get('campaign', None)
        if campaign_id:
            return Banner.objects.filter(campaign__advertiser=self.request.user, campaign_id=campaign_id)
        return Banner.objects.filter(campaign__advertiser=self.request.user)
    
    @action(detail=True, methods=["post"], url_path="upload-media")
    def upload_media(self, request, pk=None):
        banner = self.get_object()
        return _upload_and_attach_quarantined_ad_media(
            request, banner, creative_type="banner", slot="banner_image",
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
        )

    @action(detail=True, methods=["post"], url_path="attach-media")
    def attach_media(self, request, pk=None):
        banner = self.get_object()
        return _attach_quarantined_ad_media(
            request, banner, creative_type="banner", slot="banner_image",
        )

    @action(detail=False, methods=['get'])
    def by_placement(self, request):
        """Get banners by placement"""
        placement = request.query_params.get('placement')
        if not placement:
            return Response({'error': 'placement parameter required'}, status=status.HTTP_400_BAD_REQUEST)
        
        banners = Banner.objects.filter(
            placement=placement,
            active=True,
            campaign__status='active',
            campaign__start_date__lte=timezone.now(),
            campaign__end_date__gte=timezone.now(),
        ).order_by('-priority')[:2]
        serializer = self.get_serializer(banners, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def track_impression(self, request, pk=None):
        """Track banner impression"""
        banner = self.get_object()
        banner.impressions += 1
        banner.save()
        banner.campaign.impressions += 1
        banner.campaign.save()
        
        AdMetrics.objects.create(
            campaign=banner.campaign,
            banner=banner,
            metric_type='impression',
            user=request.user if request.user.is_authenticated else None,
            session_id=request.session.session_key or '',
        )
        
        return Response({'status': 'impression tracked'})


class ProductPromotionViewSet(viewsets.ModelViewSet):
    """ViewSet for product promotions"""
    serializer_class = ProductPromotionSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return ProductPromotion.objects.filter(campaign__advertiser=self.request.user)
    
    @action(detail=False, methods=['get'])
    def active(self, request):
        """Get active promotions"""
        promotions = ProductPromotion.objects.filter(
            active=True,
            campaign__status='active',
            campaign__start_date__lte=timezone.now(),
            campaign__end_date__gte=timezone.now(),
        ).select_related('product')
        serializer = self.get_serializer(promotions, many=True)
        return Response(serializer.data)


class SponsorshipViewSet(viewsets.ModelViewSet):
    """ViewSet for sponsorships"""
    serializer_class = SponsorshipSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return Sponsorship.objects.filter(sponsor=self.request.user)
    
    @action(detail=True, methods=["post"], url_path="upload-media")
    def upload_media(self, request, pk=None):
        sponsorship = self.get_object()
        return _upload_and_attach_quarantined_ad_media(
            request, sponsorship, creative_type="sponsorship", slot="sponsor_logo",
            asset_type=GeneralMediaAsset.AssetType.SPONSOR_LOGO,
        )

    @action(detail=True, methods=["post"], url_path="attach-media")
    def attach_media(self, request, pk=None):
        sponsorship = self.get_object()
        return _attach_quarantined_ad_media(
            request, sponsorship, creative_type="sponsorship", slot="sponsor_logo",
        )

    def perform_create(self, serializer):
        serializer.save(sponsor=self.request.user)
    
    @action(detail=False, methods=['get'])
    def active(self, request):
        """Get active sponsorships"""
        now = timezone.now()
        sponsorships = Sponsorship.objects.filter(
            active=True,
            start_date__lte=now,
            end_date__gte=now,
        )
        serializer = self.get_serializer(sponsorships, many=True)
        return Response(serializer.data)


class AdRequestViewSet(viewsets.ModelViewSet):
    """ViewSet for ad requests"""
    serializer_class = AdRequestSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return AdRequest.objects.filter(advertiser=self.request.user)
    
    def perform_create(self, serializer):
        serializer.save(advertiser=self.request.user)


class AdAnalyticsView(viewsets.ViewSet):
    """Analytics and reporting for ads"""
    permission_classes = [permissions.IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def dashboard(self, request):
        """Get dashboard metrics"""
        campaigns = AdCampaign.objects.filter(advertiser=request.user)
        
        total_metrics = campaigns.aggregate(
            total_impressions=Sum('impressions'),
            total_clicks=Sum('clicks'),
            total_conversions=Sum('conversions'),
            total_spent=Sum('spent'),
            total_budget=Sum('budget'),
        )
        
        return Response({
            'total_campaigns': campaigns.count(),
            'active_campaigns': campaigns.filter(status='active').count(),
            'metrics': total_metrics,
            'average_ctr': self._calculate_average_ctr(total_metrics),
        })
    
    @staticmethod
    def _calculate_average_ctr(metrics):
        impressions = metrics.get('total_impressions') or 0
        clicks = metrics.get('total_clicks') or 0
        return round((clicks / impressions * 100), 2) if impressions > 0 else 0



@login_required
@user_passes_test(lambda user: has_division_access(user, "advertising", "supervisor"))
@require_http_methods(["GET", "POST"])
def staff_campaign_moderation(request):
    """Staff workspace for reviewing submitted campaigns."""
    if request.method == "POST":
        campaign = get_object_or_404(
            AdCampaign, pk=request.POST.get("campaign_id"),
            status="pending_review",
        )
        try:
            result = review_campaign(
                campaign,
                request.user,
                request.POST.get("decision", ""),
                request.POST.get("reason", ""),
            )
        except (PermissionDenied, ValidationError) as exc:
            detail = "You are not authorised to perform this campaign action." if isinstance(exc, PermissionDenied) else "; ".join(exc.messages)
            messages.error(request, detail)
        else:
            messages.success(request, f"Campaign “{result.name}” reviewed: {result.get_status_display()}.")
        return redirect("advertising_staff_moderation")

    campaigns = AdCampaign.objects.filter(
        status="pending_review",
    ).select_related("advertiser").order_by("created_at")
    return render(
        request,
        "advertising/staff_moderation.html",
        {"campaigns": campaigns},
    )



@login_required
@user_passes_test(lambda user: has_division_access(user, "finance", "supervisor"))
@require_http_methods(["GET", "POST"])
def staff_campaign_billing(request):
    """Finance queue for recording verified receipts and activating paid campaigns."""
    if request.method == "POST":
        invoice = get_object_or_404(
            AdCampaignInvoice.objects.select_related("campaign"),
            pk=request.POST.get("invoice_id"),
        )
        action_name = request.POST.get("billing_action")
        try:
            if action_name == "verify":
                invoice = verify_campaign_payment(
                    invoice, request.user,
                    request.POST.get("payment_method"),
                    request.POST.get("payment_reference"),
                )
                messages.success(request, f"Payment for {invoice.campaign.name} recorded as verified.")
            elif action_name == "activate":
                campaign = activate_paid_campaign(invoice.campaign, request.user)
                messages.success(request, f"Campaign {campaign.name} is now active.")
            else:
                raise ValidationError("Unknown finance action.")
        except (PermissionDenied, ValidationError) as exc:
            detail = "You are not authorised to perform this campaign action." if isinstance(exc, PermissionDenied) else "; ".join(exc.messages)
            messages.error(request, detail)
        return redirect("advertising_staff_billing")

    base_invoices = AdCampaignInvoice.objects.select_related(
        "campaign", "campaign__advertiser", "verified_by"
    ).prefetch_related("events__actor")
    search_term = request.GET.get("q", "").strip()[:120]
    status_filter = request.GET.get("status", "all")
    invoices = base_invoices
    if status_filter in ("pending", "paid", "void"):
        invoices = invoices.filter(status=status_filter)
    if search_term:
        search_filter = (
            Q(campaign__name__icontains=search_term)
            | Q(campaign__advertiser__username__icontains=search_term)
            | Q(campaign__advertiser__email__icontains=search_term)
            | Q(payment_reference__icontains=search_term)
            | Q(events__note__icontains=search_term)
        )
        if search_term.isdigit():
            search_filter |= Q(pk=int(search_term))
        invoices = invoices.filter(search_filter).distinct()
    invoices = invoices.order_by("status", "-issued_at")
    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="etg-advertising-finance-reconciliation.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow([
            "Invoice ID", "Campaign", "Advertiser", "Advertiser email",
            "Currency", "Amount", "Invoice status", "Payment method",
            "Payment reference", "Issued at", "Verified at", "Verified by",
        ])
        for invoice in invoices:
            writer.writerow([
                invoice.pk, invoice.campaign.name, invoice.campaign.advertiser.username,
                invoice.campaign.advertiser.email, invoice.currency, invoice.amount,
                invoice.get_status_display(), invoice.payment_method,
                invoice.payment_reference, invoice.issued_at.isoformat(),
                invoice.verified_at.isoformat() if invoice.verified_at else "",
                invoice.verified_by.username if invoice.verified_by else "",
            ])
        return response
    currency_totals = list(
        base_invoices.filter(status=AdCampaignInvoice.Status.PAID)
        .values("currency")
        .annotate(total=Sum("amount"), invoice_count=Count("pk"))
        .order_by("currency")
    )
    pending_totals = list(
        base_invoices.filter(status=AdCampaignInvoice.Status.PENDING)
        .values("currency")
        .annotate(total=Sum("amount"), invoice_count=Count("pk"))
        .order_by("currency")
    )
    submitted_reference_count = AdBillingEvent.objects.filter(
        event_type="payment_reference_submitted",
        invoice__status=AdCampaignInvoice.Status.PENDING,
    ).values("invoice_id").distinct().count()
    summary = {
        "paid_count": base_invoices.filter(status="paid").count(),
        "pending_count": base_invoices.filter(status="pending").count(),
        "void_count": base_invoices.filter(status="void").count(),
        "submitted_reference_count": submitted_reference_count,
        "paid_totals": currency_totals,
        "pending_totals": pending_totals,
    }
    return render(
        request, "advertising/staff_billing.html",
        {
            "invoices": invoices, "summary": summary,
            "search_term": search_term, "status_filter": status_filter,
        },
    )



@login_required
def advertiser_campaign_invoice(request, invoice_id):
    """Display an invoice only to its owning advertiser; print-friendly HTML."""
    invoice = get_object_or_404(
        AdCampaignInvoice.objects.select_related("campaign", "campaign__advertiser")
        .prefetch_related("events__actor"),
        pk=invoice_id, campaign__advertiser=request.user,
    )
    return render(request, "advertising/advertiser_invoice.html", {"invoice": invoice})


@login_required
@require_http_methods(["GET", "POST"])
def advertiser_campaign_center(request):
    """Advertiser self-service campaign creation, creative upload and billing."""
    form = AdvertiserCampaignForm()
    banner_form = AdvertiserBannerForm(user=request.user)
    promotion_form = AdvertiserProductPromotionForm(user=request.user)
    video_form = AdvertiserVideoAdForm(user=request.user)

    editing_campaign = None
    if request.method == "GET" and request.GET.get("edit"):
        editing_campaign = get_object_or_404(
            AdCampaign, pk=request.GET.get("edit"),
            advertiser=request.user, status__in=("draft", "rejected"),
        )
        form = AdvertiserCampaignForm(instance=editing_campaign)

    if request.method == "POST":
        action_name = request.POST.get("action")
        if action_name in {"create", "save"}:
            campaign = None
            if action_name == "save":
                campaign = get_object_or_404(
                    AdCampaign, pk=request.POST.get("campaign_id"),
                    advertiser=request.user, status__in=("draft", "rejected"),
                )
            form = AdvertiserCampaignForm(request.POST, instance=campaign)
            if form.is_valid():
                campaign = form.save(commit=False)
                campaign.advertiser = request.user
                campaign.save()
                messages.success(
                    request,
                    f"Campaign “{campaign.name}” saved as a draft. Add at least one creative before submitting for review.",
                )
                return redirect("advertiser_campaign_center")
            editing_campaign = campaign
        elif action_name == "create_banner":
            banner_form = AdvertiserBannerForm(
                request.POST, request.FILES, user=request.user,
            )
            if banner_form.is_valid():
                banner = banner_form.save()
                messages.success(
                    request,
                    f"Banner creative “{banner.title}” saved to {banner.campaign.name}. It remains inactive until the campaign is reviewed, paid and activated.",
                )
                return redirect("advertiser_campaign_center")
        elif action_name == "create_promotion":
            promotion_form = AdvertiserProductPromotionForm(
                request.POST, user=request.user,
            )
            if promotion_form.is_valid():
                promotion = promotion_form.save()
                messages.success(
                    request,
                    f"Product promotion for {promotion.product.name} saved to {promotion.campaign.name}. It remains inactive until the campaign is reviewed, paid and activated.",
                )
                return redirect("advertiser_campaign_center")
        elif action_name == "create_video":
            video_form = AdvertiserVideoAdForm(
                request.POST, request.FILES, user=request.user,
            )
            if video_form.is_valid():
                video_ad = video_form.save()
                messages.success(
                    request,
                    f"Video creative “{video_ad.title}” saved to {video_ad.campaign.name}. It remains inactive until the campaign is reviewed, paid and activated.",
                )
                return redirect("advertiser_campaign_center")
        else:
            campaign = get_object_or_404(
                AdCampaign, pk=request.POST.get("campaign_id"),
                advertiser=request.user,
            )
            try:
                if action_name == "submit":
                    result = submit_campaign(campaign, request.user)
                    messages.success(request, f"{result.name} submitted for ETG review.")
                elif action_name == "invoice":
                    invoice = issue_campaign_invoice(campaign, request.user)
                    messages.success(
                        request,
                        f"Invoice #{invoice.pk} issued for {invoice.currency} {invoice.amount}. Payment is not yet verified.",
                    )
                elif action_name == "submit_payment_reference":
                    invoice = AdCampaignInvoice.objects.get(campaign=campaign)
                    invoice = submit_campaign_payment_reference(
                        invoice, request.user,
                        request.POST.get("payment_method"),
                        request.POST.get("payment_reference"),
                    )
                    messages.success(
                        request,
                        f"Payment reference recorded for invoice #{invoice.pk}. Finance must independently verify receipt; the campaign is still inactive.",
                    )
                elif action_name == "pause":
                    result = pause_campaign(campaign, request.user)
                    messages.success(request, f"{result.name} has been paused.")
                else:
                    raise ValidationError("Unknown campaign action.")
            except (PermissionDenied, ValidationError) as exc:
                detail = "You are not authorised to perform this campaign action." if isinstance(exc, PermissionDenied) else "; ".join(exc.messages)
                messages.error(request, detail)
            return redirect("advertiser_campaign_center")

    campaigns = AdCampaign.objects.filter(
        advertiser=request.user,
    ).select_related("advertiser").prefetch_related("invoice", "banners", "video_ads", "product_promotions").order_by("-created_at")
    totals = campaigns.aggregate(
        total_budget=Sum("budget"),
        impressions=Sum("impressions"),
        clicks=Sum("clicks"),
    )
    impressions = totals["impressions"] or 0
    clicks = totals["clicks"] or 0
    summary = {
        "campaign_count": campaigns.count(),
        "active_count": campaigns.filter(status="active").count(),
        "review_count": campaigns.filter(status="pending_review").count(),
        "total_budget": totals["total_budget"] or 0,
        "impressions": impressions,
        "clicks": clicks,
        "ctr": round(clicks / impressions * 100, 2) if impressions else 0,
    }
    return render(
        request,
        "advertising/advertiser_center.html",
        {
            "form": form, "banner_form": banner_form, "promotion_form": promotion_form, "video_form": video_form,
            "campaigns": campaigns, "editing_campaign": editing_campaign,
            "summary": summary,
        },
    )


@require_GET
def public_advertising_media(request, creative_type, creative_id, slot):
    """Stream only media attached to an active, paid and fully released creative."""
    from .general_media_delivery import (
        AdvertisingMediaDeliveryError, AdvertisingMediaRangeNotSatisfiable,
        open_public_advertising_media,
    )

    try:
        asset, body, byte_range = open_public_advertising_media(
            creative_type, creative_id, slot,
            range_header=request.headers.get("Range"),
        )
    except AdvertisingMediaRangeNotSatisfiable as exc:
        response = HttpResponse(
            "Requested byte range is not satisfiable.",
            status=416, content_type="text/plain",
        )
        response["Content-Range"] = f"bytes */{exc.size}"
        response["Cache-Control"] = "private, no-store, max-age=0"
        response["X-Content-Type-Options"] = "nosniff"
        return response
    except AdvertisingMediaDeliveryError:
        return HttpResponse("Media not found.", status=404, content_type="text/plain")

    def chunks():
        try:
            while True:
                chunk = body.read(64 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            close = getattr(body, "close", None)
            if close:
                close()

    response = StreamingHttpResponse(
        chunks(), content_type=asset.content_type,
        status=206 if byte_range else 200,
    )
    if byte_range:
        start, end = byte_range
        response["Content-Range"] = f"bytes {start}-{end}/{asset.file_size_bytes}"
        response["Accept-Ranges"] = "bytes"
        response["Content-Length"] = str(end - start + 1)
    else:
        response["Accept-Ranges"] = "bytes" if slot == "video_file" else "none"
        response["Content-Length"] = str(asset.file_size_bytes)
    response["Content-Disposition"] = "inline"
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    response["Content-Security-Policy"] = "sandbox"
    return response

@login_required
@user_passes_test(lambda user: has_division_access(user, "advertising", "supervisor"))
@require_GET
def advertising_media_access_audit(request):
    """Staff-only, privacy-minimised view of public advertising media deliveries."""
    from integrations.models import GeneralMediaPublicAccessEvent

    events = GeneralMediaPublicAccessEvent.objects.select_related("asset").all()
    creative_type = request.GET.get("creative_type", "").strip().lower()
    slot = request.GET.get("slot", "").strip().lower()
    if creative_type in {"banner", "videoad", "sponsorship"}:
        events = events.filter(creative_type=creative_type)
    else:
        creative_type = ""
    if slot in {"image", "video_file", "thumbnail", "logo"}:
        events = events.filter(slot=slot)
    else:
        slot = ""
    total_count = GeneralMediaPublicAccessEvent.objects.count()
    filtered_count = events.count()
    rows = events.order_by("-delivered_at", "-pk")[:100]
    return render(
        request,
        "advertising/media_access_audit.html",
        {
            "events": rows,
            "total_count": total_count,
            "filtered_count": filtered_count,
            "creative_type": creative_type,
            "slot": slot,
        },
    )

