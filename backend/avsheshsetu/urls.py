from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("batches", views.BatchViewSet, basename="residue-batch")

urlpatterns = [path("", include(router.urls))]
