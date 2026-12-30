"""Central ETG division access policy backed by Django Groups (no new tables)."""
from functools import wraps

from django.core.exceptions import PermissionDenied

DIVISIONS = (
    ("business-os", "Business OS and Administration"),
    ("customer-care", "Customer Care and Privacy Requests"),
    ("shopping", "Enock Shopping Center and Marketplace"),
    ("finance", "Finance and Commission Exchange"),
    ("ai-automation", "AI and Automation"),
    ("education", "Education and Digital Learning"),
    ("advertising", "Advertising and Marketing"),
    ("media", "ETG TV, Music and Entertainment"),
    ("logistics", "Logistics and Transport"),
    ("infrastructure", "Internet and Infrastructure"),
    ("hardware", "Hardware and Innovation"),
    ("global-trade", "International Trade and Partnerships"),
    ("health-agri-energy", "HealthTech, Agriculture and Energy"),
    ("cybersecurity", "Cybersecurity and Digital Trust"),
    ("research", "Research and FutureLab"),
)
DIVISION_SLUGS = frozenset(slug for slug, _label in DIVISIONS)
DIVISION_ROLES = ("owner", "supervisor", "staff", "viewer")
ROLE_RANK = {"viewer": 1, "staff": 2, "supervisor": 3, "owner": 4}
GLOBAL_ADMIN_GROUP = "ETG:GROUP:ADMIN"
HR_ADMIN_GROUP = "ETG:GROUP:HR"


def division_group_name(division, role):
    if division not in DIVISION_SLUGS or role not in DIVISION_ROLES:
        raise ValueError("Unknown ETG division or access role.")
    return f"ETG:DIVISION:{division}:{role}"


def has_division_access(user, division, minimum_role="viewer"):
    """Check division scope; superusers are the only immutable group owners."""
    if not getattr(user, "is_authenticated", False):
        return False
    if division not in DIVISION_SLUGS or minimum_role not in ROLE_RANK:
        return False
    if user.is_superuser:
        return True
    if not user.is_staff:
        return False
    if user.groups.filter(name=GLOBAL_ADMIN_GROUP).exists():
        return True
    names = [division_group_name(division, role) for role in DIVISION_ROLES]
    assigned = set(user.groups.filter(name__in=names).values_list("name", flat=True))
    return any(
        ROLE_RANK[role] >= ROLE_RANK[minimum_role]
        and division_group_name(division, role) in assigned
        for role in DIVISION_ROLES
    )


def division_access_required(division, minimum_role="viewer"):
    """Decorator for future division endpoints; staff status alone grants no scope."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if not has_division_access(request.user, division, minimum_role):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator
