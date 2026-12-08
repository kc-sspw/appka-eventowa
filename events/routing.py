import re

from django.conf import settings

SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def event_prefix(slug):
    return f"/eventy/{slug}" if settings.EVENT_ROUTING == "path" else ""


def event_host(slug):
    if settings.EVENT_ROUTING == "path":
        return settings.PLATFORM_HOST
    return f"{slug}.{settings.EVENT_DOMAIN}"


def public_origin(host):
    port = f":{settings.PUBLIC_PORT}" if settings.PUBLIC_PORT else ""
    return f"{settings.PUBLIC_SCHEME}://{host}{port}"


def event_url(slug):
    return public_origin(event_host(slug)) + event_prefix(slug) + "/"
