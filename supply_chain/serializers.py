from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from master_data.models import Hotel, SHG, VegetableMaster

from .models import Demand, DemandItem, Invoice


class DemandItemSerializer(serializers.ModelSerializer):
    vegetable = serializers.PrimaryKeyRelatedField(
        queryset=VegetableMaster.objects.filter(is_active=True))
    vegetable_name = serializers.CharField(source="vegetable.item_name", read_only=True)
    amount = serializers.SerializerMethodField()

    class Meta:
        model = DemandItem
        fields = ["id", "vegetable", "vegetable_name", "quantity",
                  "confirmed_quantity", "price", "amount"]
        read_only_fields = ["id", "vegetable_name", "amount"]

    def get_amount(self, obj):
        return obj.quantity * obj.price

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value

    def validate_price(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Unit rate cannot be negative.")
        return value


class DemandSerializer(serializers.ModelSerializer):
    # Read-only: perform_create() sets the hotel from the requesting user,
    # so clients neither send nor spoof it (Chapter 12 payload omits it).
    hotel = serializers.PrimaryKeyRelatedField(read_only=True)
    shg = serializers.PrimaryKeyRelatedField(queryset=SHG.objects.filter(is_active=True))
    items = DemandItemSerializer(many=True)
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    shg_name = serializers.CharField(source="shg.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = Demand
        fields = ["id", "hotel", "hotel_name", "shg", "shg_name", "created_by",
                  "created_by_name", "target_date", "status", "items",
                  "created_at", "updated_at"]
        read_only_fields = ["id", "created_by", "created_by_name", "status",
                            "created_at", "updated_at", "hotel_name", "shg_name"]

    def validate(self, attrs):
        target_date = attrs.get("target_date")
        if target_date and target_date <= timezone.now().date():
            raise serializers.ValidationError(
                {"target_date": "Target delivery date must be at least one day in the future."})
        # Only enforce item rules when items are actually supplied (create / full
        # update); a partial update without items must not fail here.
        if "items" in attrs:
            items = attrs["items"]
            if not items:
                raise serializers.ValidationError(
                    {"items": "At least one vegetable item is required."})
            vegetable_ids = [item["vegetable"].id for item in items]
            if len(vegetable_ids) != len(set(vegetable_ids)):
                raise serializers.ValidationError(
                    {"items": "The same vegetable cannot be added more than once."})
        shg = attrs.get("shg")
        request = self.context.get("request")
        hotel = getattr(request.user, "hotel", None) if request else None
        if hotel and shg and shg.hotel_id != hotel.id:
            raise serializers.ValidationError(
                {"shg": "Selected SHG does not belong to the selected Hotel."})
        return attrs

    def validate_target_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Target date cannot be in the past.")
        return value

    def create(self, validated_data):
        items_data = validated_data.pop("items", [])
        with transaction.atomic():
            demand = Demand.objects.create(**validated_data)
            for item_data in items_data:
                DemandItem.objects.create(demand=demand, **item_data)
        return demand

    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        with transaction.atomic():
            demand = super().update(instance, validated_data)
            if items_data is not None:
                demand.items.all().delete()
                for item_data in items_data:
                    DemandItem.objects.create(demand=demand, **item_data)
        return demand


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = ["id", "order", "shg_invoice_file", "shg_amount", "status",
                  "payment_mode", "treasury_bill_no", "payment_ref", "payment_date"]

    def validate_shg_invoice_file(self, value):
        if value is None:
            return value
        if value.size > 5242880:
            raise serializers.ValidationError("Invoice file size cannot exceed 5MB.")
        if not value.name.lower().endswith(".pdf"):
            raise serializers.ValidationError("Only PDF documents are accepted for invoices.")
        if getattr(value, "content_type", None) != "application/pdf":
            raise serializers.ValidationError(
                "Invalid file format. The file content must be a PDF.")
        return value

    # Legal forward transitions; staying in the same status (editing other
    # fields) is always allowed.
    TRANSITIONS = {
        "SUBMITTED": {"VERIFIED_HU", "REJECTED"},
        "VERIFIED_HU": {"APPROVED_HA", "REJECTED"},
        "APPROVED_HA": {"TREASURY_SUBMITTED", "REJECTED"},
        "TREASURY_SUBMITTED": {"PAID"},
        "REJECTED": set(),
        "PAID": set(),
    }

    def validate(self, attrs):
        if self.instance:
            current_status = self.instance.status
            new_status = attrs.get("status", current_status)
            if new_status != current_status and \
                    new_status not in self.TRANSITIONS.get(current_status, set()):
                raise serializers.ValidationError(
                    {"status": f"Illegal transition. Cannot move from {current_status} to {new_status}."})
            if new_status == "APPROVED_HA" and not attrs.get("shg_amount") \
                    and not self.instance.shg_amount:
                raise serializers.ValidationError(
                    {"shg_amount": "Financial amount must be finalized before approval."})
        return attrs

    def create(self, validated_data):
        # An invoice always enters the workflow at SUBMITTED, whatever
        # status the client tried to create it with.
        validated_data["status"] = "SUBMITTED"
        return super().create(validated_data)
