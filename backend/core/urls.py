from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

router = DefaultRouter()
router.register("farmers", views.FarmerViewSet, basename="farmer")
router.register("farms", views.FarmViewSet, basename="farm")
router.register("fpos", views.FPOViewSet, basename="fpo")
router.register("memberships", views.MembershipViewSet, basename="membership")
router.register("documents", views.DocumentViewSet, basename="document")
router.register("notifications", views.NotificationViewSet, basename="notification")
router.register("roles", views.RoleViewSet, basename="role")
router.register("units", views.UnitViewSet, basename="unit")

urlpatterns = [
    path("healthz/", views.HealthView.as_view(), name="healthz"),
    path("auth/otp/request/", views.OTPRequestView.as_view(), name="otp-request"),
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/pin-login/", views.PinLoginView.as_view(), name="pin-login"),
    path("auth/set-credentials/", views.SetCredentialsView.as_view(), name="set-credentials"),
    path("auth/demo-accounts/", views.DemoAccountsView.as_view(), name="demo-accounts"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/me/", views.MeView.as_view(), name="me"),
    # Must precede the router: otherwise "download" is parsed as a document pk.
    path("documents/download/", views.DocumentDownloadView.as_view(), name="document-download"),
    path("", include(router.urls)),
]
