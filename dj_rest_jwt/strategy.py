"""
allauth's JWT token strategy, extended with:

1. The access cookie as a credential, so allauth's own endpoints (password
   change, MFA management, sessions, ...) work for a browser SPA that never
   sees its tokens. Cookie-authenticated requests must pass CSRF.
2. Refresh-token reuse detection. allauth already refuses a rotated refresh
   token; reuse is additionally treated as theft and ends the session, which
   also cuts off whoever holds the newer token.

Set ``HEADLESS_TOKEN_STRATEGY = "dj_rest_jwt.strategy.JWTTokenStrategy"``.

Note: this uses ``allauth.headless.tokens.strategies.jwt.internal``, which is
not public API. The supported allauth range is pinned in pyproject.toml and the test
suite exercises every function used here.
"""
import logging
import time
from contextlib import contextmanager

from allauth.core import context
from allauth.headless import app_settings as headless_settings
from allauth.headless.tokens.strategies.jwt import JWTTokenStrategy as AllauthJWTTokenStrategy
from allauth.headless.tokens.strategies.jwt import internal
from django.core.cache import cache

from . import conf
from .signals import refresh_token_reused
from .transport import csrf_failure_reason, get_access_cookie

logger = logging.getLogger("dj_rest_jwt.security")

ROTATED_KEY = "dj_rest_jwt_rotated"
# How many rotated refresh-token ids a session remembers. The session is read
# on every request, so the list must stay small. A replayed token older than
# this is still refused (allauth no longer lists it); it only stops counting
# as theft.
ROTATED_KEEP = 50

LOCK_SECONDS = 5


@contextmanager
def refresh_lock(session_key):
    """
    One refresh at a time per session. A refresh reads the session, changes
    it and saves it; two at once would each save over the other, and the
    loser's new refresh token would be unknown to the session. With the lock
    the second one finds its token already rotated and answers
    ``token_rotated``. Needs a cache shared by all processes (check W011).
    If the lock is still held after LOCK_SECONDS the refresh goes ahead.
    """
    key = f"dj_rest_jwt:refresh:{session_key}"
    deadline = time.monotonic() + LOCK_SECONDS
    held = cache.add(key, 1, LOCK_SECONDS)
    while not held and time.monotonic() < deadline:
        time.sleep(0.02)
        held = cache.add(key, 1, LOCK_SECONDS)
    try:
        yield
    finally:
        if held:
            cache.delete(key)


def end_session(session):
    """End a session everywhere: the usersessions row and the session store."""
    from django.apps import apps

    if apps.is_installed("allauth.usersessions"):
        from allauth.usersessions.models import UserSession

        row = UserSession.objects.filter(session_key=session.session_key).first()
        if row is not None:
            row.end()
            return
    session.delete()


class JWTTokenStrategy(AllauthJWTTokenStrategy):

    def get_session_token(self, request):
        ret = super().get_session_token(request)
        if ret:
            return ret
        raw = get_access_cookie(request)
        if raw is None or csrf_failure_reason(request):
            return None
        result = internal.validate_access_token(raw)
        if result is None:
            return None
        return internal.session_key_from_sid(result.payload["sid"])

    def recently_rotated(self, refresh_token):
        """
        True if this refresh token was rotated within the grace window, i.e.
        another tab or request refreshed first. The client should retry with
        the newer tokens instead of treating the session as over.
        """
        payload = internal.decode_token(refresh_token, "refresh")
        session = internal.get_token_session(payload) if payload else None
        if session is None:
            return False
        rotated_at = session.get(ROTATED_KEY, {}).get(payload["jti"])
        return rotated_at is not None and time.time() - rotated_at <= conf.get("REFRESH_REUSE_GRACE_SECONDS")

    def recently_rotated_user(self, refresh_token):
        """The user behind a refresh token that was rotated within the grace window, else None."""
        if not self.recently_rotated(refresh_token):
            return None
        payload = internal.decode_token(refresh_token, "refresh")
        return internal.validate_token_user(payload, internal.get_token_session(payload))

    def refresh_token(self, refresh_token):
        payload = internal.decode_token(refresh_token, "refresh")
        if payload is None:
            return super().refresh_token(refresh_token)
        with refresh_lock(internal.session_key_from_sid(payload["sid"])):
            return self._refresh_token(refresh_token, payload)

    def _refresh_token(self, refresh_token, payload):
        result = super().refresh_token(refresh_token)
        session = internal.get_token_session(payload)
        if session is None:
            return result

        now = time.time()
        rotated = dict(session.get(ROTATED_KEY, {}))

        if result is not None:
            if headless_settings.JWT_ROTATE_REFRESH_TOKEN:
                horizon = now - headless_settings.JWT_REFRESH_TOKEN_EXPIRES_IN
                rotated = {jti: ts for jti, ts in rotated.items() if ts > horizon}
                rotated[payload["jti"]] = now
                newest = sorted(rotated.items(), key=lambda item: item[1])[-ROTATED_KEEP:]
                session[ROTATED_KEY] = dict(newest)
                session.save()
            return result

        rotated_at = rotated.get(payload["jti"])
        if rotated_at is None:
            return None
        if now - rotated_at <= conf.get("REFRESH_REUSE_GRACE_SECONDS"):
            return None

        # The user id, not a credential.
        # nosemgrep: python-logger-credential-disclosure
        logger.warning("Refresh token reuse detected; ending session for user %s", payload.get("sub"))
        end_session(session)
        refresh_token_reused.send(
            sender=self.__class__, user_id=payload.get("sub"), request=getattr(context, "request", None),
        )
        return None
