from http.cookies import Morsel

from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware


class EventSessionMiddleware(SessionMiddleware):
    """Use a separate, path-scoped session cookie for each event on a shared host."""

    def process_request(self, request):
        if request.event_prefix:
            platform_name = settings.SESSION_COOKIE_NAME
            request.event_session_cookie = f"{platform_name}_event_{request.event.slug}"
            # Never consider the platform cookie an event credential.
            cookies = request.COOKIES.copy()
            cookies.pop(platform_name, None)
            if request.event_session_cookie in cookies:
                cookies[platform_name] = cookies[request.event_session_cookie]
            request.COOKIES = cookies
        super().process_request(request)

    def process_response(self, request, response):
        response = super().process_response(request, response)
        if request.event_prefix:
            cookie = response.cookies.pop(settings.SESSION_COOKIE_NAME, None)
            if cookie is not None:
                scoped_cookie = Morsel()
                scoped_cookie.set(request.event_session_cookie, cookie.value, cookie.coded_value)
                scoped_cookie.update(cookie)
                scoped_cookie["path"] = request.event_prefix + "/"
                response.cookies[request.event_session_cookie] = scoped_cookie
        return response
