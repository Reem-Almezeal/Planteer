from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.validators import MinLengthValidator
from django.utils.translation import gettext_lazy as _

from .models import Contact

User = get_user_model()


class RegisterForm(UserCreationForm):
    email = forms.EmailField(
        label=_("Email"), widget=forms.EmailInput(attrs={"autocomplete": "email"})
    )

    class Meta:
        model = User
        fields = ["username", "email"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("This email is already used."))
        return email


class LoginForm(AuthenticationForm):
    """Log in with either the email address or the username."""

    username = forms.CharField(
        label=_("Email or username"),
        max_length=254,
        widget=forms.TextInput(
            attrs={"autofocus": True, "autocomplete": "username", "autocapitalize": "none"}
        ),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": _("The email, username or password is not correct."),
    }

    def clean_username(self):
        value = self.cleaned_data["username"].strip()
        if "@" in value:
            matches = list(User.objects.filter(email__iexact=value)[:2])
            if len(matches) == 1:
                return matches[0].get_username()
        return value


class ContactForm(forms.ModelForm):
    first_name = forms.CharField(
        label=_("First Name"), min_length=2, max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "given-name"}),
    )
    last_name = forms.CharField(
        label=_("Last Name"), min_length=2, max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "family-name"}),
    )
    email = forms.EmailField(
        label=_("Email"), max_length=150,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    message = forms.CharField(
        label=_("Message"), max_length=1000, validators=[MinLengthValidator(10)],
        widget=forms.Textarea(attrs={"rows": 6, "minlength": 10}),
    )
    # Hidden from people; bots that fill in every field give themselves away.
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    class Meta:
        model = Contact
        fields = ["first_name", "last_name", "email", "message"]

    def clean_email(self):
        return self.cleaned_data["email"].lower()

    @property
    def is_spam(self) -> bool:
        return bool(self.cleaned_data.get("website"))
