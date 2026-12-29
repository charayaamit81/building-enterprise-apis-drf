from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from supply_chain.filters import InvoiceFilter
from supply_chain.models import Demand, Invoice, Order
from supply_chain.pagination import StandardResultsSetPagination
from supply_chain.serializers import DemandSerializer, InvoiceSerializer
from users.audit import log_action
from users.permissions import (
    CanEditDraftDemandOnly,
    CanTransitionInvoice,
    IsHotelUser,
    IsSHGUser,
    IsSameHotelTenant,
)


class DemandViewSet(viewsets.ModelViewSet):
    """Role-aware demand workflow (Chapters 2 and 10).

    Hotel Users create, edit drafts and submit; Hotel Admins and Super
    Admins read (scoped / global); SHGs read demands assigned to them
    and accept submitted ones.
    """

    queryset = Demand.objects.none()
    serializer_class = DemandSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy", "submit"):
            permissions = [IsAuthenticated(), IsHotelUser(), IsSameHotelTenant()]
            if self.action in ("update", "partial_update", "destroy"):
                permissions.append(CanEditDraftDemandOnly())
            return permissions
        if self.action == "accept":
            return [IsAuthenticated(), IsSHGUser(), IsSameHotelTenant()]
        return [IsAuthenticated(), IsSameHotelTenant()]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Demand.objects.none()
        if user.role == "SA":
            return Demand.objects.all()
        if user.role in ("HU", "HA") and user.hotel:
            return Demand.objects.filter(hotel=user.hotel)
        if user.role == "SHG" and user.shg:
            return Demand.objects.filter(shg=user.shg)
        return Demand.objects.none()

    def perform_create(self, serializer):
        demand = serializer.save(created_by=self.request.user, hotel=self.request.user.hotel)
        log_action(self.request, f"Created demand {demand.id} for SHG {demand.shg_id}")

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """DRAFT -> SUBMITTED: locks the demand and shows it to the SHG."""
        demand = self.get_object()
        if demand.status != "DRAFT":
            return Response(
                {"detail": f"Only a DRAFT demand can be submitted (current: {demand.status})."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        demand.status = "SUBMITTED"
        demand.save(update_fields=["status", "updated_at"])
        log_action(request, f"Submitted demand {demand.id}")
        return Response(DemandSerializer(demand).data)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        """SUBMITTED -> ACCEPTED: the SHG commits; an Order is created."""
        demand = self.get_object()
        if demand.status != "SUBMITTED":
            return Response(
                {"detail": f"Only a SUBMITTED demand can be accepted (current: {demand.status})."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        demand.status = "ACCEPTED"
        demand.save(update_fields=["status", "updated_at"])
        Order.objects.get_or_create(demand=demand, defaults={"shg": demand.shg})
        log_action(request, f"Accepted demand {demand.id}")
        return Response(DemandSerializer(demand).data)


class ReadCreateDemandViewSet(mixins.ListModelMixin, mixins.CreateModelMixin,
                              mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Chapter 8.2.4 variant; not routed (DemandViewSet is the final version)."""
    queryset = Demand.objects.all()
    serializer_class = DemandSerializer
    permission_classes = [IsAuthenticated]


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.none()
    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated, IsSameHotelTenant, CanTransitionInvoice]
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = InvoiceFilter
    search_fields = ["payment_ref", "treasury_bill_no",
                     "order__shg__name", "order__demand__hotel__name"]
    ordering_fields = ["created_at", "payment_date", "shg_amount", "id"]
    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Invoice.objects.none()
        base_qs = Invoice.objects.select_related(
            "order", "order__shg", "order__demand", "order__demand__hotel")
        if user.role in ("SA", "FIN"):
            return base_qs
        if user.role in ["HA", "HU"] and user.hotel:
            return base_qs.filter(order__demand__hotel=user.hotel)
        if user.role == "SHG" and user.shg:
            return base_qs.filter(order__shg=user.shg)
        return Invoice.objects.none()

    def perform_create(self, serializer):
        invoice = serializer.save()  # serializer forces status=SUBMITTED
        log_action(self.request, f"Created invoice {invoice.id}")

    def perform_update(self, serializer):
        invoice = serializer.save()
        log_action(self.request, f"Invoice {invoice.id} moved to {invoice.status}")
