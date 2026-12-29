from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import HotelListView, SHGViewSet, VegetableBulkUploadView, VegetableMasterViewSet

router = DefaultRouter()
router.register(r"shgs", SHGViewSet, basename="shg")
router.register(r"vegetables", VegetableMasterViewSet, basename="vegetable")

urlpatterns = [
    path("hotels/", HotelListView.as_view(), name="hotel-list"),
    path("vegetables/bulk-upload/", VegetableBulkUploadView.as_view(), name="vegetable-bulk-upload"),
    path("", include(router.urls)),
]
