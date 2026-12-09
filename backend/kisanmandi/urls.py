from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("crops", views.CropViewSet, basename="crop")
router.register("listings", views.ListingViewSet, basename="listing")
router.register("requirements", views.RequirementViewSet, basename="requirement")
router.register("offers", views.OfferViewSet, basename="offer")
router.register("orders", views.OrderViewSet, basename="order")
router.register("payments", views.PaymentViewSet, basename="payment")
router.register("lots", views.SaleLotViewSet, basename="lot")

urlpatterns = [
    path(
        "listings/<uuid:listing_id>/photos/<uuid:photo_id>/signed-url/",
        views.PhotoSignedUrlView.as_view(),
        name="listing-photo-signed-url",
    ),
    path("listings/photo/", views.PhotoDownloadView.as_view(), name="listing-photo-download"),
    path("", include(router.urls)),
]
