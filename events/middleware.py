from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import get_script_prefix, set_script_prefix
from django.utils import timezone

from .models import Event
from .routing import SLUG, event_prefix


def platform_path(path):
    return path.startswith("/admin/") or path in {"/oauth/callback", "/health/ready"}


def not_found():
    return HttpResponse("Nie znaleziono.", status=404)


class HostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(":")[0].lower()
        original_path = request.path_info
        request.event = None
        request.event_prefix = ""
        request.is_platform = host == settings.PLATFORM_HOST
        slug = ""
        bare_event = False
        if settings.EVENT_ROUTING == "path":
            if not request.is_platform:
                return not_found()
            if original_path.startswith("/eventy/"):
                slug, separator, remainder = original_path[len("/eventy/") :].partition("/")
                if not SLUG.fullmatch(slug) or remainder.startswith("/"):
                    return not_found()
                request.event_prefix = event_prefix(slug)
                request.path_info = "/" + remainder
                request.is_platform = False
                bare_event = not separator
        elif not request.is_platform:
            suffix = "." + settings.EVENT_DOMAIN
            slug = host[: -len(suffix)] if host.endswith(suffix) else ""

        if request.is_platform:
            if not platform_path(request.path_info):
                return not_found()
        else:
            if not SLUG.fullmatch(slug) or platform_path(request.path_info):
                return not_found()
            request.event = Event.objects.filter(slug=slug).first()
            if request.event is None:
                return not_found()
            if bare_event:
                if request.method not in {"GET", "HEAD"}:
                    return not_found()
                response = HttpResponseRedirect(request.get_full_path(force_append_slash=True))
                response["Cache-Control"] = "private, no-store"
                return response

        previous_prefix = get_script_prefix()
        if request.event_prefix:
            # Keep request.path public for redirects/next; resolve only the part under the mount.
            set_script_prefix(previous_prefix.rstrip("/") + request.event_prefix + "/")
        try:
            response = self.get_response(request)
        finally:
            if request.event_prefix:
                request.path_info = original_path
                set_script_prefix(previous_prefix)
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        response.setdefault("Referrer-Policy", "same-origin")
        return response


class EventAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user, event = request.user, request.event
        if request.is_platform:
            if request.path_info == "/admin/login/" and request.method == "POST":
                from .security import DomainError, rate_limit

                try:
                    rate_limit(
                        None, request.META.get("REMOTE_ADDR", ""), "platform_login_ip", 30, 900
                    )
                    rate_limit(
                        None, request.POST.get("username", ""), "platform_login_account", 10, 900
                    )
                except DomainError as exc:
                    return HttpResponse(exc.message, status=exc.status)
            if user.is_authenticated and user.role != "PLATFORM":
                return HttpResponse("Brak dostępu.", status=403)
        elif event:
            if user.is_authenticated and user.event_id != event.id:
                return HttpResponse("Brak dostępu.", status=403)
            closing = event.state in ("CLOSING", "CLOSED") or event.ends_at <= timezone.now()
            if closing:
                allowed = (
                    event.state != "CLOSED"
                    and user.is_authenticated
                    and user.role == "ORGANIZER"
                    and request.path_info in {"/organizer/cleanup", "/auth/logout"}
                )
                if not allowed:
                    return HttpResponse(
                        "Wydarzenie jest niedostępne.",
                        status=410,
                        headers={"Cache-Control": "private, no-store"},
                    )
            elif event.state == "DRAFT" and user.is_authenticated and user.role == "PARTICIPANT":
                return HttpResponse("Wydarzenie jest w przygotowaniu.", status=403)
        return self.get_response(request)
