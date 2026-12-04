# Third-party software and asset notices

Audit date: 2026-12-04. This inventory is based on `package.json`/`package-lock.json`, the installed Python environment, the current Electron package output, and the separate Meta Scheduler checkout. Dependency versions can change as manifests are updated; repeat this audit before each release. The MIT license in this repository applies only to original ReelAutomation code, subject to copyright-holder confirmation, and does not replace upstream licenses.

## Direct Node.js dependencies

| Package | Audited resolved version | License | Use / notice |
| --- | ---: | --- | --- |
| `next` | 16.4.6 | MIT | Web framework; retain upstream copyright/license notice. [License](https://github.com/vercel/next.js/blob/canary/license.md) |
| `react`, `react-dom` | 19.3.0 | MIT | UI framework. [License](https://github.com/facebook/react/blob/main/LICENSE) |
| `tailwindcss` | 4.3.3 | MIT | CSS tooling. [License](https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE) |
| `@tailwindcss/postcss` | 4.3.5 | MIT | Build integration; see package metadata in npm. |
| `lucide-react` | 1.73.0 | ISC | Icon components. ISC notice must be retained. [License](https://github.com/lucide-icons/lucide/blob/main/LICENSE) |
| `electron` | 45.3.2 | MIT | Desktop runtime; generated app output includes Electron and Chromium notices. [License](https://github.com/electron/electron/blob/main/LICENSE) |
| `electron-builder` | 26.18.0 | MIT | Installer packaging tool. [License](https://github.com/electron-userland/electron-builder/blob/master/LICENSE) |
| `eslint` | 9.39.5 | MIT | Lint tooling. [License](https://github.com/eslint/eslint/blob/main/LICENSE) |
| `eslint-config-next` | 16.4.6 | MIT | Next.js lint rules. |
| `typescript` | 5.9.3 | Apache-2.0 | TypeScript compiler; include Apache notices when redistributing the compiler. [License](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) |
| `@types/node`, `@types/react`, `@types/react-dom` | 20.19.43 / 19.3.0 / 19.3.0 | MIT | Type declarations. |

## Direct Python dependencies

The requirements file uses compatible version ranges rather than a complete lockfile. The versions below are the installed versions at audit time; refresh this inventory after dependency changes.

| Package | Audited installed version | License | Use / notice |
| --- | ---: | --- | --- |
| FastAPI | 0.119.1 | MIT | API framework. [License](https://github.com/fastapi/fastapi/blob/master/LICENSE) |
| Uvicorn | 0.54.0 | BSD-3-Clause | ASGI server. Retain BSD notice. [License](https://github.com/encode/uvicorn/blob/master/LICENSE.md) |
| SQLAlchemy | 2.0.57 | MIT | ORM/database toolkit. [License](https://github.com/sqlalchemy/sqlalchemy/blob/main/LICENSE) |
| Pydantic | 2.14.3 | MIT | Validation and serialization. [License](https://github.com/pydantic/pydantic/blob/main/LICENSE) |
| python-dotenv | 1.2.4 | BSD-3-Clause | Local environment-file loader. |
| pytest | 8.4.2 | MIT | Test runner. [License](https://github.com/pytest-dev/pytest/blob/main/LICENSE) |
| HTTPX | 0.28.1 | BSD-3-Clause | HTTP client and tests. [License](https://github.com/encode/httpx/blob/master/LICENSE.md) |
| python-multipart | 0.0.32 | Apache-2.0 | Multipart upload parsing; preserve Apache notices. |
| yt-dlp | 2026.10.21 | The Unlicense | Video acquisition library; retain its license text when distributing it. [License](https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE) |

Transitive Python packages (including AnyIO, Starlette, Pydantic Core, greenlet, and others) carry their own licenses in their installed distribution metadata. The desktop bundle retains the installed Python distribution license directories. Re-audit those files when changing requirements or bundling a new runtime.

## Important bundled/transitive licenses

The current npm lockfile includes optional and production transitive packages with licenses beyond MIT. The Windows standalone Next.js bundle currently includes `sharp` 0.35.5 and `@img/sharp-win32-x64` 0.35.5. The Windows prebuilt package declares `Apache-2.0 AND LGPL-3.0-or-later`; `sharp`'s native libvips dependency is LGPL-licensed. The package metadata does not contain an obvious standalone license text file in the inspected package directory. The lockfile also includes `lightningcss` under MPL-2.0 and `caniuse-lite` data under CC-BY-4.0, alongside MIT, ISC, BSD, Apache, 0BSD, Blue Oak, and other package licenses.

**Binary-release gate:** before distributing an Electron installer, include and verify all required LGPL/MPL/CC-BY notices and provide the corresponding source or an appropriate source offer and relinking/replacement path where required by the exact binaries shipped. The installer currently contains upstream Electron and Chromium license notices and Python distribution licenses; that alone does not settle the `sharp`/libvips obligations. Do not treat this summary as legal advice or as proof that a binary release is compliant. The source repository does not include the built installer (`dist/` is ignored).

The complete resolved dependency graph is recorded in `package-lock.json`. Review each package's license metadata and upstream `LICENSE`/`NOTICE` files before adding or changing dependencies. Preserve applicable copyright and attribution notices in binary redistributions.

## Third-party assets and external tools

- `public/file.svg`, `globe.svg`, `next.svg`, `vercel.svg`, `window.svg`, and the starter favicon are carried over from the Create Next App template. They are not custom ReelAutomation branding. Their source project is [Next.js](https://github.com/vercel/next.js); marks/logos remain subject to their owners' trademark policies. No screenshots are currently included.
- No custom font files, user logo, uploaded video, rendered output, or audio files are intentionally shipped from the source tree. The template editor stores user-provided logo/font files only in ignored runtime storage.
- FFmpeg/FFprobe and Ollama are installed separately by the operator and are not included in this source repository. FFmpeg build licenses depend on the binary distribution and enabled codecs; check that build's notices before redistribution.
- The separate Meta Scheduler project is not copied into this repository or installer. Its inspected package manifest identifies version 1.1.0, Playwright dependency, and MIT license, with attribution to its upstream author/repository in its own package metadata. Configure a local checkout only; do not commit its accounts, browser profile, cookies, screenshots, or session files. Review the external project's current license and source before redistributing that project or a modified fork.
- Meta, Instagram, Facebook, Vercel, and other product names/logos are trademarks of their respective owners. ReelAutomation is not endorsed by Meta.

## Updating this inventory

For each release, record the npm and Python dependency versions, inspect non-permissive/notice-required licenses, inspect the actual installer contents, and verify that the notices/source obligations travel with the installer. Never infer a dependency's license from the ReelAutomation MIT license.
