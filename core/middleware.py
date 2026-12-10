from django.conf import settings
from django.shortcuts import render

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}

# Forms that keep their state in a cookie and so work without a database.
WORKS_WITHOUT_DATABASE = {"set_language", "plants:find_plant"}


class ReadOnlyModeMiddleware:
    """
    Answer form submissions with a clear message when nothing can be saved.

    Without this, every form would fail with a server error on a deployment that
    has no database configured. See READ_ONLY_MODE in the settings.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if (
            settings.READ_ONLY_MODE
            and request.method not in SAFE_METHODS
            and request.resolver_match.view_name not in WORKS_WITHOUT_DATABASE
        ):
            return render(request, "core/unavailable.html", status=503)
        return None
