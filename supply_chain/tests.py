import io
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd

import pyotp
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from master_data.models import Hotel, SHG, VegetableMaster
from supply_chain.models import Demand, DemandItem, Invoice, Order
from supply_chain.serializers import InvoiceSerializer
from users.models import Role, User


class WorkflowTestFixture(APITestCase):
    """Shared test data + OTP login helper for the classes below."""
    @classmethod
    def setUpTestData(cls):
        cls.hotel_a = Hotel.objects.create(name="Hotel Branch A", location="Chandigarh", is_active=True)
        cls.hotel_b = Hotel.objects.create(name="Hotel Branch B", location="Mohali", is_active=True)
        cls.shg_a = SHG.objects.create(name="SHG Alpha", hotel=cls.hotel_a,
                                       contact_person="Harpreet Kaur", is_active=True)
        cls.shg_b = SHG.objects.create(name="SHG Beta", hotel=cls.hotel_b,
                                       contact_person="Gurpreet Singh", is_active=True)
        cls.tomato = VegetableMaster.objects.create(
            item_name="Tomato", unit="Kg", category="Vegetables",
            rate=Decimal("30.00"), is_active=True)
        cls.hotel_a_user = User.objects.create_user(
            username="hu_a", password="StrongPassword123!",
            role=Role.HOTEL_USER, hotel=cls.hotel_a)
        cls.hotel_a_admin = User.objects.create_user(
            username="ha_a", password="StrongPassword123!",
            role=Role.HOTEL_ADMIN, hotel=cls.hotel_a)
        cls.hotel_b_user = User.objects.create_user(
            username="hu_b", password="StrongPassword123!",
            role=Role.HOTEL_USER, hotel=cls.hotel_b)
        cls.super_admin = User.objects.create_user(
            username="sa", password="StrongPassword123!",
            role=Role.SUPER_ADMIN)
        cls.finance_user = User.objects.create_user(
            username="fin", password="StrongPassword123!",
            role=Role.FINANCE)
        cls.shg_a_user = User.objects.create_user(
            username="shg_a", password="StrongPassword123!",
            role=Role.SHG_USER, shg=cls.shg_a, hotel=cls.hotel_a)

    def authenticate_as(self, user):
        if not user.totp_secret:
            user.totp_secret = pyotp.random_base32()
            user.save(update_fields=["totp_secret"])
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": user.username, "password": "StrongPassword123!",
             "otp": pyotp.TOTP(user.totp_secret).now()},
            format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")

