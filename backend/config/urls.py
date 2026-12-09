from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, HttpResponse
from django.urls import include, path, re_path
from django.views.static import serve

admin.site.site_header = "Кабинет службы"
admin.site.site_title = "Кабинет службы"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("crm.urls")),
]


def _inside(root, candidate):
    root = root.resolve()
    candidate = candidate.resolve()
    return candidate == root or root in candidate.parents


def frontend_app(request, asset_path=""):
    dist = settings.FRONTEND_DIST
    index = dist / "index.html"
    if not index.is_file():
        return HttpResponse(
            "Кабинет не собран. На сервере выполните deploy/install.sh.",
            status=503,
            content_type="text/plain; charset=utf-8",
        )
    relative = asset_path.lstrip("/")
    if relative:
        candidate = dist / relative
        if candidate.is_file() and _inside(dist, candidate):
            response = FileResponse(candidate.open("rb"))
            # Safari on iPhone refuses a module script that carries this header.
            del response["Content-Disposition"]
            response["Cache-Control"] = "public, max-age=31536000, immutable"
            return response
        if "." in relative.rsplit("/", 1)[-1]:
            return HttpResponse(status=404)
    response = FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    del response["Content-Disposition"]
    response["Cache-Control"] = "no-cache"
    return response


if settings.SERVE_FRONTEND:
    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            serve,
            {"document_root": settings.MEDIA_ROOT},
        ),
        re_path(r"^(?P<asset_path>.*)$", frontend_app),
    ]
