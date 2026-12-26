from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path
from rest_framework.response import Response
from rest_framework.views import APIView


class MeView(APIView):
    """Stands in for the project's own DRF API."""

    def get(self, request):
        return Response({"id": request.user.pk, "email": request.user.email})

    def post(self, request):
        return Response({"ok": True})


def page(request):
    """Stands in for a server-rendered page: a plain Django view."""
    return HttpResponse(request.user.email if request.user.is_authenticated else "anonymous")


urlpatterns = [
    path("page/", page, name="page"),
    path("admin/", include("dj_rest_jwt.admin_login")),
    path("admin/", admin.site.urls),
    path("api/auth/", include("dj_rest_jwt.urls")),
    path("api/me", MeView.as_view(), name="me"),
]
