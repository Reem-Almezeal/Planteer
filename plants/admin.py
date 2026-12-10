from django.contrib import admin

from .forms import CountryPictureForm, PlantPictureForm
from .models import Comment, Country, Plant


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    form = CountryPictureForm
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    form = PlantPictureForm
    list_display = ("name", "category", "is_edible", "created_at")
    list_filter = ("category", "is_edible", "countries")
    search_fields = ("name", "about", "used_for")
    filter_horizontal = ("countries",)
    fields = (
        "name",
        "image",
        "category",
        "about",
        "used_for",
        "light_requirement",
        "watering",
        "is_edible",
        "countries",
    )


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("user", "plant", "created_at")
    list_select_related = ("user", "plant")
    search_fields = ("user__username", "content")
