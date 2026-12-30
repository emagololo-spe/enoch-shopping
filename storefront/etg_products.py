"""Central catalogue for ETG products and service workspaces.

Keep this registry honest: a catalogue entry is not proof that a service is
production-ready. Product access is still enforced by each destination.
"""

ETG_PRODUCTS = (
    {
        "slug": "enock-shopping",
        "name": "Enock Shopping",
        "division": "Commerce",
        "description": "Discover products, shop from merchants and grow an online store.",
        "status": "partial",
        "status_label": "In development",
        "audience": "Customers and merchants",
        "href": "/marketplace/",
        "access": "public",
        "availability": "Marketplace foundations are present; payments, seller settlement and fulfilment still have outstanding work.",
    },
    {
        "slug": "business-os",
        "name": "ETG Business OS",
        "division": "Group operations",
        "description": "Governance, staff operations, objectives, finance controls and division workspaces.",
        "status": "partial",
        "status_label": "In development",
        "audience": "Authorised ETG staff",
        "href": "/business-os/",
        "access": "staff",
        "availability": "Staff access is permission-controlled. Individual operational modules have different completion states.",
    },
    {
        "slug": "ai-assistant",
        "name": "ETG AI Assistant",
        "division": "Artificial intelligence",
        "description": "Get help with information, learning and business tasks through responsible AI experiences.",
        "status": "partial",
        "status_label": "Limited foundation",
        "audience": "Eligible users",
        "href": "/ai/",
        "access": "public",
        "availability": "The authenticated AI workspace and provider controls are available as a limited foundation; agent actions remain read-only and restricted.",
    },
    {
        "slug": "business-manager",
        "name": "ETG Business Manager",
        "division": "Business tools",
        "description": "Manage stock, sales, receipts, expenses, customers and business performance.",
        "status": "planned",
        "status_label": "Planned",
        "audience": "Entrepreneurs and businesses",
        "href": None,
        "access": "planned",
        "availability": "A unified small-business product is not yet complete.",
    },
    {
        "slug": "academy",
        "name": "ETG Academy",
        "division": "Education",
        "description": "Build practical skills through courses, learning resources and assessments.",
        "status": "partial",
        "status_label": "Foundation available",
        "audience": "Learners and instructors",
        "href": "/learn/",
        "access": "public",
        "availability": "Learning portal foundations exist; course quality, certification and full learner journeys require verification.",
    },
    {
        "slug": "careers",
        "name": "ETG Careers",
        "division": "Employment",
        "description": "Discover legitimate vacancies, prepare applications and connect with verified employers.",
        "status": "planned",
        "status_label": "Planned",
        "audience": "Job seekers and employers",
        "href": None,
        "access": "planned",
        "availability": "A complete verified jobs marketplace is not yet available.",
    },
    {
        "slug": "digital-services",
        "name": "ETG Digital Services",
        "division": "Professional services",
        "description": "Discover digital services and submit service requests.",
        "status": "partial",
        "status_label": "Foundation available",
        "audience": "Individuals and organisations",
        "href": "/digital-services/",
        "access": "public",
        "availability": "A service request portal exists; service fulfilment and partner coverage vary.",
    },
    {
        "slug": "logistics",
        "name": "ETG Logistics",
        "division": "Delivery and supply chain",
        "description": "Coordinate delivery partners, order fulfilment, tracking and returns.",
        "status": "partial",
        "status_label": "In development",
        "audience": "Merchants, carriers and customers",
        "href": None,
        "access": "planned",
        "availability": "Some marketplace shipping and fulfilment workflows exist; a full logistics network is not live.",
    },
    {
        "slug": "agriculture",
        "name": "ETG Agriculture",
        "division": "Agriculture",
        "description": "Connect farmers, buyers and suppliers through useful agricultural tools and markets.",
        "status": "planned",
        "status_label": "Planned",
        "audience": "Farmers, buyers and suppliers",
        "href": None,
        "access": "planned",
        "availability": "Agriculture-specific workflows and verified market information are not yet available.",
    },
    {
        "slug": "finance-payments",
        "name": "ETG Finance and Payments",
        "division": "Finance",
        "description": "Track payments, financial controls, commissions, refunds and seller settlements.",
        "status": "partial",
        "status_label": "Restricted foundation",
        "audience": "Customers, merchants and authorised Finance staff",
        "href": None,
        "access": "planned",
        "availability": "Ledger and review foundations exist. Provider callbacks, automated disbursement and production activation remain restricted.",
    },
    {
        "slug": "trust-protection",
        "name": "ETG Trust and Protection",
        "division": "Trust and safety",
        "description": "Account security, privacy requests, reporting, verification and dispute support.",
        "status": "partial",
        "status_label": "In development",
        "audience": "All ETG users",
        "href": "/support/",
        "access": "public",
        "availability": "Some security, privacy and support workflows exist; protection coverage is still being expanded.",
    },
    {
        "slug": "global-trade",
        "name": "ETG Global Trade",
        "division": "International commerce",
        "description": "Help businesses discover cross-border trade opportunities and partner services.",
        "status": "partial",
        "status_label": "Limited foundation",
        "audience": "Exporters, importers and distributors",
        "href": None,
        "access": "planned",
        "availability": "An opportunity directory exists; verification, compliance, customs and logistics integrations remain outstanding.",
    },
    {
        "slug": "connect",
        "name": "ETG Connect",
        "division": "Communications and integrations",
        "description": "Discover integrations and, over time, collaborate across trusted services.",
        "status": "partial",
        "status_label": "Limited foundation",
        "audience": "Businesses and integration partners",
        "href": None,
        "access": "planned",
        "availability": "An integration directory exists; broad messaging and partner connections are not complete.",
    },
    {
        "slug": "energy-connectivity",
        "name": "ETG Energy and Connectivity",
        "division": "Infrastructure",
        "description": "Explore solar, energy and connectivity solutions through qualified partners.",
        "status": "planned",
        "status_label": "Planned",
        "audience": "Households, businesses and communities",
        "href": None,
        "access": "planned",
        "availability": "No ETG-operated energy or internet service is represented as live.",
    },
    {
        "slug": "developer-platform",
        "name": "ETG Developer Platform",
        "division": "Developer ecosystem",
        "description": "Build integrations using documented APIs, scoped credentials and webhooks.",
        "status": "planned",
        "status_label": "Planned",
        "audience": "Developers and technology partners",
        "href": None,
        "access": "planned",
        "availability": "Public API onboarding and developer tooling are not yet available.",
    },
)


