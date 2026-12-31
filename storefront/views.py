from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.contrib import messages
from django.utils.text import slugify
from django.utils import timezone
from datetime import timedelta
import uuid
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum, Q, Prefetch, Max
from django.shortcuts import get_object_or_404, redirect, render
import csv
from django.http import FileResponse, HttpResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from group_finance.models import BusinessDivision, IncomeRecord, Expense, AssetEvent, Budget
from orders.models import Order
from reviews.models import Review
from catalog.models import Category, Product, ProductImage
from sellers.models import SellerProfile
from commissions.models import CommissionEntry, RefundAdjustment
from notifications.models import NewsAnnouncement, Notification
from messaging.models import Message
from shipping.models import DeliveryPartner, DeliveryPartnerApplication
from commissions.finance import seller_wallet_balances
from .forms import SellerProductForm


# ============================================================
# ENOCK SHOPPING CENTER - STOREFRONT VIEWS
# ============================================================

@ensure_csrf_cookie
def home(request):
    """
    Modern homepage for Enock Shopping Center.

    Kept intentionally lightweight so the homepage can render
    even when the database has no products yet.
    """

    context = {
        "site_name": "Enock Shopping Center",
        "site_tagline": "Shop. Sell. Discover.",
        "currency": "UGX",

        "categories": [
            {
                "name": "Phones & Electronics",
                "url": "/marketplace/",
                "icon": "fa-mobile-screen-button",
            },
            {
                "name": "Solar Products",
                "url": "/marketplace/",
                "icon": "fa-solar-panel",
            },
            {
                "name": "Vehicles & Bikes",
                "url": "/marketplace/",
                "icon": "fa-motorcycle",
            },
            {
                "name": "Fashion",
                "url": "/marketplace/",
                "icon": "fa-shirt",
            },
            {
                "name": "Home & Living",
                "url": "/marketplace/",
                "icon": "fa-house",
            },
            {
                "name": "Agriculture & Animals",
                "url": "/marketplace/",
                "icon": "fa-leaf",
            },
        ],

        "features": [
            {
                "title": "Shop Online",
                "description": "Discover products from sellers across Uganda.",
                "icon": "fa-cart-shopping",
            },
            {
                "title": "Sell With Us",
                "description": "Create your seller profile and reach more customers.",
                "icon": "fa-store",
            },
            {
                "title": "Secure Payments",
                "description": "Convenient payment options for your purchases.",
                "icon": "fa-shield-halved",
            },
            {
                "title": "Fast Delivery",
                "description": "Get your purchases delivered to your location.",
                "icon": "fa-truck-fast",
            },
        ],

        "quick_links": [
            {
                "name": "Marketplace",
                "url": "/marketplace/",
            },
            {
                "name": "Sellers",
                "url": "/sellers/",
            },
            {
                "name": "Cart",
                "url": "/cart/",
            },
            {
                "name": "Wishlist",
                "url": "/wishlist/",
            },
        ],
    }

    products = Product.objects.filter(
        status=Product.Status.ACTIVE
    ).select_related("category", "seller").order_by(
        "-is_featured", "-created_at", "-pk"
    )
    search_query = request.GET.get("q", "").strip()
    category_slug = request.GET.get("category", "").strip()
    if search_query:
        products = products.filter(
            Q(name__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(category__name__icontains=search_query)
            | Q(seller__store_name__icontains=search_query)
        )
    if category_slug:
        products = products.filter(category__slug=category_slug)
    context.update({
        "featured_products": products[:24],
        "search_query": search_query,
        "selected_category": category_slug,
        "active_categories": Category.objects.filter(
            is_active=True
        ).order_by("name"),
    })

    return render(
        request,
        "storefront/home.html",
        context,
    )



@ensure_csrf_cookie
def seller_directory(request):
    """Public directory of verified seller storefronts."""
    sellers = SellerProfile.objects.filter(
        status=SellerProfile.Status.VERIFIED
    ).order_by("store_name")
    query = request.GET.get("q", "").strip()
    if query:
        sellers = sellers.filter(
            Q(store_name__icontains=query) | Q(description__icontains=query)
        )
    return render(request, "storefront/seller_directory.html", {
        "site_name": "Discover Enock Shopping Sellers",
        "sellers": sellers,
        "search_query": query,
    })


@ensure_csrf_cookie
def seller_storefront(request, store_slug):
    """Public storefront for a verified seller; only active products appear."""
    seller = get_object_or_404(
        SellerProfile.objects.filter(status=SellerProfile.Status.VERIFIED),
        store_slug=store_slug,
    )
    products = Product.objects.filter(
        seller=seller, status=Product.Status.ACTIVE
    ).select_related("category").prefetch_related(
        Prefetch(
            "images",
            queryset=ProductImage.objects.filter(is_primary=True).only("id", "product_id"),
            to_attr="released_primary_images",
        )
    )

    query = request.GET.get("q", "").strip()[:100]
    category_slug = request.GET.get("category", "").strip()[:140]
    sort = request.GET.get("sort", "newest")
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category_slug:
        products = products.filter(category__slug=category_slug, category__is_active=True)

    sort_options = {
        "newest": ("-created_at", "-pk"),
        "price_asc": ("price", "pk"),
        "price_desc": ("-price", "-pk"),
        "name": ("name", "pk"),
    }
    products = products.order_by(*sort_options.get(sort, sort_options["newest"]))
    categories = Category.objects.filter(
        is_active=True, products__seller=seller,
        products__status=Product.Status.ACTIVE,
    ).distinct().order_by("name")
    paginator = Paginator(products, 12)
    try:
        product_page = paginator.page(request.GET.get("page", 1))
    except (PageNotAnInteger, EmptyPage):
        product_page = paginator.page(1)

    return render(request, "storefront/seller_storefront.html", {
        "site_name": seller.store_name,
        "seller": seller,
        "products": product_page.object_list,
        "product_page": product_page,
        "categories": categories,
        "search_query": query,
        "selected_category": category_slug,
        "selected_sort": sort if sort in sort_options else "newest",
        "total_products": paginator.count,
    })



@login_required
@ensure_csrf_cookie
def seller_product_management(request):
    """Private product inventory and listing workflow for a verified seller."""
    try:
        seller = request.user.seller_profile
    except SellerProfile.DoesNotExist:
        raise PermissionDenied("A seller profile is required to manage products.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise PermissionDenied("Only verified sellers can manage marketplace listings.")

    products = Product.objects.filter(seller=seller).select_related(
        "category"
    ).order_by("-updated_at", "-pk")
    return render(request, "storefront/seller_products.html", {
        "site_name": "Manage seller products",
        "seller": seller,
        "products": products,
        "active_product_count": products.filter(status=Product.Status.ACTIVE).count(),
        "pending_product_count": products.filter(status=Product.Status.PENDING).count(),
        "rejected_product_count": products.filter(status=Product.Status.REJECTED).count(),
    })


@login_required
@ensure_csrf_cookie
def seller_product_create(request):
    """Create a seller-owned listing, initially held for staff review."""
    try:
        seller = request.user.seller_profile
    except SellerProfile.DoesNotExist:
        raise PermissionDenied("A seller profile is required to list products.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise PermissionDenied("Only verified sellers can list products.")

    form = SellerProductForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        product = form.save(commit=False)
        product.seller = seller
        product.currency = seller.default_currency
        product.sku = f"ETG-{uuid.uuid4().hex[:16].upper()}"
        product.slug = f"{slugify(product.name)[:200]}-{uuid.uuid4().hex[:8]}"
        product.commission_rate = seller.commission_rate
        product.status = Product.Status.PENDING
        product.save()
        messages.success(request, "Product submitted for review. It will appear after approval.")
        return redirect("storefront:seller_products")
    return render(request, "storefront/seller_product_form.html", {
        "site_name": "Add product",
        "form": form,
        "form_title": "Add a product",
    })


@login_required
@ensure_csrf_cookie
def seller_product_edit(request, product_id):
    """Edit only the signed-in seller's product; changes require re-review."""
    try:
        seller = request.user.seller_profile
    except SellerProfile.DoesNotExist:
        raise PermissionDenied("A seller profile is required to edit products.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise PermissionDenied("Only verified sellers can edit listings.")

    product = get_object_or_404(Product, pk=product_id, seller=seller)
    form = SellerProductForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        product = form.save(commit=False)
        product.currency = seller.default_currency
        product.commission_rate = seller.commission_rate
        product.status = Product.Status.PENDING
        product.save()
        messages.success(request, "Changes saved and submitted for review.")
        return redirect("storefront:seller_products")
    return render(request, "storefront/seller_product_form.html", {
        "site_name": "Edit product",
        "form": form,
        "form_title": "Edit product",
        "product": product,
    })


@login_required
@ensure_csrf_cookie
def seller_order_management(request):
    """Show only the signed-in verified seller's own order lines."""
    from orders.models import OrderItem
    from shipping.models import SellerItemFulfilment

    try:
        seller = request.user.seller_profile
    except SellerProfile.DoesNotExist:
        raise PermissionDenied("A seller profile is required to view orders.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise PermissionDenied("Only verified sellers can view seller orders.")

    seller_items = OrderItem.objects.filter(
        product__seller=seller
    ).select_related("product", "order")
    orders = Order.objects.filter(
        items__product__seller=seller
    ).distinct().prefetch_related(
        Prefetch("items", queryset=seller_items)
    ).order_by("-created_at", "-pk")

    order_ids = [order.pk for order in orders]
    fulfilments = SellerItemFulfilment.objects.filter(
        seller=seller, order_item__order_id__in=order_ids
    ).values("order_item_id", "status")
    fulfilment_by_item = {row["order_item_id"]: row["status"] for row in fulfilments}

    order_rows = []
    for order in orders:
        own_items = list(order.items.all())
        item_rows = []
        seller_subtotal = 0
        for item in own_items:
            line_total = item.unit_price * item.quantity
            seller_subtotal += line_total
            item_rows.append({
                "name": item.product_name,
                "quantity": item.quantity,
                "line_total": line_total,
                "fulfilment_status": fulfilment_by_item.get(item.pk, "pending"),
            })
        order_rows.append({
            "id": order.pk,
            "created_at": order.created_at,
            "status": order.get_status_display(),
            "status_code": order.status,
            "payment_method": order.get_payment_method_display() if hasattr(order, "get_payment_method_display") else order.payment_method,
            "currency": order.currency,
            "seller_subtotal": seller_subtotal,
            "items": item_rows,
        })

    return render(request, "storefront/seller_orders.html", {
        "site_name": "Seller orders",
        "seller": seller,
        "orders": order_rows,
        "total_order_count": len(order_rows),
        "pending_order_count": sum(row["status_code"] == Order.Status.PENDING for row in order_rows),
        "processing_order_count": sum(row["status_code"] == Order.Status.PROCESSING for row in order_rows),
        "completed_order_count": sum(row["status_code"] == Order.Status.DELIVERED for row in order_rows),
    })



@login_required
@ensure_csrf_cookie
@login_required
@ensure_csrf_cookie
def seller_account_status(request):
    """Private seller application, verification and appeal history."""
    from sellers.models import SellerAppeal, SellerAppealEvent, SellerVerificationEvent

    try:
        seller = request.user.seller_profile
    except SellerProfile.DoesNotExist:
        raise PermissionDenied("A seller profile is required to view seller application status.")

    if request.method == "POST":
        if request.POST.get("action") == "upload_evidence":
            from sellers.evidence_upload import store_seller_case_evidence
            appeal = get_object_or_404(
                seller.appeals.filter(status__in=[
                    SellerAppeal.Status.SUBMITTED, SellerAppeal.Status.IN_REVIEW,
                ]),
                pk=request.POST.get("appeal_id"),
            )
            try:
                store_seller_case_evidence(
                    request.FILES.get("evidence_file"),
                    seller=seller,
                    appeal=appeal,
                    actor=request.user,
                    evidence_type=request.POST.get("evidence_type", ""),
                    description=request.POST.get("description", ""),
                )
            except (ValidationError, PermissionDenied, ValueError) as exc:
                messages.error(request, str(exc))
            except Exception:
                messages.error(request, "The evidence upload could not be accepted. Private storage may be disabled or unavailable.")
            else:
                messages.success(request, "Your evidence was placed in private quarantine. It will become available to authorised reviewers only after a clean malware scan.")
            return redirect("storefront:seller_account_status")

        if seller.status != SellerProfile.Status.SUSPENDED:
            messages.error(request, "An appeal can only be submitted for a suspended seller account.")
            return redirect("storefront:seller_account_status")
        reason = request.POST.get("reason", "")
        evidence_reference = request.POST.get("evidence_reference", "")
        if not reason.strip() or len(reason) > 1500 or len(evidence_reference) > 180:
            messages.error(request, "Enter an appeal reason of up to 1,500 characters and a valid evidence reference.")
            return redirect("storefront:seller_account_status")
        try:
            with transaction.atomic():
                appeal = SellerAppeal.objects.create(
                    seller=seller,
                    submitted_by=request.user,
                    reason=reason.strip(),
                    evidence_reference=evidence_reference.strip(),
                )
                SellerAppealEvent.objects.create(
                    appeal=appeal,
                    actor=request.user,
                    previous_status="",
                    new_status=appeal.status,
                    note="Seller submitted an appeal through Seller Centre.",
                )
        except IntegrityError:
            messages.error(request, "You already have an open appeal. Please follow its progress below.")
        else:
            messages.success(request, "Your appeal was submitted and recorded for review.")
        return redirect("storefront:seller_account_status")

    appeals = seller.appeals.all().prefetch_related("events", "evidence_files__asset")
    open_appeal = appeals.filter(status__in=[
        SellerAppeal.Status.SUBMITTED, SellerAppeal.Status.IN_REVIEW,
    ]).exists()
    return render(request, "storefront/seller_account_status.html", {
        "site_name": "Seller application status",
        "seller": seller,
        "verification_events": seller.verification_events.all(),
        "appeals": appeals,
        "open_appeal": open_appeal,
        "seller_evidence_upload_enabled": bool(
            settings.ETG_MEDIA_STORAGE_ENABLED and settings.ETG_MEDIA_SCAN_ENABLED
        ),
        "account_notifications": Notification.objects.filter(
            user=request.user, notification_type="account"
        ).order_by("-created_at")[:20],
    })


@login_required
@require_GET
def seller_case_evidence_download(request, evidence_id):
    """Authenticated, scan-gated evidence download for seller, assigned reviewer or Group Owner."""
    from sellers.evidence import open_seller_case_evidence, SellerCaseEvidenceError

    try:
        evidence, body = open_seller_case_evidence(evidence_id, actor=request.user)
    except PermissionDenied:
        raise
    except SellerCaseEvidenceError:
        raise PermissionDenied("This evidence is unavailable or has not passed the malware scan.")
    response = FileResponse(
        body,
        as_attachment=True,
        filename=f"seller-evidence-{evidence.pk}.bin",
        content_type="application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    return response


def _inventory_snapshot_response(products, filename):
    """Export system-recorded available stock, not a physical stock count."""
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow([
        "Product ID", "Product", "SKU", "Seller", "Product status",
        "Available stock (system)", "Low-stock threshold", "Low stock",
        "Pending adjustment requests", "Latest recorded stock movement",
    ])
    rows = products.select_related("seller").annotate(
        pending_adjustment_count=Count(
            "inventory_adjustment_requests",
            filter=Q(inventory_adjustment_requests__status="pending"),
            distinct=True,
        ),
        latest_stock_movement=Max("stock_movements__created_at"),
    ).order_by("seller_id", "name", "pk")
    def safe_cell(value):
        value = "" if value is None else str(value)
        if value.startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + value
        return value
    for product in rows:
        seller_name = product.seller.store_name if product.seller_id else "Enock Shopping"
        writer.writerow([
            product.pk,
            safe_cell(product.name),
            safe_cell(product.sku),
            safe_cell(seller_name),
            product.status,
            product.stock_quantity,
            product.low_stock_threshold,
            "YES" if product.stock_quantity <= product.low_stock_threshold else "NO",
            product.pending_adjustment_count,
            product.latest_stock_movement.isoformat() if product.latest_stock_movement else "",
        ])
    return response


@login_required
def seller_inventory_snapshot_csv(request):
    try:
        seller = request.user.seller_profile
    except (AttributeError, SellerProfile.DoesNotExist):
        raise PermissionDenied("A seller profile is required.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise PermissionDenied("Only verified sellers can export inventory.")
    products = Product.objects.filter(seller=seller)
    return _inventory_snapshot_response(products, "my-enock-shopping-inventory.csv")


@staff_member_required(login_url="/etg/login/")
def shopping_inventory_snapshot_csv(request):
    from users.access_control import has_division_access
    if not has_division_access(request.user, "shopping", "supervisor"):
        raise PermissionDenied("Shopping supervisor access is required.")
    return _inventory_snapshot_response(
        Product.objects.all(), "etg-shopping-inventory-snapshot.csv"
    )


@login_required
def seller_dashboard(request):
    """Seller-only overview backed by this seller's verified commerce ledgers."""
    from django.db.models import Count, F, Sum
    from sellers.models import SellerPayout

    try:
        seller = request.user.seller_profile
    except SellerProfile.DoesNotExist:
        raise PermissionDenied("A seller profile is required to access the seller centre.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise PermissionDenied("Only verified sellers can access the seller centre.")

    products = Product.objects.filter(seller=seller)
    seller_orders = Order.objects.filter(items__product__seller=seller).distinct()
    entries = CommissionEntry.objects.filter(seller=seller)
    entry_rows = entries.values("currency").annotate(
        order_count=Count("order_item", distinct=True),
        gross=Sum("gross_amount"),
        commission=Sum("commission_amount"),
        seller_net=Sum("seller_net_amount"),
    ).order_by("currency")
    refund_rows = RefundAdjustment.objects.filter(
        commission_entry__seller=seller
    ).values("currency").annotate(
        refunded_gross=Sum("refunded_gross_amount"),
        seller_net_reversed=Sum("seller_net_reversal_amount"),
    )
    payout_rows = SellerPayout.objects.filter(seller=seller).values(
        "currency", "status"
    ).annotate(total=Sum("amount"), count=Count("id")).order_by("currency", "status")

    refunds_by_currency = {row["currency"]: row for row in refund_rows}
    performance_rows = []
    for row in entry_rows:
        refund = refunds_by_currency.get(row["currency"], {})
        performance_rows.append({
            "currency": row["currency"],
            "order_count": row["order_count"],
            "gross": row["gross"] or 0,
            "commission": row["commission"] or 0,
            "seller_net": (row["seller_net"] or 0) - (refund.get("seller_net_reversed") or 0),
            "refunded_gross": refund.get("refunded_gross") or 0,
        })

    return render(request, "storefront/seller_dashboard.html", {
        "site_name": "Seller centre",
        "seller": seller,
        "product_count": products.count(),
        "active_product_count": products.filter(status=Product.Status.ACTIVE).count(),
        "pending_product_count": products.filter(status=Product.Status.PENDING).count(),
        "inventory_products": products.order_by("name")[:50],
        "inventory_product_total": products.count(),
        "low_stock_count": products.filter(stock_quantity__lte=F("low_stock_threshold")).count(),
        "order_count": seller_orders.count(),
        "pending_order_count": seller_orders.filter(status=Order.Status.PENDING).count(),
        "performance_rows": performance_rows,
        "payout_rows": payout_rows,
        "wallet_balances": seller_wallet_balances(seller),
        "commission_pending_count": entries.filter(status=CommissionEntry.Status.PENDING).count(),
        "commission_approved_count": entries.filter(status=CommissionEntry.Status.APPROVED).count(),
    })

def page(request, template, **route_kwargs):
    """
    Generic storefront page renderer.

    Used by simple pages such as marketplace, cart,
    wishlist, account, checkout and seller center.
    """

    context = {
        "site_name": "Enock Shopping Center",
        "currency": "UGX",
    }

    # Some generic pages, including order details, carry a path identifier.
    # Preserve it in context while keeping the shared renderer compatible.
    if "order_id" in route_kwargs:
        context["order_id"] = route_kwargs["order_id"]

    return render(
        request,
        template,
        context,
    )



@staff_member_required(login_url="/etg/login/")
@ensure_csrf_cookie
def etg_dashboard(request):
    from users.access_control import has_division_access
    from sellers.case_reviews import has_explicit_shopping_supervisor_scope

    """
    ETG group landing dashboard with real, permission-scoped marketplace metrics.
    """
    from ai_assistant.models import AIProviderConfig
    from ai_assistant.services import has_current_ai_data_consent, provider_readiness

    ai_provider_ready, ai_provider_status = provider_readiness(
        AIProviderConfig.objects.order_by("-updated_at").first()
    )
    ai_consent_granted = (
        has_current_ai_data_consent(request.user) if request.user.is_authenticated else False
    )
    from integrations.models import IntegrationProvider
    # Public dashboard cards expose provider names and coarse connection state only.
    # Secret references, configuration notes and credentials remain staff-only.
    dashboard_integrations = list(
        IntegrationProvider.objects.filter(is_listed=True)
        .order_by("category", "name")
        .values(
            "name", "category",
            "connection__status", "connection__health_status",
        )[:18]
    )
    for provider in dashboard_integrations:
        provider["category_label"] = dict(IntegrationProvider.Category.choices).get(
            provider["category"], "Other"
        )

    integration_counts = IntegrationProvider.objects.filter(is_listed=True).values(
        "category"
    ).annotate(
        total=Count("pk"),
        connected=Count("connection", filter=Q(connection__status="connected")),
        needs_attention=Count("connection", filter=Q(connection__status="error")),
        pending=Count("connection", filter=Q(connection__status__in=("planned", "available", "credentials_pending"))),
        disconnected=Count("connection", filter=Q(connection__status="disconnected")),
    )
    integration_counts_by_category = {row["category"]: row for row in integration_counts}
    integration_category_summaries = [
        {
            "category": value,
            "label": label,
            "total": integration_counts_by_category.get(value, {}).get("total", 0),
            "connected": integration_counts_by_category.get(value, {}).get("connected", 0),
            "needs_attention": integration_counts_by_category.get(value, {}).get("needs_attention", 0),
            "pending": integration_counts_by_category.get(value, {}).get("pending", 0),
            "disconnected": integration_counts_by_category.get(value, {}).get("disconnected", 0),
        }
        for value, label in IntegrationProvider.Category.choices
    ]
    today = timezone.localdate()
    month_start = today.replace(day=1)
    previous_month_end = month_start - timedelta(days=1)
    previous_month_start = previous_month_end.replace(day=1)
    can_view_group_financials = bool(
        request.user.is_authenticated
        and request.user.is_staff
        and (
            request.user.is_superuser
            or has_division_access(request.user, "finance", "viewer")
        )
    )
    paid_orders = Order.objects.filter(status=Order.Status.PAID)
    # Financial sales and customer-growth aggregates are calculated only for
    # Finance-authorised staff. Hiding template output alone is insufficient:
    # restricted values should not be placed in an unscoped response context.
    paid_sales_rows = []
    paid_order_customers = 0
    current_month_customers = 0
    customer_growth_percent = None
    if can_view_group_financials:
        # Calculate all currency sales periods in one grouped query instead of
        # issuing separate full-table aggregates for lifetime/current/previous month.
        paid_sales_rows = list(
            paid_orders.values("currency").annotate(
                paid_total=Sum("total"),
                current_month_total=Sum(
                    "total",
                    filter=Q(created_at__date__gte=month_start, created_at__date__lte=today),
                ),
                previous_month_total=Sum(
                    "total",
                    filter=Q(
                        created_at__date__gte=previous_month_start,
                        created_at__date__lte=previous_month_end,
                    ),
                ),
            ).order_by("currency")
        )
        for row in paid_sales_rows:
            row["total"] = row.pop("paid_total")
            current_total = row.pop("current_month_total") or 0
            previous_total = row.pop("previous_month_total") or 0
            row["month_growth_percent"] = (
                round(float((current_total - previous_total) / previous_total * 100), 1)
                if previous_total else None
            )

        customer_counts = paid_orders.aggregate(
            all_customers=Count("user_id", distinct=True),
            current_month_customers=Count(
                "user_id",
                distinct=True,
                filter=Q(created_at__date__gte=month_start, created_at__date__lte=today),
            ),
            previous_month_customers=Count(
                "user_id",
                distinct=True,
                filter=Q(
                    created_at__date__gte=previous_month_start,
                    created_at__date__lte=previous_month_end,
                ),
            ),
        )
        paid_order_customers = customer_counts["all_customers"]
        current_month_customers = customer_counts["current_month_customers"]
        previous_month_customers = customer_counts["previous_month_customers"]
        customer_growth_percent = (
            round((current_month_customers - previous_month_customers) / previous_month_customers * 100, 1)
            if previous_month_customers else None
        )

    user_notifications = (
        Notification.objects.filter(user=request.user)
        if request.user.is_authenticated else Notification.objects.none()
    )
    unread_notification_count = user_notifications.filter(is_read=False).count()
    unread_message_count = (
        Message.objects.filter(
            Q(conversation__buyer=request.user) | Q(conversation__seller__user=request.user),
            read_at__isnull=True,
        ).exclude(sender=request.user).count()
        if request.user.is_authenticated else 0
    )
    latest_notifications = user_notifications.order_by("-created_at")[:5]
    latest_news = NewsAnnouncement.objects.filter(
        is_published=True, published_at__isnull=False, published_at__lte=timezone.now()
    ).order_by("-published_at", "-pk")[:3]

    # Seller commission snapshots are shown only to their owning verified seller.
    # Refund reversals remain separate and payout is never inferred from eligibility.
    commission_rows = []
    refund_rows = []
    seller_profile = None
    if request.user.is_authenticated:
        seller_profile = SellerProfile.objects.filter(
            user=request.user, status=SellerProfile.Status.VERIFIED
        ).first()
    if seller_profile:
        commission_rows = list(
            CommissionEntry.objects.filter(seller=seller_profile)
            .values("currency", "status")
            .annotate(
                entry_count=Count("id"),
                gross_total=Sum("gross_amount"),
                commission_total=Sum("commission_amount"),
                seller_net_total=Sum("seller_net_amount"),
            ).order_by("currency", "status")
        )
        refund_rows = list(
            RefundAdjustment.objects.filter(commission_entry__seller=seller_profile)
            .values("currency")
            .annotate(
                refund_count=Count("id"),
                commission_reversal_total=Sum("commission_reversal_amount"),
                seller_net_reversal_total=Sum("seller_net_reversal_amount"),
            ).order_by("currency")
        )

    can_view_customer_care = bool(
        request.user.is_authenticated
        and request.user.is_staff
        and has_division_access(request.user, "customer-care", "staff")
    )
    customer_care_metrics = None
    if can_view_customer_care:
        from django.db.models import Exists, OuterRef
        from support.models import SupportTicket, TicketReply
        from support.sla import ticket_response_sla
        active_support_statuses = (
            SupportTicket.Status.OPEN,
            SupportTicket.Status.IN_PROGRESS,
            SupportTicket.Status.WAITING_CUSTOMER,
        )
        active_support_tickets = SupportTicket.objects.filter(status__in=active_support_statuses)
        staff_replies = TicketReply.objects.filter(
            ticket_id=OuterRef("pk"), author__is_staff=True,
        )
        unanswered_support_tickets = active_support_tickets.annotate(
            has_staff_response=Exists(staff_replies),
        ).filter(has_staff_response=False)
        support_now = timezone.now()
        customer_care_metrics = {
            "open_tickets": active_support_tickets.count(),
            "unassigned_tickets": active_support_tickets.filter(assigned_to__isnull=True).count(),
            "urgent_tickets": active_support_tickets.filter(priority=SupportTicket.Priority.URGENT).count(),
            "overdue_response_tickets": sum(
                1 for ticket in unanswered_support_tickets.only(
                    "created_at", "priority", "status"
                ) if ticket_response_sla(ticket, support_now)["overdue"]
            ),
        }

    finance_metrics = None
    if can_view_group_financials:
        from orders.models import RefundRequest
        from group_finance.models import DisbursementInstruction
        finance_metrics = {
            "pending_refunds": RefundRequest.objects.filter(
                status=RefundRequest.Status.PENDING
            ).count(),
            "awaiting_disbursement_approval": DisbursementInstruction.objects.filter(
                status=DisbursementInstruction.Status.AWAITING_APPROVAL
            ).count(),
            "unknown_disbursements": DisbursementInstruction.objects.filter(
                status=DisbursementInstruction.Status.UNKNOWN
            ).count(),
        }

    can_view_advertising = bool(
        request.user.is_authenticated
        and request.user.is_staff
        and has_division_access(request.user, "advertising", "viewer")
    )
    can_view_logistics = bool(
        request.user.is_authenticated
        and request.user.is_staff
        and has_division_access(request.user, "logistics", "viewer")
    )
    can_view_cybersecurity = bool(
        request.user.is_authenticated
        and request.user.is_staff
        and has_division_access(request.user, "cybersecurity", "viewer")
    )
    logistics_metrics = None
    if can_view_logistics:
        from shipping.models import Shipment, ShipmentEvent
        active_shipment_statuses = (
            Shipment.Status.PENDING,
            Shipment.Status.PROCESSING,
            Shipment.Status.PICKED_UP,
            Shipment.Status.IN_TRANSIT,
            Shipment.Status.OUT_FOR_DELIVERY,
        )
        logistics_metrics = {
            "active_shipments": Shipment.objects.filter(
                status__in=active_shipment_statuses
            ).count(),
            "delivery_exceptions": ShipmentEvent.objects.filter(
                event_type__in=(
                    ShipmentEvent.EventType.EXCEPTION,
                    ShipmentEvent.EventType.LOST,
                )
            ).values("shipment_id").distinct().count(),
        }

    return render(
        request,
        "storefront/etg_dashboard.html",
        {
            "site_name": "ELEVATE TECHNOLOGIES GROUP",
            "can_view_health_centre": request.user.is_authenticated and (
                request.user.is_superuser
                or has_division_access(request.user, "infrastructure", "supervisor")
                or has_division_access(request.user, "business-os", "owner")
            ),
            "can_review_seller_cases": request.user.is_authenticated and (
                not request.user.is_superuser
                and has_explicit_shopping_supervisor_scope(request.user)
            ),
            "currency": "UGX",
            "can_view_group_financials": can_view_group_financials,
            "finance_metrics": finance_metrics,
            "can_view_logistics": can_view_logistics,
            "can_view_cybersecurity": can_view_cybersecurity,
            "can_view_advertising": can_view_advertising,
            "logistics_metrics": logistics_metrics,
            "can_view_customer_care": can_view_customer_care,
            "customer_care_metrics": customer_care_metrics,
            "dashboard_integrations": dashboard_integrations,
            "paid_sales_rows": paid_sales_rows,
            "paid_order_customers": paid_order_customers,
            "current_month_customers": current_month_customers,
            "customer_growth_percent": customer_growth_percent,
            "active_partner_count": DeliveryPartner.objects.filter(active=True).count(),
            "dashboard_local_time": timezone.localtime(),
            "verified_seller_count": SellerProfile.objects.filter(
                status=SellerProfile.Status.VERIFIED
            ).count(),
            "active_product_count": Product.objects.filter(
                status=Product.Status.ACTIVE
            ).count(),
            "total_order_count": Order.objects.count(),
            "paid_order_count": paid_orders.count(),
            "unread_notification_count": unread_notification_count,
            "unread_message_count": unread_message_count,
            "latest_notifications": latest_notifications,
            "latest_news": latest_news,
            "commission_rows": commission_rows,
            "refund_rows": refund_rows,
            "commission_seller_profile": seller_profile,
            "seller_wallet_balances": seller_wallet_balances(seller_profile) if seller_profile else [],
            "ai_provider_ready": ai_provider_ready,
            "ai_provider_status": ai_provider_status,
            "ai_consent_granted": ai_consent_granted,
            "integration_category_summaries": integration_category_summaries,
        },
    )


@ensure_csrf_cookie
def news_feed(request):
    """Public ETG editorial feed; unpublished or future-dated items stay private."""
    announcements = NewsAnnouncement.objects.filter(
        is_published=True, published_at__isnull=False, published_at__lte=timezone.now()
    ).order_by("-published_at", "-pk")
    return render(request, "storefront/news_feed.html", {
        "site_name": "ETG News & Updates",
        "announcements": announcements,
    })


@ensure_csrf_cookie
def global_search(request):
    """Search public ETG marketplace, verified sellers and active division directory."""
    query = request.GET.get("q", "").strip()[:100]
    products = Product.objects.none()
    sellers = SellerProfile.objects.none()
    divisions = BusinessDivision.objects.none()
    if len(query) >= 2:
        products = Product.objects.filter(
            status=Product.Status.ACTIVE
        ).filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(category__name__icontains=query)
            | Q(seller__store_name__icontains=query)
        ).select_related("category", "seller")[:12]
        sellers = SellerProfile.objects.filter(
            status=SellerProfile.Status.VERIFIED
        ).filter(
            Q(store_name__icontains=query) | Q(description__icontains=query)
        )[:8]
        divisions = BusinessDivision.objects.filter(
            is_active=True
        ).filter(
            Q(name__icontains=query) | Q(description__icontains=query) | Q(code__icontains=query)
        )[:8]
    return render(request, "storefront/global_search.html", {
        "site_name": "ETG Global Search",
        "search_query": query,
        "products": products,
        "sellers": sellers,
        "divisions": divisions,
        "has_searched": len(query) >= 2,
    })


def etg_service_hub(request):
    """Public catalogue of ETG products with honest availability and access states."""
    from .etg_products import products_for_user

    products = products_for_user(request.user)
    return render(request, "storefront/etg_service_hub.html", {
        "products": products,
        "available_count": sum(1 for item in products if item["href"]),
        "planned_count": sum(1 for item in products if item["status"] == "planned"),
    })


@login_required
def etg_integration_registry(request):
    """Group Owner-only view of registered product capabilities and readiness."""
    if not request.user.is_superuser:
        raise PermissionDenied("Only the Group Owner can view the integration registry.")

    from integrations.product_registry import product_integration_registry
    from users.models import ETGProductOwnerAppointment

    active_appointments = {
        item.product_slug: item
        for item in ETGProductOwnerAppointment.objects.filter(
            is_active=True
        ).select_related("owner")
    }
    products = product_integration_registry()
    for product in products:
        appointment = active_appointments.get(product["slug"])
        product["owner"] = (
            appointment.owner.get_full_name() or appointment.owner.username
            if appointment else "Not yet appointed"
        )
        product["capability_count"] = len(product["capabilities"])
    return render(request, "storefront/etg_integration_registry.html", {
        "products": products,
        "registered_capability_count": sum(p["capability_count"] for p in products),
        "integrated_product_count": sum(bool(p["capabilities"]) for p in products),
    })


def etg_product_governance(request):
    """Group Owner control for product accountability and appointments."""
    if not request.user.is_superuser:
        raise PermissionDenied("Only the Group Owner can access product governance.")
    from .etg_products import governance_register
    from users.models import User, ETGProductOwnerAppointment
    from users.etg_access_services import appoint_product_owner, revoke_product_owner
    from django.core.exceptions import ValidationError

    if request.method == "POST":
        action = request.POST.get("action", "")
        slug = request.POST.get("product_slug", "")
        try:
            if action == "appoint":
                appointment, changed = appoint_product_owner(
                    actor=request.user,
                    product_slug=slug,
                    target_user_id=request.POST.get("target_user_id"),
                    note=request.POST.get("note", ""),
                )
                if changed:
                    messages.success(request, f"{slug} product owner appointed.")
                else:
                    messages.info(request, "That staff member is already the active product owner.")
            elif action == "revoke":
                revoke_product_owner(
                    actor=request.user, product_slug=slug, note=request.POST.get("note", "")
                )
                messages.success(request, f"{slug} product owner appointment revoked.")
            else:
                raise ValidationError("Choose a valid appointment action.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect("storefront:etg_product_governance")

    active = {
        item.product_slug: item
        for item in ETGProductOwnerAppointment.objects.filter(is_active=True).select_related("owner")
    }
    products = governance_register()
    for product in products:
        appointment = active.get(product["slug"])
        product["appointment"] = appointment
        product["owner"] = (
            appointment.owner.get_full_name() or appointment.owner.username
            if appointment else "Not yet appointed"
        )
    return render(request, "storefront/etg_product_governance.html", {
        "products": products,
        "eligible_staff": User.objects.filter(is_staff=True, is_active=True, is_superuser=False).order_by("username"),
    })



@staff_member_required(login_url="/etg/login/")
@ensure_csrf_cookie
def staff_inventory_approval_center(request):
    """Shopping-supervisor-only review UI for exceptional seller stock changes."""
    from users.access_control import has_division_access
    from catalog.models import InventoryAdjustmentRequest, InventoryCountSubmission
    from shipping.models import ReturnRequest, ReturnStockDisposition

    if not has_division_access(request.user, "shopping", "supervisor"):
        raise PermissionDenied("Shopping supervisor access is required.")

    pending_requests = InventoryAdjustmentRequest.objects.filter(
        status=InventoryAdjustmentRequest.Status.PENDING
    ).select_related("product", "actor", "product__seller").order_by("created_at", "pk")[:100]
    reviewed_requests = InventoryAdjustmentRequest.objects.exclude(
        status=InventoryAdjustmentRequest.Status.PENDING
    ).select_related("product", "actor", "reviewed_by", "product__seller").order_by(
        "-reviewed_at", "-pk"
    )[:50]
    pending_counts = InventoryCountSubmission.objects.filter(
        status=InventoryCountSubmission.Status.PENDING
    ).select_related("product", "actor", "product__seller").order_by("created_at", "pk")[:100]
    reviewed_counts = InventoryCountSubmission.objects.exclude(
        status=InventoryCountSubmission.Status.PENDING
    ).select_related("product", "actor", "reviewed_by", "product__seller").order_by(
        "-reviewed_at", "-pk"
    )[:50]
    pending_return_dispositions = ReturnRequest.objects.filter(
        status=ReturnRequest.Status.RECEIVED,
        order_item__isnull=False,
        received_by__isnull=False,
        stock_disposition__isnull=True,
    ).select_related("order_item__product", "user", "received_by", "reviewed_by").order_by(
        "received_at", "pk"
    )[:100]
    reviewed_return_dispositions = ReturnStockDisposition.objects.select_related(
        "return_request", "return_request__order_item__product", "inspected_by", "reviewed_by"
    ).order_by("-created_at", "-pk")[:50]

    return render(request, "storefront/inventory_approval_center.html", {
        "site_name": "Inventory Approval Centre",
        "pending_requests": pending_requests,
        "pending_request_count": len(pending_requests),
        "reviewed_requests": reviewed_requests,
        "pending_counts": pending_counts,
        "pending_count_total": len(pending_counts),
        "reviewed_counts": reviewed_counts,
        "pending_return_dispositions": pending_return_dispositions,
        "pending_return_disposition_count": len(pending_return_dispositions),
        "reviewed_return_dispositions": reviewed_return_dispositions,
    })


@staff_member_required
def business_os(request):
    """
    Read-only ETG Business OS overview.

    Access is limited to authenticated staff. Role and group changes remain
    in Django's permission-managed admin until the dedicated workflow is built.
    """
    from users.access_control import has_division_access
    can_view_finance = has_division_access(request.user, "finance", "viewer")

    divisions = BusinessDivision.objects.annotate(
        budget_count=Count("budgets", distinct=True),
        expense_count=Count("expenses", distinct=True),
    ).order_by("name")
    access_groups = Group.objects.annotate(
        member_count=Count("user", distinct=True),
        permission_count=Count("permissions", distinct=True),
    ).order_by("name")
    # Keep currencies separate: unlike-currency figures must never be added
    # together or displayed as a single group total.
    verified_income_rows = (IncomeRecord.objects.filter(
        status=IncomeRecord.Status.VERIFIED
    ).values("division__name", "currency").annotate(
        total=Sum("amount")
    ).order_by("division__name", "currency") if can_view_finance else [])
    paid_expense_rows = (Expense.objects.filter(
        status=Expense.Status.PAID
    ).values("division__name", "currency").annotate(
        total=Sum("amount")
    ).order_by("division__name", "currency") if can_view_finance else [])
    # Commission snapshots and provider-confirmed refund adjustments are
    # operational marketplace liabilities/reversals, not proof of cash paid.
    commission_ledger_rows = (CommissionEntry.objects.values(
        "currency", "status"
    ).annotate(
        entry_count=Count("id"),
        gross_total=Sum("gross_amount"),
        commission_total=Sum("commission_amount"),
        seller_net_total=Sum("seller_net_amount"),
    ).order_by("currency", "status") if can_view_finance else [])
    refund_adjustment_rows = (RefundAdjustment.objects.values(
        "currency"
    ).annotate(
        refund_count=Count("id"),
        refunded_gross_total=Sum("refunded_gross_amount"),
        commission_reversal_total=Sum("commission_reversal_amount"),
        seller_net_reversal_total=Sum("seller_net_reversal_amount"),
    ).order_by("currency") if can_view_finance else [])

    return render(
        request,
        "storefront/business_os.html",
        {
            "site_name": "ETG Business OS",
            "divisions": divisions,
            "can_view_finance": can_view_finance,
            "access_groups": access_groups,
            "active_division_count": divisions.filter(is_active=True).count(),
            "staff_group_count": access_groups.count(),
            "verified_income_rows": verified_income_rows,
            "paid_expense_rows": paid_expense_rows,
            "commission_ledger_rows": commission_ledger_rows,
            "refund_adjustment_rows": refund_adjustment_rows,
            "pending_income_count": IncomeRecord.objects.filter(status=IncomeRecord.Status.RECORDED).count() if can_view_finance else 0,
            "submitted_expense_count": Expense.objects.filter(status=Expense.Status.SUBMITTED).count() if can_view_finance else 0,
            "pending_asset_event_count": AssetEvent.objects.filter(status=AssetEvent.Status.PENDING).count() if can_view_finance else 0,
            "can_view_storage": has_division_access(request.user, "infrastructure", "viewer"),
            "can_review_delivery_assessments": has_division_access(request.user, "logistics", "supervisor"),
            "can_review_inventory": has_division_access(request.user, "shopping", "supervisor"),
            "draft_budget_count": Budget.objects.filter(status=Budget.Status.DRAFT).count() if can_view_finance else 0,
        },
    )


@login_required
@ensure_csrf_cookie
def customer_delivery_assessments(request):
    """Customer workspace for saved addresses and manual delivery assessments."""
    return render(
        request,
        "storefront/customer_delivery_assessments.html",
        {"site_name": "My Delivery Addresses and Assessments"},
    )


@staff_member_required
@ensure_csrf_cookie
def staff_manual_delivery_assessments(request):
    """Logistics supervisor workspace for reviewing manual delivery requests."""
    from django.core.exceptions import PermissionDenied
    from users.access_control import has_division_access
    if not has_division_access(request.user, "logistics", "supervisor"):
        raise PermissionDenied("Logistics supervisor access is required.")
    return render(
        request,
        "storefront/staff_manual_delivery_assessments.html",
        {"site_name": "ETG Manual Delivery Assessment Queue"},
    )


@staff_member_required
@ensure_csrf_cookie
def staff_fulfilment_center(request):
    """Logistics division workspace; staff status alone does not grant access."""
    from users.access_control import has_division_access
    if not has_division_access(request.user, "logistics", "viewer"):
        raise PermissionDenied("ETG Logistics viewer access is required.")
    return render(
        request,
        "storefront/staff_fulfilment.html",
        {"site_name": "ETG Staff Fulfilment Control", "currency": "UGX"},
    )


@staff_member_required
@ensure_csrf_cookie
def staff_returns_refunds_center(request):
    """Shopping supervisor workspace for returns and refund operations."""
    from users.access_control import has_division_access
    if not has_division_access(request.user, "shopping", "supervisor"):
        raise PermissionDenied("ETG Shopping supervisor access is required.")
    return render(
        request,
        "storefront/staff_returns_refunds.html",
        {"site_name": "ETG Returns and Refunds Control"},
    )


@staff_member_required
@ensure_csrf_cookie
def staff_finance_reconciliation_center(request):
    """Finance supervisor workspace for reconciling externally confirmed refunds."""
    from users.access_control import has_division_access
    if not has_division_access(request.user, "finance", "supervisor"):
        raise PermissionDenied("ETG Finance supervisor access is required.")
    return render(
        request,
        "storefront/staff_finance_reconciliation.html",
        {"site_name": "ETG Finance Refund Reconciliation"},
    )


@staff_member_required
@ensure_csrf_cookie
def staff_financial_control_center(request):
    """Finance viewer workspace; write actions remain separately supervisor-gated."""
    from users.access_control import has_division_access
    if not has_division_access(request.user, "finance", "viewer"):
        raise PermissionDenied("ETG Finance viewer access is required.")
    return render(
        request,
        "storefront/staff_financial_control.html",
        {"site_name": "ETG Financial Control Centre"},
    )





@staff_member_required
@ensure_csrf_cookie
def staff_finance_operations_center(request):
    """Staff Finance workspace; supervisor controls are additionally role-gated."""
    from users.access_control import has_division_access

    return render(
        request,
        "storefront/staff_finance_operations.html",
        {
            "site_name": "ETG Finance Operations Control Centre",
            "can_manage_payouts": has_division_access(
                request.user, "finance", "supervisor"
            ),
        },
    )


@staff_member_required
@ensure_csrf_cookie
def staff_ledger_reconciliation_center(request):
    """Finance viewer workspace for read-only ledger and source reconciliation."""
    from users.access_control import has_division_access
    if not has_division_access(request.user, "finance", "viewer"):
        raise PermissionDenied("ETG Finance viewer access is required.")
    return render(
        request,
        "storefront/staff_ledger_reconciliation.html",
        {"site_name": "ETG Ledger Reconciliation and Audit Centre"},
    )


@login_required
@ensure_csrf_cookie
def messaging_workspace(request):
    """Authenticated inbox for the user's buyer and seller conversations."""
    return render(
        request,
        "storefront/messaging_workspace.html",
        {"site_name": "ETG Messages"},
    )



@ensure_csrf_cookie
def product_detail(request, slug):
    """Public detail page with verified-purchase review summary and feedback."""
    from django.db.models import Avg, Count, Q

    product = get_object_or_404(
        Product.objects.select_related("category", "seller", "seller__user")
        .annotate(
            verified_review_count=Count("reviews", filter=Q(reviews__verified_purchase=True), distinct=True),
            verified_average_rating=Avg("reviews__rating", filter=Q(reviews__verified_purchase=True)),
        )
        .prefetch_related(
            Prefetch(
                "reviews",
                queryset=Review.objects.filter(verified_purchase=True).select_related("user").order_by("-created_at")[:10],
                to_attr="public_verified_reviews",
            )
        ),
        slug=slug,
        status=Product.Status.ACTIVE,
    )
    primary_image = product.images.filter(is_primary=True).first() or product.images.first()
    image_url = f"/api/catalog/products/{product.pk}/images/{primary_image.pk}/" if primary_image else ""
    return render(request, "storefront/product_detail.html", {
        "site_name": "Enock Shopping Center",
        "product": product,
        "primary_product_image_url": image_url,
        "verified_review_count": product.verified_review_count,
        "verified_average_rating": product.verified_average_rating,
        "verified_reviews": product.public_verified_reviews,
    })


@login_required
@ensure_csrf_cookie
@require_GET
def staff_seller_review_center(request):
    """Permission-scoped seller application and appeal review queue.

    Shopping viewers can inspect pending applications and verification history.
    Only the Group Owner can inspect private appeal narratives and decisions.
    Status changes remain on the audited Group Owner-only seller API actions.
    """
    from sellers.models import SellerAppeal, SellerProfile
    from users.access_control import has_division_access

    if not request.user.is_staff:
        raise PermissionDenied("ETG staff access is required.")
    is_group_owner = bool(request.user.is_superuser)
    if not is_group_owner and not has_division_access(request.user, "shopping", "viewer"):
        raise PermissionDenied("Shopping division viewer access is required.")

    from django.core.paginator import Paginator

    search_query = request.GET.get("q", "").strip()[:100]
    pending_queryset = SellerProfile.objects.filter(
        status=SellerProfile.Status.PENDING
    ).select_related("user").prefetch_related("verification_events").order_by("created_at", "pk")
    suspended_queryset = SellerProfile.objects.filter(
        status=SellerProfile.Status.SUSPENDED
    ).select_related("user").order_by("updated_at", "pk")
    if search_query:
        pending_queryset = pending_queryset.filter(
            Q(store_name__icontains=search_query) | Q(user__username__icontains=search_query)
        )
        suspended_queryset = suspended_queryset.filter(
            Q(store_name__icontains=search_query) | Q(user__username__icontains=search_query)
        )

    pending_count = pending_queryset.count()
    suspended_count = suspended_queryset.count()
    pending_sellers = Paginator(pending_queryset, 25).get_page(request.GET.get("pending_page", 1))
    suspended_sellers = Paginator(suspended_queryset, 25).get_page(request.GET.get("suspended_page", 1))

    open_appeals = []
    open_appeal_count = 0
    if is_group_owner:
        appeal_queryset = SellerAppeal.objects.filter(
            status__in=[SellerAppeal.Status.SUBMITTED, SellerAppeal.Status.IN_REVIEW]
        ).select_related("seller", "seller__user", "submitted_by").order_by("created_at", "pk")
        if search_query:
            appeal_queryset = appeal_queryset.filter(
                Q(seller__store_name__icontains=search_query)
                | Q(seller__user__username__icontains=search_query)
            )
        open_appeal_count = appeal_queryset.count()
        open_appeals = Paginator(appeal_queryset, 25).get_page(request.GET.get("appeal_page", 1))

    return render(request, "storefront/staff_seller_review_center.html", {
        "site_name": "Seller review centre",
        "pending_sellers": pending_sellers,
        "suspended_sellers": suspended_sellers,
        "open_appeals": open_appeals,
        "is_group_owner": is_group_owner,
        "pending_count": pending_count,
        "suspended_count": suspended_count,
        "open_appeal_count": open_appeal_count,
        "search_query": search_query,
    })



@login_required
@staff_member_required
@require_GET
def staff_assigned_seller_cases(request):
    """Shopping supervisors see only investigations currently assigned to them."""
    from sellers.case_reviews import has_explicit_shopping_supervisor_scope
    from sellers.models import SellerCaseReview
    if request.user.is_superuser or not has_explicit_shopping_supervisor_scope(request.user):
        raise PermissionDenied
    reviews = SellerCaseReview.objects.filter(
        reviewer=request.user
    ).select_related("seller", "seller__user").order_by("-updated_at", "-pk")
    return render(request, "storefront/staff_assigned_seller_cases.html", {
        "site_name": "My assigned seller investigations",
        "reviews": reviews,
    })


@login_required
@staff_member_required
def staff_assigned_seller_case_detail(request, seller_id):
    """Assigned Shopping supervisor submits findings, never final seller decisions."""
    from sellers.models import SellerCaseEvidence, SellerCaseReview
    from sellers.case_reviews import (
        has_explicit_shopping_supervisor_scope, submit_seller_case_findings,
    )
    if request.user.is_superuser or not has_explicit_shopping_supervisor_scope(request.user):
        raise PermissionDenied
    review = get_object_or_404(
        SellerCaseReview.objects.select_related("seller", "seller__user"),
        seller_id=seller_id, reviewer=request.user,
    )
    if request.method == "POST":
        try:
            submit_seller_case_findings(
                request.user, seller_id,
                request.POST.get("findings", ""),
                request.POST.get("recommendation", ""),
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Investigation findings submitted to the Group Owner. The seller's status was not changed.")
        return redirect("storefront:staff_assigned_seller_case_detail", seller_id=seller_id)
    evidence_files = SellerCaseEvidence.objects.filter(
        seller=review.seller,
        appeal__status__in=["submitted", "in_review"],
    ).select_related("asset", "appeal").order_by("-created_at", "-pk")
    return render(request, "storefront/staff_assigned_seller_case_detail.html", {
        "site_name": "Assigned seller investigation",
        "review": review,
        "evidence_files": evidence_files,
    })


@login_required
@staff_member_required
@require_POST
def staff_assign_seller_case_review(request, seller_id):
    """Group Owner assigns or reassigns a Shopping supervisor investigator."""
    if not request.user.is_superuser:
        raise PermissionDenied
    from sellers.case_reviews import assign_seller_case_review
    try:
        assign_seller_case_review(
            request.user, seller_id, request.POST.get("reviewer_id"),
            request.POST.get("note", ""),
        )
    except (ValidationError, PermissionDenied, ValueError) as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Seller investigation assigned. The investigator can submit findings but cannot change seller status.")
    return redirect("storefront:staff_seller_case_detail", seller_id=seller_id)

@login_required
@require_GET
def staff_seller_case_detail(request, seller_id):
    """Private Group Owner case file with complete seller decision timeline."""
    if not request.user.is_staff or not request.user.is_superuser:
        raise PermissionDenied("Only the Group Owner can open a private seller case file.")

    from sellers.models import (
        SellerAppeal, SellerCaseEvidence, SellerCaseReview, SellerCaseReviewEvent,
        SellerProfile, SellerVerificationEvent,
    )
    from sellers.case_reviews import has_explicit_shopping_supervisor_scope

    seller = get_object_or_404(
        SellerProfile.objects.select_related("user"), pk=seller_id
    )
    verification_events = SellerVerificationEvent.objects.filter(
        seller=seller
    ).select_related("actor").order_by("-created_at", "-pk")
    appeals = SellerAppeal.objects.filter(
        seller=seller
    ).select_related("submitted_by", "reviewer").prefetch_related(
        "events__actor"
    ).order_by("-created_at", "-pk")
    case_review = SellerCaseReview.objects.filter(seller=seller).select_related(
        "reviewer", "assigned_by"
    ).first()
    review_events = SellerCaseReviewEvent.objects.filter(
        seller=seller
    ).select_related("actor", "reviewer")
    evidence_files = SellerCaseEvidence.objects.filter(
        seller=seller
    ).select_related("asset", "appeal", "uploaded_by")
    staff_candidates = [
        candidate for candidate in get_user_model().objects.filter(
            is_active=True, is_staff=True, is_superuser=False
        ).order_by("username")
        if candidate.pk != seller.user_id
        and has_explicit_shopping_supervisor_scope(candidate)
    ]
    return render(request, "storefront/staff_seller_case_detail.html", {
        "site_name": "Private seller case file",
        "seller": seller,
        "verification_events": verification_events,
        "appeals": appeals,
        "case_review": case_review,
        "review_events": review_events,
        "evidence_files": evidence_files,
        "staff_candidates": staff_candidates,
    })


@login_required
@require_POST
def staff_seller_case_decision(request, seller_id):
    """Group Owner final seller decisions with mandatory reasons and audit events."""
    if not request.user.is_staff or not request.user.is_superuser:
        raise PermissionDenied("Only the Group Owner can make final seller decisions.")

    from sellers.models import (
        SellerAppeal, SellerAppealEvent, SellerProfile, SellerVerificationEvent,
    )

    action = request.POST.get("action", "")
    reason = request.POST.get("reason", "").strip()
    evidence_reference = request.POST.get("evidence_reference", "").strip()
    if len(reason) > 1000 or len(evidence_reference) > 180:
        messages.error(request, "The decision reason or evidence reference is too long.")
        return redirect("storefront:staff_seller_case_detail", seller_id=seller_id)

    checks = {
        "identity_checked": request.POST.get("identity_checked") == "on",
        "business_checked": request.POST.get("business_checked") == "on",
        "contact_checked": request.POST.get("contact_checked") == "on",
        "location_checked": request.POST.get("location_checked") == "on",
    }

    try:
        with transaction.atomic():
            seller = get_object_or_404(
                SellerProfile.objects.select_for_update().select_related("user"),
                pk=seller_id,
            )
            if action in {"verify", "suspend"}:
                if not reason or not evidence_reference:
                    raise ValidationError("A written reason and non-sensitive evidence reference are required.")
                if action == "verify":
                    if seller.status != SellerProfile.Status.PENDING:
                        raise ValidationError("Only a pending seller can be verified.")
                    if not all(checks.values()):
                        raise ValidationError("Identity, business, contact and location checks must all be confirmed.")
                    previous = seller.status
                    seller.status = SellerProfile.Status.VERIFIED
                    seller.save(update_fields=["status", "updated_at"])
                    SellerVerificationEvent.objects.create(
                        seller=seller, actor=request.user,
                        previous_status=previous, new_status=seller.status,
                        reason=reason, evidence_reference=evidence_reference,
                        **checks,
                    )
                    notification_title = "Seller account verified"
                    notification_message = f"Your seller account {seller.store_name} has been verified."
                else:
                    if seller.status != SellerProfile.Status.VERIFIED:
                        raise ValidationError("Only a verified seller can be suspended.")
                    previous = seller.status
                    seller.status = SellerProfile.Status.SUSPENDED
                    seller.save(update_fields=["status", "updated_at"])
                    SellerVerificationEvent.objects.create(
                        seller=seller, actor=request.user,
                        previous_status=previous, new_status=seller.status,
                        reason=reason, evidence_reference=evidence_reference,
                    )
                    notification_title = "Seller account suspended"
                    notification_message = f"Your seller account {seller.store_name} has been suspended. Reason: {reason}"
                from notifications.services import create_notification
                create_notification(
                    seller.user, notification_title, notification_message,
                    notification_type="account", related_id=seller.pk,
                    related_type="seller_profile",
                )
            elif action == "appeal":
                appeal_id = request.POST.get("appeal_id")
                outcome = request.POST.get("outcome", "")
                allowed = {
                    SellerAppeal.Status.IN_REVIEW, SellerAppeal.Status.UPHELD,
                    SellerAppeal.Status.REINSTATED, SellerAppeal.Status.CLOSED,
                }
                if outcome not in allowed:
                    raise ValidationError("Choose a valid appeal decision.")
                if not reason:
                    raise ValidationError("A written appeal finding is required.")
                appeal = get_object_or_404(
                    SellerAppeal.objects.select_for_update(),
                    pk=appeal_id, seller=seller,
                )
                if appeal.status not in {
                    SellerAppeal.Status.SUBMITTED, SellerAppeal.Status.IN_REVIEW,
                }:
                    raise ValidationError("This appeal has already been decided.")
                if outcome == SellerAppeal.Status.IN_REVIEW and appeal.status == SellerAppeal.Status.IN_REVIEW:
                    raise ValidationError("This appeal is already in review. Choose a final outcome when the review is complete.")
                if outcome == SellerAppeal.Status.REINSTATED:
                    if seller.status != SellerProfile.Status.SUSPENDED:
                        raise ValidationError("Only a suspended seller can be reinstated through an appeal.")
                    if not evidence_reference or not all(checks.values()):
                        raise ValidationError("Reinstatement requires fresh evidence and all four verification checks.")
                    seller.status = SellerProfile.Status.VERIFIED
                    seller.save(update_fields=["status", "updated_at"])
                    SellerVerificationEvent.objects.create(
                        seller=seller, actor=request.user,
                        previous_status=SellerProfile.Status.SUSPENDED,
                        new_status=SellerProfile.Status.VERIFIED,
                        reason=reason, evidence_reference=evidence_reference,
                        **checks,
                    )
                previous = appeal.status
                appeal.status = outcome
                appeal.reviewer = request.user
                appeal.decision_note = reason
                appeal.reviewed_at = None if outcome == SellerAppeal.Status.IN_REVIEW else timezone.now()
                appeal.save(update_fields=[
                    "status", "reviewer", "decision_note", "reviewed_at",
                ])
                SellerAppealEvent.objects.create(
                    appeal=appeal, actor=request.user,
                    previous_status=previous, new_status=outcome, note=reason,
                )
                from notifications.services import create_notification
                create_notification(
                    seller.user, "Seller appeal update",
                    f"Your appeal for {seller.store_name} is now {appeal.get_status_display()}. {reason}",
                    notification_type="account", related_id=appeal.pk,
                    related_type="seller_appeal",
                )
            else:
                raise ValidationError("Unsupported seller decision action.")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("storefront:staff_seller_case_detail", seller_id=seller_id)

    messages.success(request, "Seller decision and audit history were saved.")
    return redirect("storefront:staff_seller_case_detail", seller_id=seller_id)


@login_required
@staff_member_required
def staff_product_moderation(request):
    """Review pending listings; Shopping viewers read and supervisors decide."""
    from users.access_control import has_division_access

    minimum_role = "supervisor" if request.method == "POST" else "viewer"
    if not has_division_access(request.user, "shopping", minimum_role):
        raise PermissionDenied
    if request.method == "POST":
        product_id = request.POST.get("product_id")
        decision = request.POST.get("decision")
        with transaction.atomic():
            product = get_object_or_404(
                Product.objects.select_for_update(),
                pk=product_id,
                status=Product.Status.PENDING,
            )
            if decision == "approve":
                product.status = Product.Status.ACTIVE
                message = f'"{product.name}" was approved and published.'
            elif decision == "reject":
                product.status = Product.Status.REJECTED
                message = f'"{product.name}" was rejected.'
            else:
                messages.error(request, "Choose a valid moderation decision.")
                return redirect("storefront:staff_product_moderation")
            product.save(update_fields=["status", "updated_at"])
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(Product).pk,
                object_id=str(product.pk),
                object_repr=str(product)[:200],
                action_flag=CHANGE,
                change_message=f"Product moderation: {decision} by {request.user.get_username()}",
            )
            if product.seller_id:
                from notifications.services import create_notification

                notification_message = (
                    f'Your listing "{product.name}" has been approved and is now visible in the marketplace.'
                    if decision == "approve"
                    else f'Your listing "{product.name}" was not approved and is not visible in the marketplace. Please review the listing details and contact support if you need help.'
                )
                create_notification(
                    product.seller.user,
                    "Product listing approved" if decision == "approve" else "Product listing not approved",
                    notification_message,
                    notification_type="system",
                    related_id=product.pk,
                    related_type="product",
                )
        messages.success(request, message)
        return redirect("storefront:staff_product_moderation")

    pending_products = Product.objects.filter(
        status=Product.Status.PENDING
    ).select_related("category", "seller", "seller__user").order_by("created_at", "pk")
    return render(request, "storefront/staff_product_moderation.html", {
        "site_name": "Product moderation",
        "pending_products": pending_products,
    })


@staff_member_required
@ensure_csrf_cookie
def staff_storage_management_center(request):
    """Read-only file-reference inventory for authorised Infrastructure staff."""
    from django.conf import settings
    from users.access_control import has_division_access
    from .storage_inventory import build_storage_inventory

    if not has_division_access(request.user, "infrastructure", "viewer"):
        raise PermissionDenied("Infrastructure division viewer access is required.")

    inventory = build_storage_inventory()
    return render(request, "storefront/staff_storage_management.html", {
        "site_name": "ETG Storage Management Centre",
        "inventory": inventory["rows"],
        "summary": inventory["summary"],
        "media_storage_enabled": getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False),
        "media_bucket_configured": bool(getattr(settings, "ETG_MEDIA_STORAGE_BUCKET", "")),
    })


@staff_member_required
@ensure_csrf_cookie
def staff_infrastructure_operations_center(request):
    """Read-only application infrastructure status for Infrastructure viewers."""
    from django.conf import settings
    from django.db import connection
    from users.access_control import has_division_access

    if not has_division_access(request.user, "infrastructure", "viewer"):
        raise PermissionDenied("Infrastructure division viewer access is required.")

    database_status = "Unavailable"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            database_status = "Connected" if cursor.fetchone() == (1,) else "Check failed"
    except Exception:
        # Never disclose database hostnames, credentials, SQL or provider errors.
        database_status = "Unavailable"

    storage_enabled = bool(getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False))
    scanner_enabled = bool(getattr(settings, "ETG_MEDIA_SCAN_ENABLED", False))
    worker_rows = []
    worker_monitoring_available = database_status == "Connected"
    if database_status == "Connected":
        try:
            from integrations.models import ETGWorkerHeartbeat

            stale_after = timedelta(seconds=max(
                30, int(getattr(settings, "ETG_WORKER_HEARTBEAT_STALE_SECONDS", 180))
            ))
            cutoff = timezone.now() - stale_after
            latest_by_name = {}
            for heartbeat in ETGWorkerHeartbeat.objects.order_by("worker_name", "-last_seen_at")[:100]:
                if heartbeat.worker_name in latest_by_name:
                    continue
                reported_status = heartbeat.status
                if reported_status == ETGWorkerHeartbeat.Status.RUNNING and heartbeat.last_seen_at < cutoff:
                    reported_status = "stale"
                latest_by_name[heartbeat.worker_name] = {
                    "name": heartbeat.worker_name,
                    "status": reported_status,
                    "last_seen_at": heartbeat.last_seen_at,
                }
            worker_rows = list(latest_by_name.values())
        except Exception:
            # Missing/unapplied heartbeat schema is unavailable, not an empty worker fleet.
            worker_rows = []
            worker_monitoring_available = False
    return render(request, "storefront/staff_infrastructure_operations.html", {
        "site_name": "ETG Infrastructure Operations Centre",
        "database_status": database_status,
        "storage_enabled": storage_enabled,
        "scanner_enabled": scanner_enabled,
        "debug_enabled": bool(settings.DEBUG),
        "database_engine": "PostgreSQL" if "postgresql" in connection.settings_dict.get("ENGINE", "") else "Configured database",
        "worker_rows": worker_rows,
        "worker_monitoring_available": worker_monitoring_available,
        "worker_alerts": [row for row in worker_rows if row["status"] in ("error", "stale")],
    })


@staff_member_required(login_url="/etg/login/")
def etg_account_profile(request):
    """Group-level profile; division access is derived from server-controlled permissions."""
    from users.access_control import DIVISIONS, GLOBAL_ADMIN_GROUP
    from users.models import ETGAccountProfile

    profile, _ = ETGAccountProfile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        profile.display_name = request.POST.get("display_name", "").strip()[:120]
        profile.job_title = request.POST.get("job_title", "").strip()[:120]
        # Never accept a division claim from this self-service profile form.
        profile.bio = request.POST.get("bio", "").strip()[:500]
        language = request.POST.get("preferred_language", "en").strip()
        profile.preferred_language = language if language in {"en", "lg", "sw"} else "en"
        zone = request.POST.get("timezone", "Africa/Kampala").strip()
        profile.timezone = zone if zone in {"Africa/Kampala", "UTC", "Africa/Nairobi"} else "Africa/Kampala"
        profile.save()
        messages.success(request, "Your ETG group profile has been updated.")
        return redirect("storefront:etg_account_profile")

    if request.user.is_superuser or request.user.groups.filter(name=GLOBAL_ADMIN_GROUP).exists():
        authorized_divisions = [label for _slug, label in DIVISIONS]
    else:
        assigned_names = set(request.user.groups.values_list("name", flat=True))
        authorized_divisions = [
            label for slug, label in DIVISIONS
            if any(
                f"ETG:DIVISION:{slug}:{role}" in assigned_names
                for role in ("owner", "supervisor", "staff", "viewer")
            )
        ]
    return render(request, "storefront/etg_account_profile.html", {
        "etg_profile": profile,
        "authorized_divisions": authorized_divisions,
    })


@login_required
@ensure_csrf_cookie
def delivery_partner_portal(request):
    """Self-service application/status page for independent delivery partners."""
    from shipping.serializers import DeliveryPartnerApplicationSerializer

    application = DeliveryPartnerApplication.objects.filter(user=request.user).first()
    if request.method == "POST":
        if application is not None:
            messages.info(request, "Your delivery partner application is already on record. Contact ETG Logistics if you need assistance.")
            return redirect("storefront:delivery_partner_portal")
        serializer = DeliveryPartnerApplicationSerializer(data=request.POST)
        if serializer.is_valid():
            application = serializer.save(user=request.user)
            messages.success(request, "Your delivery partner application has been submitted for review.")
            return redirect("storefront:delivery_partner_portal")
        return render(request, "storefront/delivery_partner_portal.html", {
            "application": application,
            "form_errors": serializer.errors,
            "form_data": request.POST,
            "transport_choices": DeliveryPartnerApplication.TransportMode.choices,
        }, status=400)
    return render(request, "storefront/delivery_partner_portal.html", {
        "application": application,
        "form_errors": {},
        "form_data": {},
        "transport_choices": DeliveryPartnerApplication.TransportMode.choices,
    })


@login_required
def etg_integration_requests(request):
    """Product-owner submission workspace and Group Owner review queue."""
    from django.core.exceptions import ValidationError
    from integrations.request_models import IntegrationRequest
    from integrations.request_services import (submit_integration_request, transition_integration_request, assign_integration_request_review, submit_integration_review, save_integration_release_assessment, RELEASE_CHECK_FIELDS)
    from users.models import ETGProductOwnerAppointment
    from .etg_products import ETG_PRODUCTS

    if not request.user.is_staff or not request.user.is_active:
        raise PermissionDenied("Active ETG staff access is required.")

    is_group_owner = request.user.is_superuser
    appointments = ETGProductOwnerAppointment.objects.filter(
        owner=request.user, is_active=True
    ).values_list("product_slug", flat=True)
    owned_slugs = set(appointments)
    products = list(ETG_PRODUCTS) if is_group_owner else [item for item in ETG_PRODUCTS if item["slug"] in owned_slugs]

    if request.method == "POST":
        action = request.POST.get("action", "submit")
        try:
            if action == "submit":
                payload = {
                    "product_slug": request.POST.get("product_slug", ""),
                    "capability_name": request.POST.get("capability_name", ""),
                    "purpose": request.POST.get("purpose", ""),
                    "provider_name": request.POST.get("provider_name", ""),
                    "documentation_url": request.POST.get("documentation_url", ""),
                    "data_classification": request.POST.get("data_classification", ""),
                    "requested_scopes": [v.strip() for v in request.POST.get("requested_scopes", "").split(",") if v.strip()],
                    "risk_flags": request.POST.getlist("risk_flags"),
                    "data_fields": request.POST.get("data_fields", ""),
                    "auth_summary": request.POST.get("auth_summary", ""),
                    "audit_summary": request.POST.get("audit_summary", ""),
                    "failure_summary": request.POST.get("failure_summary", ""),
                    "test_evidence_summary": request.POST.get("test_evidence_summary", ""),
                }
                created = submit_integration_request(actor=request.user, payload=payload)
                messages.success(request, f"Integration request #{created.pk} submitted for governance review.")
            elif action == "assign_review" and is_group_owner:
                assign_integration_request_review(
                    actor=request.user,
                    request_id=request.POST.get("request_id"),
                    review_type=request.POST.get("review_type", ""),
                    reviewer_id=request.POST.get("reviewer_id"),
                )
                messages.success(request, "Independent reviewer assigned.")
            elif action == "save_release_assessment":
                checks = {field: request.POST.get(field) == "on" for field in RELEASE_CHECK_FIELDS}
                gate = save_integration_release_assessment(
                    actor=request.user,
                    request_id=request.POST.get("request_id"),
                    checks=checks,
                    evidence_summary=request.POST.get("evidence_summary", ""),
                    evidence_url=request.POST.get("evidence_url", ""),
                    ready_for_staging=request.POST.get("ready_for_staging") == "yes",
                )
                messages.success(request, f"Release assessment saved: {gate.get_status_display()}.")
            elif action == "submit_review":
                review = submit_integration_review(
                    actor=request.user,
                    review_id=request.POST.get("review_id"),
                    outcome=request.POST.get("outcome", ""),
                    note=request.POST.get("review_note", ""),
                )
                messages.success(request, f"{review.get_review_type_display()} recorded.")
            elif action == "transition" and is_group_owner:
                updated = transition_integration_request(
                    actor=request.user,
                    request_id=request.POST.get("request_id"),
                    new_status=request.POST.get("new_status", ""),
                    note=request.POST.get("note", ""),
                    reviewer_id=request.POST.get("reviewer_id") or None,
                )
                messages.success(request, f"Request #{updated.pk} moved to {updated.get_status_display()}.")
            else:
                raise PermissionDenied("You are not authorised to perform this action.")
        except (ValidationError, ValueError) as exc:
            messages.error(request, str(exc))
        return redirect("storefront:etg_integration_requests")

    if is_group_owner:
        requests = IntegrationRequest.objects.all()
        staff = get_user_model().objects.filter(is_active=True, is_staff=True, is_superuser=False).order_by("username")
    else:
        from integrations.request_models import IntegrationRequestReview
        own = IntegrationRequest.objects.filter(created_by=request.user)
        assigned_ids = IntegrationRequestReview.objects.filter(reviewer=request.user).values_list("request_id", flat=True)
        requests = IntegrationRequest.objects.filter(Q(pk__in=own.values_list("pk", flat=True)) | Q(pk__in=assigned_ids)).distinct()
        staff = []
    requests = list(requests.select_related("created_by", "assigned_reviewer", "decision_by").prefetch_related("events", "reviews", "reviews__reviewer", "release_gate"))
    release_labels = [
        ("sandbox_tested", "Sandbox tests completed"),
        ("contract_tests_passed", "Contract tests passed"),
        ("credentials_in_secret_manager", "Credentials stored in secret manager"),
        ("callback_authentication_verified", "Callback authentication verified"),
        ("replay_protection_verified", "Replay protection verified"),
        ("least_privilege_verified", "Least-privilege permissions verified"),
        ("privacy_review_completed", "Privacy review completed"),
        ("monitoring_and_alerts_configured", "Monitoring and alerts configured"),
        ("rollback_plan_tested", "Rollback plan tested"),
        ("reconciliation_plan_verified", "Reconciliation plan verified"),
    ]
    for item in requests:
        gate = getattr(item, "release_gate", None)
        item.release_check_options = [
            {"field": field, "label": label, "checked": bool(gate and getattr(gate, field))}
            for field, label in release_labels
        ]
    if not is_group_owner and not requests and not owned_slugs:
        raise PermissionDenied("An active product-owner appointment or assigned integration review is required.")
    return render(request, "storefront/etg_integration_requests.html", {
        "requests": requests,
        "products": products,
        "is_group_owner": is_group_owner,
        "staff": staff,
        "statuses": IntegrationRequest.Status.choices,
        "risk_options": [
            ("money_movement", "Money movement"), ("payroll", "Payroll"),
            ("lending", "Lending"), ("identity", "Identity"),
            ("staff_access", "Staff access"),
            ("sensitive_personal_data", "Sensitive personal data"),
            ("external_webhook", "External webhook"),
            ("write_scope", "Write scope"), ("ai_tool", "AI tool"),
        ],
    })
