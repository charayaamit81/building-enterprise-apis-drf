import base64
from io import BytesIO

import pyotp
import qrcode
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from master_data.models import Hotel, SHG

from .models import User


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Custom JWT serializer enforcing a two-step TOTP workflow (Chapter 9.5)."""

    otp = serializers.CharField(required=False, write_only=True)

    @classmethod
    def get_token(cls, user):
        # Custom claims inside the token payload itself, so downstream
        # services can route/authorise without a database lookup.
        token = super().get_token(user)
        token["username"] = user.username
        token["role"] = user.role
        token["hotel_id"] = user.hotel_id
        token["shg_id"] = user.shg_id
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user
        otp = attrs.get("otp")

        if user.totp_secret:
            if not otp:
                raise serializers.ValidationError(
                    {"error": "otp_required", "detail": "Please enter your Authenticator code."})
            if not pyotp.TOTP(user.totp_secret).verify(otp, valid_window=1):
                raise serializers.ValidationError({"detail": "Invalid OTP code."})
        else:
            if not otp or not user.pending_totp_secret:
                secret = pyotp.random_base32()
                # FIX vs book: the pending secret must be saved server-side,
                # otherwise the next request generates a fresh one forever.
                user.pending_totp_secret = secret
                user.save(update_fields=["pending_totp_secret"])
                uri = pyotp.TOTP(secret).provisioning_uri(
                    name=user.username, issuer_name="HotelSupplyAPI")
                qr = qrcode.make(uri)
                buffer = BytesIO()
                qr.save(buffer, format="PNG")
                qr_base64 = base64.b64encode(buffer.getvalue()).decode()
                raise serializers.ValidationError({
                    "error": "setup_required",
                    "qr_code": qr_base64,
                    "detail": "Please scan the QR code and enter the OTP.",
                })
            if not pyotp.TOTP(user.pending_totp_secret).verify(otp, valid_window=1):
                raise serializers.ValidationError({"detail": "Invalid OTP code."})
            user.totp_secret = user.pending_totp_secret
            user.pending_totp_secret = None
            user.save(update_fields=["totp_secret", "pending_totp_secret"])

        data["two_fa_configured"] = True
        data["role"] = user.role
        data["username"] = user.username
        data["hotel_id"] = user.hotel.id if user.hotel else None
        data["shg_id"] = user.shg.id if user.shg else None
        return data


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)
    hotel = serializers.PrimaryKeyRelatedField(
        queryset=Hotel.objects.all(), required=False, allow_null=True)
    shg = serializers.PrimaryKeyRelatedField(
        queryset=SHG.objects.all(), required=False, allow_null=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "role", "hotel", "shg", "password", "is_active"]
        read_only_fields = ["id", "is_active"]

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        user = super().create(validated_data)
        if password:
            user.set_password(password)
            user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        user = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save()
        return user
