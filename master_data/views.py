import pandas as pd
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from users.audit import log_action
from users.permissions import IsSuperAdminOrHotelAdmin

from .models import Hotel, SHG, VegetableMaster
from .serializers import HotelSerializer, SHGSerializer, VegetableMasterSerializer


class VegetableBulkUploadView(APIView):
    """Super Admin uploads an Excel file of master vegetable lists (Chapter 8.2.1)."""

    parser_classes = [MultiPartParser]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request={"multipart/form-data": {"type": "object",
                 "properties": {"file": {"type": "string", "format": "binary"}},
                 "required": ["file"]}},
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        if request.user.role != "SA":
            return Response({"error": "Only Super Admin can perform bulk uploads."},
                            status=status.HTTP_403_FORBIDDEN)
        file = request.FILES.get("file")
        if not file or not file.name.lower().endswith(".xlsx"):
            return Response({"error": "Please provide a valid Excel file (.xlsx)."},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            df = pd.read_excel(file)
        except Exception:
            return Response({"error": "Could not parse the uploaded spreadsheet."},
                            status=status.HTTP_400_BAD_REQUEST)
        bulk_instances, seen = [], set()
        for _, row in df.iterrows():
            item_name = row.get("item_name")
            if not item_name or pd.isna(item_name) or item_name in seen:
                continue
            seen.add(item_name)
            if VegetableMaster.objects.filter(item_name=item_name).exists():
                continue
            def clean(key, default=None):
                value = row.get(key, default)
                return default if value is None or (not isinstance(value, str) and pd.isna(value)) else value
            bulk_instances.append(VegetableMaster(
                item_name=item_name,
                unit=clean("unit", "kg"),
                category=clean("category", "Vegetables"),
                rate=clean("rate", 0),
                punjabi_name=clean("punjabi_name"),
                is_active=bool(clean("is_active", True)),
            ))
        VegetableMaster.objects.bulk_create(bulk_instances)
        log_action(request, f"Bulk uploaded {len(bulk_instances)} vegetables")
        return Response({"message": f"Successfully imported {len(bulk_instances)} items."},
                        status=status.HTTP_201_CREATED)


class HotelListView(generics.ListAPIView):
    queryset = Hotel.objects.filter(is_active=True)
    serializer_class = HotelSerializer
    permission_classes = [IsAuthenticated]


class SHGViewSet(viewsets.ModelViewSet):
    queryset = SHG.objects.all()
    serializer_class = SHGSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return SHG.objects.none()
        if user.role in ("HU", "HA") and user.hotel:
            return SHG.objects.filter(hotel=user.hotel)
        if user.role == "SHG" and user.shg:
            return SHG.objects.filter(pk=user.shg_id)
        if user.role == "SA":
            return SHG.objects.all()
        return SHG.objects.none()

    @action(detail=True, methods=["post"], permission_classes=[IsSuperAdminOrHotelAdmin])
    def verify_vendor(self, request, pk=None):
        shg = self.get_object()
        shg.is_verified = True
        shg.save(update_fields=["is_verified"])
        log_action(request, f"Verified SHG {shg.name}")
        return Response({"message": f"SHG {shg.name} has been verified successfully."})


class VegetableMasterViewSet(viewsets.ModelViewSet):
    queryset = VegetableMaster.objects.all()
    serializer_class = VegetableMasterSerializer
    permission_classes = [IsAuthenticated]
