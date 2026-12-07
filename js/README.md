# dj-rest-jwt-client

Browser and native-app client for [dj-rest-jwt](https://github.com/memetrusidovski/dj-rest-jwt),
the API-first JWT layer over django-allauth headless. TypeScript, no runtime dependencies.

```bash
npm install dj-rest-jwt-client
```

```ts
import { createAuthClient } from "dj-rest-jwt-client";

export const auth = createAuthClient();          // browser SPA: httpOnly cookies + CSRF
await auth.getSession();                         // once on startup
await auth.login({ email, password });
const res = await auth.fetch("/api/me");         // refreshes and retries once on 401
```

- Refresh on 401 with one shared refresh per page, and one at a time across tabs (Web Locks).
- Sign-in and sign-out follow across tabs (BroadcastChannel).
- CSRF in cookie transport; Bearer tokens and early refresh in header transport
  (`transport: "header"` with your own `tokenStore`, for React Native, Capacitor, Electron, Node).
- Every allauth flow: password, email code, passkeys, social tokens, MFA, step-up, devices.
- React bindings in `dj-rest-jwt-client/react` (`AuthProvider`, `useAuth`).

Full guide: https://memetrusidovski.github.io/dj-rest-jwt/guides/js-client/

MIT licensed.
