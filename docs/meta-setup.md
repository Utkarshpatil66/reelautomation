# Meta Developer setup

The backend code implements Meta Login for Business's Instagram API with Unified Login. This is not interchangeable with the legacy Instagram Login or another Facebook Login configuration. The Meta configuration ID is sent in the authorization request; the backend does not supply a separate `scope` list because the selected configuration controls permissions.

## Prerequisites

- A Meta Developer app with its App ID and App Secret.
- An Instagram API with Unified Login / Login for Business configuration marked Instagram Login Compatible.
- A professional Instagram account assigned to the relevant business portfolio, with required app access and permissions configured in Meta.
- An HTTPS callback URL reachable by the browser and registered exactly in the selected configuration.

Official reference: [Instagram API with Unified Login — Authentication and access tokens](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication). It describes the `config_id` authorization parameter, server-side code exchange at Graph API, the Business Integration System User Access Token, and `/me/assigned_instagram_accounts`.

## Configure the app

Set `META_APP_ID`, `META_APP_SECRET`, `META_CONFIG_ID`, and `META_REDIRECT_URI` in the backend `.env`. The callback URI must exactly match the URI registered in the Meta configuration. Keep both App Secret and resulting token server-side. Do not commit `.env`, paste credentials into an issue, or place secrets in frontend variables.

The callback is `/api/instagram/callback`. For local development, Meta generally needs a public HTTPS callback; a temporary development tunnel can supply one, but its host changes when the tunnel is recreated. Update the backend redirect, Meta configuration, and frontend connect URL together. Do not leave a temporary tunnel hostname in tracked docs or committed config.

## Current implementation boundaries

- The backend generates a random state, stores only a hash server-side, sets an HttpOnly/Secure callback cookie, consumes state once, performs the code exchange on the backend, requests assigned Instagram account IDs, and encrypts the token with Windows DPAPI before saving SQLite.
- Settings returns account metadata/status but not the access token.
- The database currently stores the Instagram account ID and username but does not persist all Meta Unified Login bookkeeping described in Meta's documentation (including business portfolio/configuration identifiers and a refresh lifecycle).
- Real OAuth connection has not been verified for this release. Do not claim a connection until Settings shows it after a real flow. The external scheduler has a separate browser session and does not use this OAuth token.

For UI flow and current limitations, see [Instagram integration](instagram-integration.md). This project provides no Meta app credentials or permission grants.
