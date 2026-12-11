from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/v1/", include("core.urls")),
    path("api/v1/market/", include("kisanmandi.urls")),
    path("api/v1/equipment/", include("khetisadhan.urls")),
    path("api/v1/plans/", include("fasalmitra.urls")),
    path("api/v1/residue/", include("avsheshsetu.urls")),
    path("api/v1/schemes/", include("yojanamitra.urls")),
]
