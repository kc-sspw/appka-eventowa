from django import forms
from django.core.validators import URLValidator

from accounts.models import Group

from .attachments import MAX_EVENT_ATTACHMENTS, prepare_attachment
from .models import Entry, EntryAttachment, ScheduleItem


class AudienceForm(forms.ModelForm):
    def __init__(self, *args, event, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.event = event
        self.fields["groups"].queryset = Group.objects.filter(event=event)
        self.fields["groups"].label = "Grupy odbiorców"
        self.fields["groups"].widget = forms.CheckboxSelectMultiple()
        self.fields["groups"].widget.choices = self.fields["groups"].choices
        for field in self.fields.values():
            if isinstance(field, forms.DateTimeField):
                field.widget = forms.DateTimeInput(
                    format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
                )

    def clean(self):
        data = super().clean()
        if data.get("audience") == "GROUPS" and not data.get("groups"):
            self.add_error("groups", "Wybierz co najmniej jedną grupę.")
        if data.get("audience") == "ALL":
            data["groups"] = Group.objects.none()
        return data


class EntryForm(AudienceForm):
    link_url = forms.URLField(
        label="Link zewnętrzny",
        required=False,
        max_length=1000,
        assume_scheme="https",
        validators=[URLValidator(schemes=["https", "http"])],
    )
    attachment_upload = forms.FileField(
        label="Załącznik PDF, JPEG lub PNG",
        required=False,
        help_text="Do 5 MiB. Mapę opisz też w treści, np. gdzie są sale i posiłki.",
        widget=forms.FileInput(attrs={"accept": ".pdf,.jpeg,.jpg,.png"}),
    )
    remove_attachment = forms.BooleanField(label="Usuń obecny załącznik", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attachment_exists = (
            not self.instance._state.adding
            and EntryAttachment.objects.filter(entry_id=self.instance.pk).exists()
        )
        if not self.attachment_exists:
            self.fields["remove_attachment"].widget = forms.HiddenInput()

    def clean(self):
        data = super().clean()
        upload = data.get("attachment_upload")
        remove = data.get("remove_attachment")
        if upload and remove:
            self.add_error("attachment_upload", "Wybierz podmianę albo usunięcie załącznika.")
        elif data.get("kind") != "STATIC":
            if data.get("link_url"):
                self.add_error("link_url", "Link jest dostępny tylko dla stałych informacji.")
            if upload or (self.attachment_exists and not remove):
                self.add_error(
                    "attachment_upload", "Załącznik jest dostępny tylko dla stałych informacji."
                )
        elif upload:
            if (
                not self.attachment_exists
                and EntryAttachment.objects.filter(entry__event=self.instance.event).count()
                >= MAX_EVENT_ATTACHMENTS
            ):
                self.add_error(
                    "attachment_upload",
                    f"Limit to {MAX_EVENT_ATTACHMENTS} załączników na wydarzenie.",
                )
            else:
                try:
                    data["prepared_attachment"] = prepare_attachment(upload)
                except forms.ValidationError as error:
                    self.add_error("attachment_upload", error)
        return data

    def save_attachment(self, entry):
        if self.cleaned_data.get("prepared_attachment"):
            kind, content = self.cleaned_data["prepared_attachment"]
            EntryAttachment.objects.update_or_create(
                entry=entry, defaults={"kind": kind, "content": content}
            )
        elif self.cleaned_data.get("remove_attachment"):
            EntryAttachment.objects.filter(entry=entry).delete()

    class Meta:
        model = Entry
        fields = [
            "kind",
            "title",
            "body",
            "link_url",
            "attachment_upload",
            "remove_attachment",
            "pinned",
            "published_at",
            "audience",
            "groups",
        ]
        labels = {
            "kind": "Rodzaj",
            "title": "Tytuł",
            "body": "Treść",
            "pinned": "Przypnij",
            "published_at": "Publikacja (Warszawa)",
            "audience": "Odbiorcy",
        }


class ScheduleForm(AudienceForm):
    class Meta:
        model = ScheduleItem
        fields = ["title", "starts_at", "ends_at", "location", "description", "audience", "groups"]
        labels = {
            "title": "Tytuł",
            "starts_at": "Początek (Warszawa)",
            "ends_at": "Koniec (Warszawa)",
            "location": "Miejsce",
            "description": "Opis",
            "audience": "Odbiorcy",
        }
