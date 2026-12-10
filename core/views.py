from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from plants.models import Country, Plant

from .forms import ContactForm, RegisterForm
from .models import Contact
from .permissions import staff_permission_required

MESSAGES_PER_PAGE = 12


def catalogue_stats() -> dict:
    return {
        "plants": Plant.objects.count(),
        "categories": len(Plant.CategoryChoices.choices),
        "countries": Country.objects.filter(plants__isnull=False).distinct().count(),
    }


@require_safe
def home_view(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "core/home.html",
        {"plant_of_the_day": Plant.objects.of_the_day(), "stats": catalogue_stats()},
    )


@require_safe
def about_view(request: HttpRequest) -> HttpResponse:
    return render(request, "core/about.html", {"stats": catalogue_stats()})


@require_safe
def services_view(request: HttpRequest) -> HttpResponse:
    return render(request, "core/services.html")


def contact_view(request: HttpRequest) -> HttpResponse:
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not form.is_spam:
            form.save()
        messages.success(request, _("Your message has been sent successfully"))
        return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


@never_cache
@require_safe
@staff_permission_required("core.view_contact")
def contact_messages_view(request: HttpRequest) -> HttpResponse:
    page = Paginator(Contact.objects.all(), MESSAGES_PER_PAGE).get_page(request.GET.get("page"))
    # Not named "messages": that would replace Django's own notifications in base.html.
    return render(request, "core/contact_messages.html", {"page_obj": page})


def register_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("core:home")

    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        messages.success(request, _("Welcome to Planteer! Your account is ready."))
        return redirect("core:home")
    return render(request, "registration/register.html", {"form": form})


class LogoutView(auth_views.LogoutView):
    """Django's logout (POST only) with a confirmation message."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, _("You have been logged out successfully"))
        return response


@require_safe
def open_in_arabic(request: HttpRequest, page: str = "") -> HttpResponse:
    """Remember Arabic as the language, then go to the page without the /ar/ prefix."""
    target = "/" + page
    if not url_has_allowed_host_and_scheme(target, allowed_hosts=None):
        target = "/"  # For example /ar//evil.example, which would leave the site.
    elif query := request.META.get("QUERY_STRING"):
        target += "?" + query

    response = redirect(target)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        "ar",
        max_age=settings.LANGUAGE_COOKIE_AGE,
        secure=settings.LANGUAGE_COOKIE_SECURE,
        samesite=settings.LANGUAGE_COOKIE_SAMESITE,
    )
    return response
