import json

from . import conf
from .transport import (
    clear_token_cookies,
    get_access_cookie,
    refresh_endpoint_path,
    set_token_cookies,
    uses_cookies,
)


class TokenTransportMiddleware:
    """
    Delivers tokens minted by allauth's headless views in the right transport.

    allauth reports a finished login (password, MFA step, passkey, social
    token, signup, ...) by putting ``access_token``/``refresh_token`` in the
    response's ``meta``. Hooking that one place covers every login path.

    - cookie transport: tokens move into httpOnly cookies, out of the body.
    - header transport: tokens stay in the body.
    - both: ``session_token`` is dropped once JWTs are issued. It is the raw
      session key, a credential that would outlive every access token.
    - ending the current session clears the cookies.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        match = getattr(request, "resolver_match", None)
        if match is None or "headless" not in match.namespaces:
            return response
        cookies = uses_cookies(request)

        if match.url_name == "current_session" and request.method == "DELETE":
            if cookies:
                clear_token_cookies(response)
            return response

        if "application/json" not in response.get("Content-Type", ""):
            return response
        try:
            body = json.loads(response.content)
        except ValueError:
            return response
        meta = body.get("meta") if isinstance(body, dict) else None
        if not isinstance(meta, dict) or "access_token" not in meta:
            return response

        meta.pop("session_token", None)
        if cookies:
            set_token_cookies(request, response, meta.pop("access_token"), meta.pop("refresh_token", None))
        response.content = json.dumps(body)
        response["Content-Length"] = str(len(response.content))
        return response


class CookieUserMiddleware:
    """
    Sets ``request.user`` from the access cookie, for server-rendered pages
    and other plain Django views. Optional: DRF views use ``JWTAuthentication``
    and do not need it. Put it after ``AuthenticationMiddleware`` and allauth's
    ``AccountMiddleware``.

    Cookie transport only; a request with an ``Authorization`` header is left
    alone. A user signed in with a Django session (the admin) is kept. Unsafe
    methods are protected by Django's ``CsrfViewMiddleware``, as for any view.

    Renewal: when the access cookie is missing or expired and the browser sent
    the refresh cookie, the tokens are refreshed here and the new cookies go
    on the response, so a page load never shows a signed-in user as signed
    out. The browser only sends the refresh cookie with page requests if
    ``DJ_REST_JWT["REFRESH_COOKIE_PATH"]`` is ``"/"``; with the default path
    there is no renewal and the client refreshes through the endpoint.

    Several requests of one page load can arrive with the same expired
    cookies. The first one refreshes. The others, inside
    ``REFRESH_REUSE_GRACE_SECONDS``, get the user for that request only and no
    new tokens.

    Sign users in and out through the API, not with ``django.contrib.auth``'s
    ``login()``/``logout()``: those act on the Django session, not the tokens.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user, renewed, dead = self.authenticate(request)
        if user is not None:
            request.user = user

            async def auser():
                return user
            request.auser = auser

        response = self.get_response(request)
        # A view that set or deleted the cookies itself (login, logout) wins.
        if conf.get("ACCESS_COOKIE_NAME") not in response.cookies:
            if renewed:
                set_token_cookies(request, response, *renewed)
            elif dead:
                clear_token_cookies(response)
        return response

    def authenticate(self, request):
        """Returns (user or None, new token pair or None, True if the cookies are no longer valid)."""
        from allauth.headless import app_settings as headless_settings
        from allauth.headless.tokens.strategies.jwt import internal

        if not uses_cookies(request) or "HTTP_AUTHORIZATION" in request.META:
            return None, None, False
        session_user = getattr(request, "user", None)
        if session_user is not None and session_user.is_authenticated:
            return None, None, False

        raw = get_access_cookie(request)
        result = internal.validate_access_token(raw) if raw else None
        if result is not None:
            return result.user, None, False

        refresh = request.COOKIES.get(conf.get("REFRESH_COOKIE_NAME"))
        if not refresh or request.path == refresh_endpoint_path():
            return None, None, False
        strategy = headless_settings.TOKEN_STRATEGY
        tokens = strategy.refresh_token(refresh)
        if tokens is None:
            user = strategy.recently_rotated_user(refresh)
            return user, None, user is None
        # Views later in this request (DRF, allauth) read the cookies again.
        request.COOKIES[conf.get("ACCESS_COOKIE_NAME")] = tokens[0]
        request.COOKIES[conf.get("REFRESH_COOKIE_NAME")] = tokens[1]
        return internal.validate_access_token(tokens[0]).user, tokens, False