def products_for_user(user):
    """Return catalogue entries with destinations only where navigation is allowed."""
    entries = []
    is_staff = bool(getattr(user, "is_authenticated", False) and getattr(user, "is_staff", False))
    for product in ETG_PRODUCTS:
        item = dict(product)
        if item["access"] == "staff" and not is_staff:
            item["href"] = None
        entries.append(item)
    return entries


# Shared launch gates are planning controls, not proof of approval or readiness.
COMMON_LAUNCH_GATES = (
    "Named accountable product owner appointed by the Group Owner",
    "Product scope, user problem and operating support owner documented",
    "Privacy/data classification and threat review completed",
    "Server-side access controls and abuse protections tested",
    "Normal, negative and boundary tests pass on the exact release commit",
    "Support, complaints, incident response and rollback procedures ready",
    "Legal, regulatory and partner approvals completed where applicable",
    "Group Owner has explicitly approved the launch",
)


def governance_register():
    """Return a read-only accountability and launch-readiness register."""
    rows = []
    for product in ETG_PRODUCTS:
        item = dict(product)
        item.update({
            "owner": "Not yet appointed",
            "accountable_authority": "Group Owner",
            "management_rule": (
                "Division leadership may manage only after documented delegation; "
                "no self-appointment."
            ),
            "launch_gates": COMMON_LAUNCH_GATES,
            "launch_approved": False,
        })
        rows.append(item)
    return rows