class SupplyChainWorkflowTests(WorkflowTestFixture):
    def test_demand_creation_with_nested_items(self):
        self.authenticate_as(self.hotel_a_user)
        payload = {"shg": self.shg_a.id,
                   "target_date": str(date.today() + timedelta(days=2)),
                   "status": "DRAFT",
                   "items": [{"vegetable": self.tomato.id, "quantity": "25.00"}]}
        response = self.client.post(reverse("demand-list"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Demand.objects.count(), 1)
        self.assertEqual(DemandItem.objects.count(), 1)
        self.assertEqual(Demand.objects.first().hotel, self.hotel_a)

    def test_shg_user_cannot_create_demand(self):
        self.authenticate_as(self.shg_a_user)
        payload = {"shg": self.shg_a.id,
                   "target_date": str(date.today() + timedelta(days=2)),
                   "items": [{"vegetable": self.tomato.id, "quantity": "10.00"}]}
        response = self.client.post(reverse("demand-list"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cross_tenant_invoice_isolation(self):
        demand_a = Demand.objects.create(hotel=self.hotel_a, shg=self.shg_a,
                                         created_by=self.hotel_a_user,
                                         target_date=date.today() + timedelta(days=1),
                                         status="ACCEPTED")
        order_a = Order.objects.create(demand=demand_a, shg=self.shg_a)
        invoice_a = Invoice.objects.create(order=order_a, shg_amount=Decimal("750.00"),
                                           status="SUBMITTED")
        self.authenticate_as(self.hotel_b_user)
        list_response = self.client.get(reverse("invoice-list"))
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_response.data["results"]), 0)
        detail_response = self.client.get(reverse("invoice-detail", args=[invoice_a.id]))
        self.assertEqual(detail_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_invoice_valid_and_invalid_state_transitions(self):
        demand = Demand.objects.create(hotel=self.hotel_a, shg=self.shg_a,
                                       created_by=self.hotel_a_user,
                                       target_date=date.today() + timedelta(days=1),
                                       status="ACCEPTED")
        order = Order.objects.create(demand=demand, shg=self.shg_a)
        pdf_file = SimpleUploadedFile("invoice_001.pdf", b"%PDF-1.4 sample invoice content",
                                      content_type="application/pdf")
        invoice = Invoice.objects.create(order=order, shg_invoice_file=pdf_file,
                                         shg_amount=Decimal("1200.00"), status="SUBMITTED")
        detail_url = reverse("invoice-detail", args=[invoice.id])
        self.authenticate_as(self.hotel_a_user)
        illegal_res = self.client.patch(detail_url, {"status": "PAID"}, format="json")
        self.assertEqual(illegal_res.status_code, status.HTTP_400_BAD_REQUEST)
        verify_res = self.client.patch(detail_url, {"status": "VERIFIED_HU"}, format="json")
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
        self.assertEqual(verify_res.data["status"], "VERIFIED_HU")
        # A Hotel User cannot approve their own verification (403)
        forbidden_res = self.client.patch(
            detail_url, {"status": "APPROVED_HA"}, format="json")
        self.assertEqual(forbidden_res.status_code, status.HTTP_403_FORBIDDEN)

        # Step 2: VERIFIED_HU -> APPROVED_HA, by the Hotel Admin
        self.authenticate_as(self.hotel_a_admin)
        approve_res = self.client.patch(
            detail_url, {"status": "APPROVED_HA", "shg_amount": "1200.00"}, format="json")
        self.assertEqual(approve_res.status_code, status.HTTP_200_OK)
        self.assertEqual(approve_res.data["status"], "APPROVED_HA")

        # Steps 3-4: Finance sends to treasury, then records payment
        self.authenticate_as(self.finance_user)
        treasury_res = self.client.patch(
            detail_url, {"status": "TREASURY_SUBMITTED", "treasury_bill_no": "TB-1"},
            format="json")
        self.assertEqual(treasury_res.status_code, status.HTTP_200_OK)
        paid_res = self.client.patch(
            detail_url, {"status": "PAID", "payment_ref": "PAY-1"}, format="json")
        self.assertEqual(paid_res.status_code, status.HTTP_200_OK)
        self.assertEqual(paid_res.data["status"], "PAID")

        # PAID is terminal
        terminal_res = self.client.patch(
            detail_url, {"status": "SUBMITTED"}, format="json")
        self.assertEqual(terminal_res.status_code, status.HTTP_400_BAD_REQUEST)


class DemandWorkflowActionTests(WorkflowTestFixture):
    """Submit/accept actions and PATCH-without-items (Chapters 6.4, 10.6)."""

    def test_patch_without_items_submit_and_accept(self):
        self.authenticate_as(self.hotel_a_user)
        created = self.client.post(reverse("demand-list"), {
            "shg": self.shg_a.id,
            "target_date": str(date.today() + timedelta(days=2)),
            "items": [{"vegetable": self.tomato.id, "quantity": "10.00"}],
        }, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        demand_id = created.data["id"]
        detail = reverse("demand-detail", args=[demand_id])

        # Partial update without items must not fail validation
        patched = self.client.patch(
            detail, {"target_date": str(date.today() + timedelta(days=3))}, format="json")
        self.assertEqual(patched.status_code, status.HTTP_200_OK)

        # SHG cannot accept a draft; HU submits; then SHG accepts
        self.authenticate_as(self.shg_a_user)
        early = self.client.post(reverse("demand-accept", args=[demand_id]))
        self.assertEqual(early.status_code, status.HTTP_400_BAD_REQUEST)
        self.authenticate_as(self.hotel_a_user)
        submitted = self.client.post(reverse("demand-submit", args=[demand_id]))
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.assertEqual(submitted.data["status"], "SUBMITTED")
        # Submitted demands are locked for editing
        locked = self.client.patch(
            detail, {"target_date": str(date.today() + timedelta(days=4))}, format="json")
        self.assertEqual(locked.status_code, status.HTTP_403_FORBIDDEN)

        self.authenticate_as(self.shg_a_user)
        accepted = self.client.post(reverse("demand-accept", args=[demand_id]))
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertEqual(accepted.data["status"], "ACCEPTED")
        self.assertTrue(Order.objects.filter(demand_id=demand_id).exists())


class InvoiceFileValidationTests(APITestCase):
    """The file-validation tests Chapter 12.4 promises."""

    def test_non_pdf_is_rejected(self):
        upload = SimpleUploadedFile("invoice.exe", b"MZ fake", content_type="application/octet-stream")
        serializer = InvoiceSerializer(data={"order": 1, "shg_invoice_file": upload})
        self.assertFalse(serializer.is_valid())
        self.assertIn("shg_invoice_file", serializer.errors)

    def test_oversize_pdf_is_rejected(self):
        upload = SimpleUploadedFile(
            "big.pdf", b"%PDF-" + b"0" * (5242880 + 1), content_type="application/pdf")
        serializer = InvoiceSerializer(data={"order": 1, "shg_invoice_file": upload})
        self.assertFalse(serializer.is_valid())
        self.assertIn("shg_invoice_file", serializer.errors)

    def test_valid_pdf_passes_file_validation(self):
        upload = SimpleUploadedFile("ok.pdf", b"%PDF-1.4 ok", content_type="application/pdf")
        serializer = InvoiceSerializer(data={"order": 1, "shg_invoice_file": upload})
        serializer.is_valid()
        self.assertNotIn("shg_invoice_file", serializer.errors)


class TwoFactorSetupTests(APITestCase):
    def test_first_login_sets_up_2fa_then_logs_in(self):
        user = User.objects.create_user(
            username="new_hu", password="StrongPassword123!", role=Role.HOTEL_USER)
        login = reverse("token_obtain_pair")
        first = self.client.post(login, {"username": "new_hu", "password": "StrongPassword123!"},
                                 format="json")
        self.assertEqual(first.status_code, status.HTTP_400_BAD_REQUEST)
        user.refresh_from_db()
        self.assertTrue(user.pending_totp_secret)
        otp = pyotp.TOTP(user.pending_totp_secret).now()
        second = self.client.post(
            login, {"username": "new_hu", "password": "StrongPassword123!", "otp": otp},
            format="json")
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertIn("access", second.data)
        user.refresh_from_db()
        self.assertTrue(user.totp_secret)
        self.assertIsNone(user.pending_totp_secret)
        # Role/hotel claims live inside the token payload
        import base64, json as jsonlib
        payload = second.data["access"].split(".")[1]
        claims = jsonlib.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        self.assertEqual(claims["role"], "HU")
        self.assertIn("hotel_id", claims)


class BulkUploadTests(WorkflowTestFixture):
    def _xlsx(self, rows):
        buffer = io.BytesIO()
        pd.DataFrame(rows).to_excel(buffer, index=False)
        buffer.seek(0)
        return SimpleUploadedFile(
            "veg.xlsx", buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    def test_bulk_upload_dedupes_and_cleans_blanks(self):
        self.authenticate_as(self.super_admin)
        upload = self._xlsx([
            {"item_name": "Onion", "unit": "Kg", "category": "Vegetables", "rate": 40, "is_active": True},
            {"item_name": "Onion", "unit": "Kg", "category": "Vegetables", "rate": 41, "is_active": True},
            {"item_name": "Potato", "unit": None, "category": None, "rate": None, "is_active": None},
        ])
        response = self.client.post(reverse("vegetable-bulk-upload"), {"file": upload},
                                    format="multipart")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(VegetableMaster.objects.filter(item_name="Onion").count(), 1)
        potato = VegetableMaster.objects.get(item_name="Potato")
        self.assertEqual(potato.unit, "kg")
        self.assertTrue(potato.is_active)

    def test_bulk_upload_rejects_xls_and_corrupt_files(self):
        self.authenticate_as(self.super_admin)
        xls = SimpleUploadedFile("veg.xls", b"not excel", content_type="application/vnd.ms-excel")
        self.assertEqual(
            self.client.post(reverse("vegetable-bulk-upload"), {"file": xls},
                             format="multipart").status_code,
            status.HTTP_400_BAD_REQUEST)
        corrupt = SimpleUploadedFile("veg.xlsx", b"not excel either",
                                     content_type="application/octet-stream")
        self.assertEqual(
            self.client.post(reverse("vegetable-bulk-upload"), {"file": corrupt},
                             format="multipart").status_code,
            status.HTTP_400_BAD_REQUEST)


class FilteringPaginationTests(WorkflowTestFixture):
    def test_filter_by_status_and_paginate(self):
        demand = Demand.objects.create(
            hotel=self.hotel_a, shg=self.shg_a, created_by=self.hotel_a_user,
            target_date=date.today() + timedelta(days=1), status="ACCEPTED")
        order = Order.objects.create(demand=demand, shg=self.shg_a)
        for i in range(3):
            Invoice.objects.create(order=order, shg_amount=Decimal("100.00"),
                                   status="SUBMITTED", payment_ref=f"REF-{i}")
        Invoice.objects.create(order=order, shg_amount=Decimal("200.00"), status="PAID")
        self.authenticate_as(self.hotel_a_user)
        filtered = self.client.get(reverse("invoice-list"), {"status": "SUBMITTED"})
        self.assertEqual(filtered.data["count"], 3)
        page = self.client.get(reverse("invoice-list"), {"page_size": 2})
        self.assertEqual(len(page.data["results"]), 2)
        self.assertEqual(page.data["count"], 4)
        searched = self.client.get(reverse("invoice-list"), {"search": "REF-1"})
        self.assertEqual(searched.data["count"], 1)
