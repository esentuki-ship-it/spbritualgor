import mimetypes
from pathlib import Path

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


def _cabinet_response(request, path: Path):
    # The service worker must be revalidated. A year-long cache left phones on the old worker.
    fresh = path.name in {"index.html", "sw.js", "manifest.webmanifest"}
    chosen = path
    encoding = request.META.get("HTTP_ACCEPT_ENCODING", "")
    compressed = path.with_name(path.name + ".gz")
    if "gzip" in encoding and compressed.is_file() and compressed.stat().st_size < path.stat().st_size:
        chosen = compressed
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    response = FileResponse(chosen.open("rb"), content_type=content_type)
    # Safari on iPhone refuses a module script that carries this header.
    del response["Content-Disposition"]
    response["Cache-Control"] = "no-cache" if fresh else "public, max-age=31536000, immutable"
    if chosen is not path:
        response["Content-Encoding"] = "gzip"
        response["Vary"] = "Accept-Encoding"
    return response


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
            return _cabinet_response(request, candidate)
        if "." in relative.rsplit("/", 1)[-1]:
            return HttpResponse(status=404)
    return _cabinet_response(request, index)


if settings.SERVE_FRONTEND:
    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            serve,
            {"document_root": settings.MEDIA_ROOT},
        ),
        re_path(r"^(?P<asset_path>.*)$", frontend_app),
    ]
