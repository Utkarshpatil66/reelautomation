# Open-source readiness review

Audit prepared: 2026-12-04 (Asia/Kolkata). This report is a pre-publication review. **Nothing has been pushed to GitHub, and no repository has been made public.**

## Completed in this preparation

- Replaced the Create Next App placeholder README with project-specific setup, architecture, status boundaries, workflows, prerequisites, and troubleshooting.
- Added `PROJECT_ARCHITECTURE.md` with a Mermaid diagram and storage/status boundaries.
- Added the requested `docs/` guides, screenshot checklist, contribution/security/community files, changelog, issue/PR templates, and Windows CI workflow.
- Expanded `.gitignore` to exclude all `backend/data/` runtime data, local environment files, logs, SQLite, media, Python/Node build outputs, and keys while keeping safe `.env.example` files and source/migrations trackable.
- Replaced only the sample Meta account name in `backend/.env.example` with a safe placeholder and documented missing optional settings.
- Changed `.env.local.example` to the loopback IPv4 API base and documented that it is public/build-time configuration.
- Scanned reachable Git refs and the working tree for common credential assignments, credential-bearing URLs, and token patterns. No actual credential/token pattern was found. The credential-shaped matches in examples/history are an empty secret field and an obvious placeholder.
- Confirmed `.env.local` and `backend/.env` exist locally but are excluded from Git. Their values were not printed or copied. Runtime `backend/data/` includes database/job/media/branding/log paths and is excluded in full.
- Reviewed direct npm and Python dependency metadata, public assets, the external scheduler boundary, and installer licensing metadata; see `THIRD_PARTY_LICENSES.md`.
- Added CI for frontend lint/tests/build and backend compile/tests with mocked integrations and no real Meta credentials.

## Findings and release blockers

1. **Existing Git author metadata contains a personal email address.** The one current commit is a Create Next App starter commit authored with a personal address. This address is not repeated in new docs, but pushing a commit whose history includes it would expose that address. Recommended: after approval, create a clean root commit on `main` with a privacy-preserving GitHub noreply identity; do not rewrite or force-push any remote history.
2. **A Codex capture ref exists locally.** It is not the current `master` branch. It contains a snapshot of the app and a generated `backend/data/meta_scheduler_jobs` JSON file. The data tree is now ignored. Publication should push only the reviewed `main` branch, never use `--all`/`--mirror`, and should not publish internal `refs/codex/*` references.
3. **No GitHub CLI or remote is configured.** `gh` is not installed and this checkout has no Git remote. A public web search did not identify a repository belonging unambiguously to this project, but without an authenticated owner identity the exact `ReelAutomation` repository cannot be verified. After the owner authenticates/configures GitHub, inspect the exact target repository before creating anything.
4. **Copyright holder is not yet confirmed.** `LICENSE` is prepared as MIT for “ReelAutomation contributors”; the project owner should confirm that they control the rights to all original code and agree to license it before publication. The license applies only to original project code, not dependencies/assets.
5. **Installer redistribution needs additional license review.** The Windows standalone Next bundle contains `sharp`/`@img/sharp-win32-x64` with a declared Apache-2.0 AND LGPL-3.0-or-later license; MPL and CC-BY dependencies are also present. The current build includes Electron/Chromium and Python notices, but compliance for all bundled binary dependencies (including source/relinking obligations) has not been established. Do not publish the installer until this is resolved. See `THIRD_PARTY_LICENSES.md`.
6. **Meta OAuth is not verified live.** Code and mocked tests exist, but successful account authorization has not been confirmed in this release. Token lifecycle metadata/refresh handling is incomplete. Keep the feature labelled experimental/unverified.
7. **Live publishing has not been verified.** The scheduler is a separate Playwright CLI and account/session. Dry-run behavior is tested; no claim is made that a live scheduled Reel has been confirmed. Do not describe this as direct Meta Graph API publishing.
8. **Screenshots are missing.** Provide reviewed, privacy-safe screenshots listed in `docs/screenshots/README.md` before promoting the repository.
9. **Python requirements are ranges, not a lock.** Reproducible installation can vary over time. A pinned constraints/lock file is recommended before tagging a public release.
10. **No account contact/reporting channel is configured.** Enable GitHub private vulnerability reporting and name maintainers after repository creation.
11. **The source has a brand-specific default account name.** Existing template, caption, and OAuth defaults reference the project's current public brand. This is not a credential, but confirm that this brand identity is intended for a public fork or make the defaults configurable before publication.

## Security audit summary

- Real local `.env` values were not displayed or committed. `.env`, `.env.local`, and environment variants are ignored; safe examples are allowed.
- The OAuth diagnostic logger is designed to log safe event/status identifiers rather than codes, tokens, cookies, state, or full request URLs; tests cover this property.
- SQLite, scheduler checkpoint/job JSON, OAuth diagnostics, local logs, uploads, renders, branding files, temporary analysis frames, and app profiles are runtime data and ignored.
- The current history scan found no actual App Secret, access/refresh token, API key, credential-bearing URL, or JWT matching the audited patterns. The public commit history has one starter commit; its author email is a privacy finding above.
- This was a source/configuration audit and pattern scan, not an independent penetration test or a guarantee against every secret format.

## Publication plan after owner approval

1. Obtain confirmation of MIT copyright ownership and a privacy-preserving Git commit identity.
2. Resolve installer license obligations and add/verify all redistributable notices/source offers.
3. Add sanitized screenshots if available; verify their metadata/content.
4. Authenticate to GitHub, verify whether the exact owner repository already exists, and inspect it without overwriting.
5. Prepare a clean `main` root commit from the reviewed files so the personal email and internal Codex refs are not published.
6. Review staged file names and secret scan, show final README and repository settings, then ask for explicit publication approval.
7. Only after that approval, create or update the intended public GitHub repository and push `main`; never force-push an existing remote.

## Proposed repository settings

- Name: `ReelAutomation`
- Description: `Open-source AI-powered Instagram Reel automation platform for analysing, approving, scheduling and publishing short-form video content.`
- Visibility: Public
- Default branch: `main`
- Topics: `instagram-automation`, `ai-automation`, `instagram-api`, `reels`, `nextjs`, `fastapi`, `python`, `typescript`, `video-automation`, `social-media-automation`, `open-source`
- Private vulnerability reporting: enable after repository creation

## Test status

Testing is recorded in the final preparation report and CI. Live OAuth, external Meta Scheduler login, actual public video acquisition, and real Instagram scheduling are intentionally excluded from CI.
