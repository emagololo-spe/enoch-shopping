from rest_framework import permissions, viewsets

from .models import CommissionEntry
from .serializers import CommissionEntrySerializer


class CommissionEntryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CommissionEntrySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            CommissionEntry.objects
            .filter(seller__user=self.request.user)
            .select_related("seller", "order_item")
            .order_by("-created_at")
        )
