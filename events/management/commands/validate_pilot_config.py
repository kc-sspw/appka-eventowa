import os

from cryptography.fernet import Fernet
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Fail closed when the deployment Compose still contains example credentials."
    requires_system_checks = []

    def handle(self, *args, **options):
        required = (
            "SECRET_KEY",
            "TOKEN_KEY",
            "PGPASSWORD",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
        )
        missing = [
            name
            for name in required
            if not (value := os.environ.get(name, "").strip()) or value.startswith("REPLACE_WITH_")
        ]
        if missing:
            raise CommandError("Set non-example values for: " + ", ".join(missing))
        try:
            Fernet(os.environ["TOKEN_KEY"])
        except (ValueError, TypeError) as error:
            raise CommandError("TOKEN_KEY must be a Fernet key.") from error
