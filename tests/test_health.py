import pytest
from django.db import OperationalError


@pytest.mark.django_db
def test_readiness_only_on_platform_uses_database(client, world, settings, monkeypatch):
    from config import health

    settings.PLATFORM_HOST = "platform.pilot.example.org"
    settings.ALLOWED_HOSTS = [settings.PLATFORM_HOST, ".events.localhost"]
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    headers = {"HTTP_HOST": settings.PLATFORM_HOST, "HTTP_X_FORWARDED_PROTO": "https"}
    response = client.get("/health/ready", **headers)
    assert response.status_code == 200 and response.content == b"ready\n"
    assert client.get("/health/ready", HTTP_HOST=settings.PLATFORM_HOST).status_code == 301
    assert (
        client.get(
            "/health/ready", **{**headers, "HTTP_HOST": "event-a.events.localhost"}
        ).status_code
        == 404
    )
    assert (
        client.get("/health/ready", **{**headers, "HTTP_HOST": "wrong.example.org"}).status_code
        == 400
    )
    assert client.get("/admin/login/", **headers).status_code == 200

    def fail():
        raise OperationalError("details must not be sent")

    monkeypatch.setattr(health.connection, "cursor", fail)
    response = client.get("/health/ready", **headers)
    assert response.status_code == 503 and response.content == b"not ready\n"
