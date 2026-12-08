from http.client import HTTPConnection, HTTPException

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Check web and database readiness from within the web container."
    requires_system_checks = []

    def handle(self, *args, **options):
        headers = {"Host": settings.PLATFORM_HOST}
        if settings.SECURE_PROXY_SSL_HEADER:
            headers["X-Forwarded-Proto"] = "https"
        connection = HTTPConnection("127.0.0.1", 8000, timeout=3)
        try:
            connection.request("GET", "/health/ready", headers=headers)
            with connection.getresponse() as response:
                if response.status != 200 or response.read(32) != b"ready\n":
                    raise CommandError(f"Web not ready (HTTP {response.status}).")
        except (OSError, HTTPException) as error:
            raise CommandError("Web readiness probe failed.") from error
        finally:
            connection.close()
