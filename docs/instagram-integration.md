# Instagram account connection

## Connection flow

1. Settings opens `GET /api/instagram/connect`.
2. FastAPI validates configuration, creates a cryptographically random state, stores its hash with an expiry, and sets an HttpOnly/Secure state cookie.
3. The browser visits Meta's Login for Business dialog with the app ID, configuration ID, redirect URI, response type, and state.
4. The browser returns to `GET /api/instagram/callback`. The backend compares the callback state to the cookie and consumes the stored one-time state.
5. FastAPI exchanges the returned code server-to-server, requests `/me/assigned_instagram_accounts`, selects the configured account, encrypts the returned token with Windows DPAPI, and saves the token/account metadata in SQLite.
6. Settings can query `GET /api/instagram/status`; disconnect uses `POST /api/instagram/disconnect`.

The access token, App Secret, authorization code, cookie, and state must never be returned to frontend JavaScript or printed in logs. See [Meta setup](meta-setup.md) for prerequisites and the official flow reference.

## Important separation

The token from this OAuth flow is **not** used by the publishing worker. ReelAutomation's scheduling bridge calls the separate Meta Scheduler CLI, which uses its own account config and browser profile. OAuth status being connected does not prove that a scheduler account is authenticated, and a scheduler job does not prove OAuth is connected.

## Release status and limitations

The code and mocked tests cover state validation, cancellation, code exchange handling, encrypted persistence, account status, and disconnect. A real successful Meta authorization has not been verified for this release. The UI must remain disconnected until real authorization succeeds. The current credential row does not yet store all fields required for a robust Unified Login token lifecycle (business ID/config ID/token refresh). Treat reconnect and long-term token behavior as incomplete until tested and implemented.

Never attach `backend/.env`, OAuth diagnostic logs, the SQLite file, or browser data to a public issue. For failure reports, provide only redacted status/error identifiers and stage names.
