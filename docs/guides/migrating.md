# Migrating from dj-rest-auth

dj-rest-jwt is not a drop-in replacement for dj-rest-auth with Simple JWT. allauth's headless API
replaces dj-rest-auth's views and serializers, and allauth's session-backed JWTs replace Simple
JWT. User accounts, passwords, email addresses and linked social accounts stay where they are
(Django's and allauth's tables), so no user data moves.

## What changes

| | dj-rest-auth + Simple JWT | dj-rest-jwt |
|---|---|---|
| Settings | `REST_AUTH`, `SIMPLE_JWT` | allauth's `HEADLESS_*` / `ACCOUNT_*` (the preset), `DJ_REST_JWT` |
| Tokens | Simple JWT, usually stateless | allauth JWTs backed by a server-side session |
| Session engine | any | not `signed_cookies`; `cached_db` in the preset |
| Customization | serializers (`REGISTER_SERIALIZER`, ...) | allauth adapters, forms and `ACCOUNT_SIGNUP_FIELDS` |
| Responses | plain JSON | allauth's envelope `{"status", "data", "meta", "errors"}` |
| DRF authentication | `JWTCookieAuthentication` | `dj_rest_jwt.authentication.JWTAuthentication` |

Tokens issued by Simple JWT are not accepted. Every user signs in once more after the switch.

## Endpoints

Paths are relative to where each package is mounted. See the [endpoint reference](../reference/endpoints.md)
and allauth's OpenAPI specification for request and response bodies.

| dj-rest-auth | dj-rest-jwt |
|---|---|
| `POST login/` | `POST auth/login` |
| `POST logout/` | `DELETE auth/session` |
| `GET user/` | `GET auth/session` |
| `POST token/refresh/` | `POST tokens/refresh` |
| `POST registration/` | `POST auth/signup` |
| `POST registration/verify-email/` | `POST auth/email/verify` |
| `POST registration/resend-email/` | `POST auth/email/verify/resend` |
| `POST password/reset/` | `POST auth/password/request` |
| `POST password/reset/confirm/` | `POST auth/password/reset` |
| `POST password/change/` | `POST account/password/change` (after `POST auth/reauthenticate`) |
| your `SocialLoginView` subclasses | `POST auth/provider/token` |

There is no endpoint for editing the user's profile (`PUT user/`); write that as a view in your
own API.

## Steps

1. Install dj-rest-jwt, which needs django-allauth 65.22 or later, and apply the
   [quick start](../quickstart.md) settings and URLs. Run `manage.py migrate` for allauth's `mfa`
   and `usersessions` apps and the session table.
2. Carry your account choices over as allauth settings. For example, to keep usernames, override
   `ACCOUNT_LOGIN_METHODS` and `ACCOUNT_SIGNUP_FIELDS` after importing the preset.
3. Run `manage.py check --deploy` and fix what it reports. If you relied on signing a social user
   in to an existing account by matching email, read the note under
   [social login](social-login.md) before turning `SOCIALACCOUNT_EMAIL_AUTHENTICATION` back on.
4. Move the clients to the new endpoints. Browser SPAs can use the [JS client](js-client.md).
   The cookie names default to `access_token` and `refresh_token`; set `ACCESS_COOKIE_NAME` and
   `REFRESH_COOKIE_NAME` to keep your old names.
5. If Django renders pages for signed-in users, add
   [`CookieUserMiddleware`](your-api.md#server-rendered-pages-and-plain-django-views).
6. Remove dj-rest-auth and Simple JWT.

## Clients you cannot update at once

Released mobile apps keep calling the old endpoints until their users update. Both packages can
run in one project during the changeover: keep the dj-rest-auth URLs mounted and list both DRF
authentication classes. A user is then signed in with one system or the other, not both, so
plan for the old app's sessions to end when you remove the old endpoints.
