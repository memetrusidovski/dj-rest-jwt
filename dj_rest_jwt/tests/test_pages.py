from datetime import timedelta

import time_machine
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from dj_rest_jwt import strategy

from .helpers import AUTH, Api, make_user

MIDDLEWARE = [*settings.MIDDLEWARE, "dj_rest_jwt.middleware.CookieUserMiddleware"]
EMAIL = b"alice@example.com"


def set_cookie(api, name, value):
    api.c.cookies[name] = value
    api.c.cookies[name]["path"] = "/"


@override_settings(MIDDLEWARE=MIDDLEWARE, DJ_REST_JWT={"REFRESH_COOKIE_PATH": "/"})
class CookieUserMiddlewareTests(TestCase):
    """Plain Django views (server-rendered pages) authenticated by the token cookies."""

    def setUp(self):
        make_user()
        cache.clear()

    def test_page_sees_the_user_from_the_access_cookie(self):
        api = Api()
        self.assertEqual(api.c.get("/page/").content, b"anonymous")
        api.login()
        self.assertEqual(api.c.get("/page/").content, EMAIL)

    def test_unsafe_page_request_needs_csrf(self):
        api = Api()
        api.login()
        self.assertEqual(api.c.post("/page/").status_code, 403)
        self.assertEqual(api.call("post", "/page/")[0].content, EMAIL)

    def test_header_transport_and_authorization_requests_never_use_the_cookie(self):
        api = Api()
        api.login()
        self.assertEqual(api.c.get("/page/", HTTP_X_AUTH_TRANSPORT="header").content, b"anonymous")
        self.assertEqual(api.c.get("/page/", HTTP_AUTHORIZATION="Bearer nope").content, b"anonymous")

    def test_signed_out_session_is_anonymous_at_once(self):
        api = Api()
        api.login()
        access = api.cookie("access_token")
        api.call("delete", f"{AUTH}/auth/session")
        set_cookie(api, "access_token", access)
        self.assertEqual(api.c.get("/page/").content, b"anonymous")

    def test_expired_access_cookie_is_renewed_on_a_page_load(self):
        with time_machine.travel(timezone.now(), tick=False) as clock:
            api = Api()
            api.login()
            old = api.cookie("refresh_token")
            clock.shift(timedelta(seconds=settings.HEADLESS_JWT_ACCESS_TOKEN_EXPIRES_IN + 1))

            resp = api.c.get("/page/")
            self.assertEqual(resp.content, EMAIL)
            self.assertTrue(resp.cookies["access_token"]["httponly"])
            self.assertNotEqual(resp.cookies["refresh_token"].value, old)
            self.assertEqual(api.call("get", "/api/me")[0].status_code, 200)
            self.assertEqual(api.refresh_tokens()[0].status_code, 200)

    def test_drf_view_in_the_renewing_request_is_authenticated(self):
        with time_machine.travel(timezone.now(), tick=False) as clock:
            api = Api()
            api.login()
            clock.shift(timedelta(seconds=settings.HEADLESS_JWT_ACCESS_TOKEN_EXPIRES_IN + 1))
            resp = api.c.get("/api/me")
            self.assertEqual(resp.status_code, 200)
            self.assertIn("access_token", resp.cookies)

    def test_parallel_page_requests_with_the_same_stale_cookies(self):
        with time_machine.travel(timezone.now(), tick=False) as clock:
            api = Api()
            api.login()
            stale = api.cookie("access_token"), api.cookie("refresh_token")
            clock.shift(timedelta(seconds=settings.HEADLESS_JWT_ACCESS_TOKEN_EXPIRES_IN + 1))
            self.assertEqual(api.c.get("/page/").content, EMAIL)
            fresh = api.cookie("access_token"), api.cookie("refresh_token")

            # The second request of the same page load left the browser with the old cookies.
            set_cookie(api, "access_token", stale[0])
            set_cookie(api, "refresh_token", stale[1])
            resp = api.c.get("/page/")
            self.assertEqual(resp.content, EMAIL)
            self.assertNotIn("access_token", resp.cookies, "the loser must not mint or clear tokens")
            self.assertNotIn("refresh_token", resp.cookies)

            set_cookie(api, "access_token", fresh[0])
            set_cookie(api, "refresh_token", fresh[1])
            self.assertEqual(api.c.get("/page/").content, EMAIL)

    def test_replayed_refresh_cookie_after_the_grace_window_ends_the_session(self):
        with time_machine.travel(timezone.now(), tick=False) as clock:
            api = Api()
            api.login()
            stale = api.cookie("access_token"), api.cookie("refresh_token")
            clock.shift(timedelta(seconds=settings.HEADLESS_JWT_ACCESS_TOKEN_EXPIRES_IN + 1))
            api.c.get("/page/")
            fresh_access = api.cookie("access_token")
            clock.shift(timedelta(seconds=60))

            set_cookie(api, "access_token", stale[0])
            set_cookie(api, "refresh_token", stale[1])
            with self.assertLogs("dj_rest_jwt.security", "WARNING"):
                resp = api.c.get("/page/")
            self.assertEqual(resp.content, b"anonymous")
            self.assertEqual(resp.cookies["access_token"].value, "", "dead cookies are cleared")

            set_cookie(api, "access_token", fresh_access)
            self.assertEqual(api.c.get("/page/").content, b"anonymous", "the whole session is over")

    def test_refresh_endpoint_is_left_to_its_view(self):
        with time_machine.travel(timezone.now(), tick=False) as clock:
            api = Api()
            api.login()
            clock.shift(timedelta(seconds=settings.HEADLESS_JWT_ACCESS_TOKEN_EXPIRES_IN + 1))
            resp, body = api.refresh_tokens()
            self.assertEqual(resp.status_code, 200, body)


class RefreshStateTests(TestCase):

    def setUp(self):
        make_user()
        cache.clear()

    def test_session_remembers_a_bounded_number_of_rotated_tokens(self):
        from allauth.headless.tokens.strategies.jwt import internal

        api = Api(header=True)
        api.login()
        original, strategy.ROTATED_KEEP = strategy.ROTATED_KEEP, 3
        try:
            for _ in range(6):
                self.assertEqual(api.refresh_tokens()[0].status_code, 200)
        finally:
            strategy.ROTATED_KEEP = original
        session = internal.get_token_session(internal.decode_token(api.refresh, "refresh"))
        self.assertEqual(len(session[strategy.ROTATED_KEY]), 3)
        self.assertEqual(len(internal.get_refresh_token_state(session)), 1)

    def test_refresh_waits_for_the_session_lock_then_goes_ahead(self):
        from allauth.headless.tokens.strategies.jwt import internal

        api = Api(header=True)
        api.login()
        key = internal.session_key_from_sid(internal.decode_token(api.refresh, "refresh")["sid"])
        cache.add(f"dj_rest_jwt:refresh:{key}", 1, 60)     # another request holds the lock and never lets go
        original, strategy.LOCK_SECONDS = strategy.LOCK_SECONDS, 0.1
        try:
            self.assertEqual(api.refresh_tokens()[0].status_code, 200)
        finally:
            strategy.LOCK_SECONDS = original
        self.assertTrue(cache.get(f"dj_rest_jwt:refresh:{key}"), "a lock held by someone else is not released")

    def test_lock_is_released_after_a_refresh(self):
        from allauth.headless.tokens.strategies.jwt import internal

        api = Api(header=True)
        api.login()
        key = internal.session_key_from_sid(internal.decode_token(api.refresh, "refresh")["sid"])
        api.refresh_tokens()
        self.assertIsNone(cache.get(f"dj_rest_jwt:refresh:{key}"))
