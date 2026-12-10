"""Login, logout and password pages, using the site's own templates."""

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.urls import path
from django.utils.translation import gettext_lazy as _

from .forms import LoginForm
from .views import LogoutView

FORM = "registration/account_form.html"
NOTICE = "registration/account_notice.html"

urlpatterns = [
    path(
        "login/",
        auth_views.LoginView.as_view(
            authentication_form=LoginForm, redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path(
        "password_change/",
        auth_views.PasswordChangeView.as_view(
            template_name=FORM,
            extra_context={"heading": _("Change password"), "button": _("Save password")},
        ),
        name="password_change",
    ),
    path(
        "password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name=NOTICE,
            extra_context={
                "heading": _("Password changed"),
                "text": _("Your new password is ready to use."),
            },
        ),
        name="password_change_done",
    ),
]

if settings.PASSWORD_RESET_ENABLED:
    urlpatterns += [
        path(
            "password_reset/",
            auth_views.PasswordResetView.as_view(
                template_name=FORM,
                email_template_name="registration/reset_email.txt",
                subject_template_name="registration/reset_subject.txt",
                extra_context={
                    "heading": _("Reset password"),
                    "text": _("Enter your account email and we will send you a reset link."),
                    "button": _("Send reset link"),
                },
            ),
            name="password_reset",
        ),
        path(
            "password_reset/done/",
            auth_views.PasswordResetDoneView.as_view(
                template_name=NOTICE,
                extra_context={
                    "heading": _("Check your email"),
                    "text": _(
                        "If an account uses that address, a reset link is on its way to it."
                    ),
                },
            ),
            name="password_reset_done",
        ),
        path(
            "reset/<uidb64>/<token>/",
            auth_views.PasswordResetConfirmView.as_view(
                template_name=FORM,
                extra_context={
                    "heading": _("Choose a new password"),
                    "button": _("Save password"),
                },
            ),
            name="password_reset_confirm",
        ),
        path(
            "reset/done/",
            auth_views.PasswordResetCompleteView.as_view(
                template_name=NOTICE,
                extra_context={
                    "heading": _("Password changed"),
                    "text": _("You can now log in with your new password."),
                },
            ),
            name="password_reset_complete",
        ),
    ]
