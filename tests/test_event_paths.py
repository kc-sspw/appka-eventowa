import re

import pytest
from django.test import Client

from events.lifecycle import begin_close
from information.models import Entry, EntryAttachment

pytestmark = pytest.mark.django_db
HOST = "platform.localhost"
A = "/eventy/event-a"
B = "/eventy/event-b"
AUTH = "/auth/login"


@pytest.fixture
def path_client(settings):
    settings.EVENT_ROUTING = "path"
    settings.ALLOWED_HOSTS = [HOST]
    settings.CSRF_USE_SESSIONS = True
    settings.MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"
    settings.STATIC_URL = "/eventy/_static/"
    return Client(enforce_csrf_checks=True, HTTP_HOST=HOST)


def csrf(page):
    return re.search(rb'name="csrfmiddlewaretoken" value="([A-Za-z0-9]+)"', page.content)[
        1
    ].decode()


def login(client, prefix, account):
    url = prefix + AUTH
    token = csrf(client.get(url))
    response = client.post(
        url,
        {
            "username": account.username,
            "password": "synthetic-test-password",
            "csrfmiddlewaretoken": token,
        },
    )
    assert response.status_code == 302
    return response


def test_path_routes_and_are_reversed_by_context(path_client, world):
    original = path_client.get(A + "?from=qr")
    assert original.status_code == 302 and original.url == A + "/?from=qr"
    assert path_client.get(A + "/").url == A + AUTH
    assert path_client.get(B + "/gallery").url == B + AUTH
    assert path_client.get(A + "/_static/app.css").status_code == 404
    assert path_client.get("/eventy/_static/app.css").status_code == 200
    assert path_client.get("/auth/login").status_code == 404
    assert path_client.get("/eventy/not-an-event/").status_code == 404
    assert path_client.get(A + "//auth/login").status_code == 404
    assert path_client.get(A + "/admin/login/").status_code == 404
    assert path_client.get(A + "/health/ready").status_code == 404
    assert path_client.get("/health/ready").status_code == 200
    assert path_client.get(A + AUTH, HTTP_HOST="event-a.events.localhost").status_code == 400


def test_sessions_and_csrf_are_separate_for_two_events(path_client, world):
    first = login(path_client, A, world.p)
    assert first.url == A + "/news"
    cookie_a = first.cookies["sessionid_event_event-a"]
    assert cookie_a["path"] == A + "/" and cookie_a["httponly"] and not cookie_a["domain"]
    assert "sessionid" not in first.cookies and "csrftoken" not in first.cookies
    assert path_client.get(B + "/news").url == B + AUTH

    second = login(path_client, B, world.q)
    assert second.url == B + "/news"
    assert second.cookies["sessionid_event_event-b"]["path"] == B + "/"
    page_a, page_b = path_client.get(A + "/news"), path_client.get(B + "/news")
    assert page_a.wsgi_request.user == world.p and page_b.wsgi_request.user == world.q
    assert (
        path_client.post(B + "/auth/logout", {"csrfmiddlewaretoken": csrf(page_a)}).status_code
        == 403
    )
    end = path_client.post(B + "/auth/logout", {"csrfmiddlewaretoken": csrf(page_b)})
    assert end.url == B + AUTH
    expired = end.cookies["sessionid_event_event-b"]
    assert expired["path"] == B + "/" and expired["max-age"] == 0
    assert path_client.get(A + "/news").wsgi_request.user == world.p
    assert path_client.get(B + "/news").url == B + AUTH
    assert path_client.get("/admin/").url.startswith("/admin/login/")


def test_event_resource_and_closing_use_original_event_permissions(path_client, world):
    entry = Entry.objects.create(event=world.a, kind="STATIC", title="Mapa A", body="Stołówka")
    EntryAttachment.objects.create(entry=entry, kind="PDF", content=b"%PDF-1.4\n%%EOF")
    link = f"/information/{entry.pk}/attachment"
    login(path_client, A, world.o)
    login(path_client, B, world.other_o)
    assert path_client.get(A + link).status_code == 200
    assert path_client.get(B + link).status_code == 404
    assert path_client.get(B + f"/organizer/entries/{entry.pk}").status_code == 404
    begin_close(world.a)
    assert path_client.get(A + link).status_code == 410
    assert path_client.get(A + "/organizer/cleanup").status_code == 200
    assert path_client.get(B + "/organizer").status_code == 200
