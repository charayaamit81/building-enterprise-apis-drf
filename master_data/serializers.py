from rest_framework import serializers

from .models import Hotel, SHG, VegetableMaster


class VegetableMasterSerializer(serializers.ModelSerializer):
    class Meta:
        model = VegetableMaster
        fields = "__all__"


class SHGSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)

    class Meta:
        model = SHG
        fields = ["id", "name", "hotel", "hotel_name", "contact_person", "is_active", "is_verified"]


class HotelSerializer(serializers.ModelSerializer):
    shgs = SHGSerializer(many=True, read_only=True)

    class Meta:
        model = Hotel
        fields = ["id", "name", "location", "is_active", "shgs"]


class SHGWithComputedFieldSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    status_summary = serializers.SerializerMethodField()

    class Meta:
        model = SHG
        fields = ["id", "name", "hotel_name", "status_summary", "is_active"]

    def get_status_summary(self, obj):
        if obj.is_active:
            return f"SHG {obj.name} is currently active and operational."
        return f"SHG {obj.name} is currently inactive."
