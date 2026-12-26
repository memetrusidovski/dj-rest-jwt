# Changelog

## 1.0.0rc1 (unreleased)

First release of the rewrite on django-allauth headless. Nothing is shared with the earlier
dj-rest-auth based code; see the documentation for the new settings, URLs and clients.

- Cookie transport for browser SPAs and header transport for native apps, chosen per request.
- allauth's headless API under clean URLs, with a refresh endpoint that reads the httpOnly cookie.
- Refresh-token reuse detection, with a grace window for parallel refreshes and one refresh at a
  time per session.
- `JWTAuthentication` for Django REST framework.
- `CookieUserMiddleware` for server-rendered pages and other plain Django views, with optional
  renewal of the access cookie on page loads.
- Django admin sign-in through allauth (rate limits and MFA).
- Signup honeypot and optional Turnstile, reCAPTCHA v3 or hCaptcha.
- A secure settings preset, `email_flows()`, and system checks `dj_rest_jwt.E001`-`E010` and
  `W001`-`W011`.
- `dj-rest-jwt-client` for JavaScript and TypeScript, with React bindings.
