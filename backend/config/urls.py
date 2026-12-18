from django.conf import settings
from django.http import HttpResponse, HttpResponseNotFound
from django.urls import include, path, re_path


def spa_index(request):
    """Serve the built React app; client-side routing handles the rest."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponseNotFound(
            "Frontend not built. Run `npm run build` in frontend/ or use the Vite dev server."
        )
    response = HttpResponse(index.read_text(), content_type="text/html")
    response["Cache-Control"] = "no-cache"  # always pick up the latest asset hashes
    return response


urlpatterns = [
    path("api/", include("planner.api.urls")),
    re_path(r"^(?!api/|static/|assets/).*$", spa_index),
]
