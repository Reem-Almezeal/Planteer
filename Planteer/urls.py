from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from core.views import open_in_arabic
from plants.views import media_file

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("accounts/", include("core.account_urls")),
    path("", include("core.urls")),
    path("plants/", include("plants.urls")),
    # Links that start with /ar/ open the same page with Arabic selected.
    path("ar/", open_in_arabic),
    path("ar/<path:page>", open_in_arabic),
]

if not settings.USE_BUCKET:
    urlpatterns.append(path("media/<path:path>", media_file, name="media"))
