from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_safe
from django.views.static import serve

from core.permissions import staff_permission_required

from . import finder
from .forms import CommentForm, PlantFilterForm, PlantForm
from .models import Country, Plant

PREVIEW_SIZE = 8
PLANTS_PER_PAGE = 9
RELATED_PLANTS = 4


@require_safe
def media_file(request: HttpRequest, path: str) -> HttpResponse:
    """
    Serve pictures from MEDIA_ROOT, in production too.

    The site has few pictures and the cache headers let browsers and the CDN keep
    them. With a storage bucket configured, this view is not used at all.
    """
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    response.headers["Cache-Control"] = "public, max-age=86400, s-maxage=604800"
    return response


@require_safe
def plants_page(request: HttpRequest) -> HttpResponse:
    filters = PlantFilterForm(request.GET)
    plants = filters.apply(Plant.objects.all())
    return render(
        request,
        "plants/plants_page.html",
        {"filters": filters, "plants": plants[:PREVIEW_SIZE], "total": plants.count()},
    )


@require_safe
def view_plants(request: HttpRequest) -> HttpResponse:
    filters = PlantFilterForm(request.GET)
    paginator = Paginator(filters.apply(Plant.objects.all()), PLANTS_PER_PAGE)
    return render(
        request,
        "plants/view_plants.html",
        {"filters": filters, "page_obj": paginator.get_page(request.GET.get("page"))},
    )


@require_safe
def search_plants(request: HttpRequest) -> HttpResponse:
    """Old search address, kept so existing links work."""
    query = PlantFilterForm(request.GET).query
    return redirect(reverse("plants:view_plants", query=query))


@require_safe
def country_plants(request: HttpRequest, country_id: int) -> HttpResponse:
    country = get_object_or_404(Country, pk=country_id)
    return render(
        request,
        "plants/country_plants.html",
        {"country": country, "plants": country.plants.all()},
    )


def plant_detail(request: HttpRequest, plant_id: int) -> HttpResponse:
    plant = get_object_or_404(Plant, pk=plant_id)

    form = CommentForm()
    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.path)
        form = CommentForm(request.POST)
        if form.is_valid():
            form.instance.plant = plant
            form.instance.user = request.user
            form.save()
            messages.success(request, _("Your comment has been added"))
            return redirect(request.path + "#comments")

    return render(
        request,
        "plants/plant_detail.html",
        {
            "plant": plant,
            "form": form,
            "comments": plant.comments.select_related("user"),
            "related_plants": Plant.objects.filter(category=plant.category).exclude(pk=plant.pk)[
                :RELATED_PLANTS
            ],
        },
    )


def save_plant(request: HttpRequest, plant: Plant | None, success: str) -> HttpResponse:
    if request.method == "POST":
        form = PlantForm(request.POST, request.FILES, instance=plant)
        if form.is_valid():
            plant = form.save()
            messages.success(request, success)
            return redirect("plants:plant_detail", plant_id=plant.pk)
    else:
        form = PlantForm(instance=plant)
    return render(request, "plants/plant_form.html", {"form": form, "plant": plant})


@staff_permission_required("plants.add_plant")
def plant_create(request: HttpRequest) -> HttpResponse:
    return save_plant(request, None, _("The plant has been added"))


@staff_permission_required("plants.change_plant")
def plant_update(request: HttpRequest, plant_id: int) -> HttpResponse:
    plant = get_object_or_404(Plant, pk=plant_id)
    return save_plant(request, plant, _("Your changes have been saved"))


@staff_permission_required("plants.delete_plant")
def plant_delete(request: HttpRequest, plant_id: int) -> HttpResponse:
    plant = get_object_or_404(Plant, pk=plant_id)
    if request.method == "POST":
        plant.delete()
        messages.success(request, _("The plant has been deleted"))
        return redirect("plants:plants_page")
    return render(request, "plants/plant_confirm_delete.html", {"plant": plant})


def find_plant(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        if "reset" in request.POST:
            finder.reset(request.session)
        elif message := request.POST.get("message", "").replace("\x00", "").strip():
            finder.answer(request.session, message)
        return redirect("plants:find_plant")

    return render(
        request,
        "plants/find_plant.html",
        {
            "conversation": finder.conversation(request.session),
            "max_length": finder.MAX_MESSAGE_LENGTH,
        },
    )
