from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Role(models.TextChoices):
    SUPER_ADMIN = "SA", "Super Admin"
    HOTEL_ADMIN = "HA", "Hotel Admin"
    HOTEL_USER = "HU", "Hotel User"
    SHG_USER = "SHG", "SHG User"
    FINANCE = "FIN", "Finance Department"


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # A superuser is always a Super Admin unless told otherwise,
        # so `createsuperuser` never leaves the role empty.
        extra_fields.setdefault("role", Role.SUPER_ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    role = models.CharField(max_length=5, choices=Role.choices)
    objects = CustomUserManager()
    totp_secret = models.CharField(max_length=32, blank=True, null=True)
    pending_totp_secret = models.CharField(max_length=32, blank=True, null=True)
    hotel = models.ForeignKey("master_data.Hotel", on_delete=models.SET_NULL, null=True, blank=True)
    shg = models.ForeignKey("master_data.SHG", on_delete=models.SET_NULL, null=True, blank=True)


class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=255)
    ip_address = models.GenericIPAddressField(null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.action} by {self.user} at {self.timestamp}"
