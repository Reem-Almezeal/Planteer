from django.conf import settings


def site(request):
    return {
        "read_only_mode": settings.READ_ONLY_MODE,
        "password_reset_enabled": settings.PASSWORD_RESET_ENABLED,
    }
