from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("categories", views.CategoryViewSet, basename="resource-category")
router.register("resources", views.ResourceViewSet, basename="resource")
router.register("availability", views.WindowViewSet, basename="availability-window")
router.register("bookings", views.BookingViewSet, basename="booking")

urlpatterns = [path("", include(router.urls))]
