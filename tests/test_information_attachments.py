import io
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import Membership
from events.lifecycle import begin_close, clean_event
from information.models import Entry, EntryAttachment

pytestmark = pytest.mark.django_db
HOST_A = "event-a.events.localhost"
HOST_B = "event-b.events.localhost"
NEW = "/organizer/entries/new"


def form(**fields):
    return {
        "kind": "STATIC",
        "title": "Mapa szkolenia",
        "body": "Sale i stołówka",
        "published_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
        "audience": "ALL",
        **fields,
    }


def test_organizer_adds_map_link_and_group_members_can_open_it(client, world, jpeg):
    Membership.objects.create(account=world.p, group=world.ga)
    client.force_login(world.o)
    response = client.post(
        NEW,
        form(
            audience="GROUPS",
            groups=[world.ga.pk],
            link_url="https://example.org/program",
            attachment_upload=jpeg(),
        ),
        HTTP_HOST=HOST_A,
    )
    assert response.status_code == 302, response.content.decode()
    entry = Entry.objects.get(event=world.a)
    url = reverse("information_attachment", args=[entry.pk])
    client.logout()
    assert client.get(url, HTTP_HOST=HOST_A).status_code == 302
    client.force_login(world.p)
    page = client.get("/information", HTTP_HOST=HOST_A).content.decode()
    assert 'href="https://example.org/program"' in page
    assert f'src="{url}"' in page
    image = client.get(url, HTTP_HOST=HOST_A)
    assert image.status_code == 200
    assert image["Content-Type"] == "image/jpeg"
    assert image["X-Content-Type-Options"] == "nosniff"
    assert image["Cache-Control"] == "private, no-store"
    assert Image.open(io.BytesIO(image.content)).size == (80, 60)
    client.force_login(world.peer)
    assert client.get(url, HTTP_HOST=HOST_A).status_code == 404
    client.force_login(world.other_o)
    assert client.get(url, HTTP_HOST=HOST_B).status_code == 404
    assert (
        client.post(f"/organizer/entries/{entry.pk}", form(), HTTP_HOST=HOST_B).status_code == 404
    )


def test_pdf_is_download_only_and_closing_removes_attachment(client, world):
    client.force_login(world.o)
    pdf = SimpleUploadedFile("regulamin.pdf", b"%PDF-1.4\n%%EOF\n", content_type="application/pdf")
    assert client.post(NEW, form(attachment_upload=pdf), HTTP_HOST=HOST_A).status_code == 302
    entry = Entry.objects.get(event=world.a)
    other = Entry.objects.create(event=world.b, kind="STATIC", title="B", body="B")
    EntryAttachment.objects.create(entry=other, kind="PDF", content=b"%PDF-1.4\n%%EOF\n")
    url = reverse("information_attachment", args=[entry.pk])
    client.force_login(world.p)
    response = client.get(url, HTTP_HOST=HOST_A)
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == 'attachment; filename="informacja.pdf"'
    assert "Pobierz PDF" in client.get("/information", HTTP_HOST=HOST_A).content.decode()
    entry.published_at = timezone.now() + timedelta(days=1)
    entry.save(update_fields=["published_at"])
    assert client.get(url, HTTP_HOST=HOST_A).status_code == 404
    begin_close(world.a)
    assert client.get(url, HTTP_HOST=HOST_A).status_code == 410
    clean_event(world.a.pk)
    assert list(EntryAttachment.objects.values_list("entry_id", flat=True)) == [other.pk]


def test_attachment_replacement_and_removal(client, world, jpeg):
    client.force_login(world.o)
    assert (
        client.post(NEW, form(attachment_upload=jpeg("red")), HTTP_HOST=HOST_A).status_code == 302
    )
    entry = Entry.objects.get(event=world.a)
    original = bytes(entry.attachment.content)
    edit = f"/organizer/entries/{entry.pk}"
    assert (
        client.post(edit, form(attachment_upload=jpeg("blue")), HTTP_HOST=HOST_A).status_code == 302
    )
    assert bytes(EntryAttachment.objects.get(entry=entry).content) != original
    assert client.post(edit, form(remove_attachment="on"), HTTP_HOST=HOST_A).status_code == 302
    assert not EntryAttachment.objects.filter(entry=entry).exists()


@pytest.mark.parametrize(
    "fields",
    [
        {"link_url": "javascript:alert(1)"},
        {"link_url": "ftp://example.org/plan"},
        {"kind": "NEWS", "link_url": "https://example.org"},
    ],
)
def test_unsupported_links_are_rejected(client, world, fields):
    client.force_login(world.o)
    assert client.post(NEW, form(**fields), HTTP_HOST=HOST_A).status_code == 200
    assert not Entry.objects.filter(event=world.a).exists()


def test_nonimage_is_rejected(client, world):
    client.force_login(world.o)
    invalid = SimpleUploadedFile("mapa.jpg", b"not an image", content_type="image/jpeg")
    response = client.post(NEW, form(attachment_upload=invalid), HTTP_HOST=HOST_A)
    assert response.status_code == 200
    assert "wyłącznie czytelne pliki" in response.content.decode()
    assert not EntryAttachment.objects.exists()
