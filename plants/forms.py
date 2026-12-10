from django import forms
from django.core.validators import MinLengthValidator
from django.utils.translation import gettext_lazy as _

from .images import PictureField
from .models import Comment, Country, Plant


class PlantPictureForm(forms.ModelForm):
    """Base form for plants; also used by the admin so both check uploads."""

    image = PictureField(label=_("Image"), required=False)


class CountryPictureForm(forms.ModelForm):
    flag = PictureField(label=_("Flag"))


class PlantForm(PlantPictureForm):
    min_lengths = {"name": 2, "about": 10, "used_for": 5, "light_requirement": 3, "watering": 3}

    class Meta:
        model = Plant
        fields = [
            "name",
            "about",
            "used_for",
            "light_requirement",
            "watering",
            "category",
            "is_edible",
            "countries",
            "image",
        ]
        labels = {
            "name": _("Name"),
            "about": _("About"),
            "used_for": _("Used For"),
            "light_requirement": _("Light Requirement"),
            "watering": _("Watering"),
            "category": _("Category"),
            "is_edible": _("This plant is edible"),
            "countries": _("Countries"),
        }
        widgets = {
            "about": forms.Textarea(attrs={"rows": 4}),
            "used_for": forms.Textarea(attrs={"rows": 3}),
            "light_requirement": forms.TextInput(
                attrs={"placeholder": _("e.g. Bright indirect light")}
            ),
            "watering": forms.TextInput(attrs={"placeholder": _("e.g. Water once every 5 days")}),
            "countries": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, length in self.min_lengths.items():
            self.fields[name].validators.append(MinLengthValidator(length))
            self.fields[name].widget.attrs["minlength"] = length


class CommentForm(forms.ModelForm):
    content = forms.CharField(
        label=_("Your comment"),
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": _("Write your comment...")}),
    )

    class Meta:
        model = Comment
        fields = ["content"]


class PlantFilterForm(forms.Form):
    """
    Search and filter options from the address bar.

    Every field is optional. A value that makes no sense (an edited link, an
    unknown country) is ignored instead of causing an error.
    """

    search = forms.CharField(
        label=_("Search"),
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={"type": "search", "placeholder": _("Search by plant name")}
        ),
    )
    category = forms.ChoiceField(
        label=_("Category"),
        required=False,
        choices=[("", _("All Categories")), *Plant.CategoryChoices.choices],
    )
    country = forms.ModelChoiceField(
        label=_("Country"),
        required=False,
        queryset=Country.objects.all(),
        empty_label=_("All Countries"),
    )
    is_edible = forms.ChoiceField(
        label=_("Edibility"),
        required=False,
        choices=[("", _("All")), ("true", _("Edible")), ("false", _("Non-Edible"))],
    )

    def __init__(self, data=None, **kwargs):
        super().__init__(data if data is not None else {}, **kwargs)
        self.is_valid()

    def apply(self, plants):
        chosen = self.cleaned_data
        if search := chosen.get("search"):
            plants = plants.filter(name__icontains=search)
        if category := chosen.get("category"):
            plants = plants.filter(category=category)
        if country := chosen.get("country"):
            plants = plants.filter(countries=country)
        if is_edible := chosen.get("is_edible"):
            plants = plants.filter(is_edible=is_edible == "true")
        return plants

    @property
    def query(self) -> dict:
        """The valid options in use, for links that must keep them."""
        chosen = {name: value for name, value in self.cleaned_data.items() if value}
        if country := chosen.get("country"):
            chosen["country"] = country.pk
        return chosen
