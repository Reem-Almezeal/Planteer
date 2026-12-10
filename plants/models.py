from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Country(models.Model):
    name = models.CharField(max_length=100)
    flag = models.ImageField(upload_to="countries/")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "countries"

    def __str__(self):
        return self.name


class PlantQuerySet(models.QuerySet):
    def of_the_day(self):
        """One plant per calendar day, taking turns through the whole catalogue."""
        ids = list(self.order_by("pk").values_list("pk", flat=True))
        if not ids:
            return None
        return self.filter(pk=ids[timezone.localdate().toordinal() % len(ids)]).first()


class Plant(models.Model):
    class CategoryChoices(models.TextChoices):
        INDOOR = "indoor", _("Indoor")
        OUTDOOR = "outdoor", _("Outdoor")
        EDIBLE = "edible", _("Edible")
        ORNAMENTAL = "ornamental", _("Ornamental")

    name = models.CharField(max_length=100)
    about = models.TextField()
    used_for = models.TextField()
    image = models.ImageField(upload_to="plants/", blank=True, null=True)
    category = models.CharField(max_length=20, choices=CategoryChoices.choices)
    is_edible = models.BooleanField(default=False)
    light_requirement = models.CharField(max_length=100)
    watering = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    countries = models.ManyToManyField(Country, related_name="plants", blank=True)

    objects = PlantQuerySet.as_manager()

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self):
        return self.name


class Comment(models.Model):
    plant = models.ForeignKey(Plant, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.user} - {self.plant}"
