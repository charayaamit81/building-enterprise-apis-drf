from rest_framework import permissions


class IsSuperAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "SA")


class IsHotelAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "HA")


class IsHotelUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "HU")


class IsSHGUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "SHG")


class IsFinance(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "FIN")


class IsSuperAdminOrHotelAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated
                    and request.user.role in ("SA", "HA"))


def _object_hotel(obj):
    hotel = getattr(obj, "hotel", None)
    if hotel is not None:
        return hotel
    demand = getattr(obj, "demand", None)
    if demand is not None:
        return demand.hotel
    order = getattr(obj, "order", None)
    if order is not None:
        return order.demand.hotel
    return None


class IsSameHotelTenant(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.role in ("SA", "FIN"):
            # Super Admin monitors everything; Finance is a central
            # function that settles bills across branches.
            return True
        object_hotel = _object_hotel(obj)
        if object_hotel is None:
            return False
        if request.user.role == "SHG":
            return bool(request.user.shg and request.user.shg.hotel == object_hotel)
        return request.user.hotel == object_hotel


class CanEditDraftDemandOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.status == "DRAFT"


# Which role may move an invoice INTO each status (Chapter 2 workflow):
# Hotel User verifies, Hotel Admin approves/rejects, Finance sends to
# treasury and records payment. Super Admin may do any of these.
INVOICE_TRANSITION_ROLES = {
    "VERIFIED_HU": {"HU", "SA"},
    "APPROVED_HA": {"HA", "SA"},
    "REJECTED": {"HA", "HU", "SA"},
    "TREASURY_SUBMITTED": {"FIN", "SA"},
    "PAID": {"FIN", "SA"},
}


class CanTransitionInvoice(permissions.BasePermission):
    """Object-level: a status change needs the role that owns that step.

    Editing other fields without changing status is left to the tenant
    permission and queryset scoping.
    """

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        new_status = request.data.get("status") if hasattr(request, "data") else None
        if not new_status or new_status == obj.status:
            return True
        # Illegal jumps are the serializer's job to reject with 400;
        # this permission only polices who may make a legal jump.
        from supply_chain.serializers import InvoiceSerializer
        if new_status not in InvoiceSerializer.TRANSITIONS.get(obj.status, set()):
            return True
        allowed = INVOICE_TRANSITION_ROLES.get(new_status, set())
        return request.user.role in allowed
