"""Local developer settings. Never use these settings for public deployment."""

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = list(set([*ALLOWED_HOSTS, "127.0.0.1", "localhost"]))  # noqa: F405
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}
