# Protecting your API

The preset makes every DRF view require a valid access token:

```python
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["dj_rest_jwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}
```

`JWTAuthentication` accepts `Authorization: Bearer <access>` (header transport) or the access
cookie (cookie transport, with CSRF required on unsafe methods). Missing or expired credentials
answer `401` with `WWW-Authenticate: Bearer`, which is the JS client's cue to refresh and retry.

Open up individual views as usual:

```python
from rest_framework.permissions import AllowAny

class PublicCatalogView(APIView):
    permission_classes = [AllowAny]
```

`request.user` is the signed-in user, and revocation is immediate (see
[staying signed in](sessions.md)).

## Server-rendered pages and plain Django views

Write API endpoints as DRF views (`APIView` or `@api_view`) so they get this authentication.
For pages rendered by Django (templates, HTMX) add `CookieUserMiddleware`, which sets
`request.user` from the access cookie:

```python title="settings.py"
MIDDLEWARE = [
    ...,
    *DJ_REST_JWT_MIDDLEWARE,
    "dj_rest_jwt.middleware.CookieUserMiddleware",   # after AuthenticationMiddleware and AccountMiddleware
]
```

Templates, `@login_required` and `request.user` then work as usual. It is cookie transport only;
unsafe methods are covered by Django's `CsrfViewMiddleware`, as for any view. A user signed in to
the admin with a Django session is left as is. The `dj_rest_jwt.E010` check reports a wrong
position in `MIDDLEWARE`.

Sign users in and out through the API (your login page posts to `auth/login`), not with
`django.contrib.auth.login()` / `logout()`: those act on the Django session, not the tokens.

### Renewing on page loads

A page request is a navigation, so no script is running that could refresh an expired access
token first. To let the middleware do it, send the refresh cookie with every request:

```python title="settings.py"
DJ_REST_JWT = {"REFRESH_COOKIE_PATH": "/"}
```

When the access cookie is missing or expired, the middleware then refreshes the tokens, renders
the page for the signed-in user and sets the new cookies on the response. Reuse detection applies
as at the refresh endpoint. When several requests of one page load arrive with the same expired
cookies, the first refreshes and the others (inside `REFRESH_REUSE_GRACE_SECONDS`) get the user
for that request only.

The trade-off: the refresh cookie travels with every request to the site instead of only to the
refresh endpoint. It stays httpOnly, `Secure` and `SameSite`. With the default path there is no
renewal on page loads, and the JS client refreshes through the endpoint.

## Django Ninja

allauth ships `allauth.headless.contrib.ninja.security.JWTTokenAuth` for Bearer tokens. Cookie
transport for Ninja is not built in yet.
