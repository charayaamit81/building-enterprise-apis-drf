from django.urls import include, path
from rest_framework.routers import DefaultRouter

from supply_chain.views import DemandViewSet, InvoiceViewSet

router = DefaultRouter()
router.register(r"demands", DemandViewSet, basename="demand")
router.register(r"invoices", InvoiceViewSet, basename="invoice")

urlpatterns = [path("", include(router.urls))]
