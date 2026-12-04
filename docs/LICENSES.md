# Dependency and license inventory

| Component | Version tested | License | Use |
|---|---|---|---|
| ngspice | 42 | BSD-3-Clause (core; some optional parts differ, see ngspice COPYING) | External solver, invoked as a subprocess, not bundled |
| Python | 3.13 | PSF | Service runtime |
| FastAPI | 0.165 | MIT | HTTP API |
| Starlette / Uvicorn | bundled / 0.54 | BSD-3-Clause | ASGI server |
| Pydantic | 2.13 | MIT | Schema validation |
| python-multipart | 0.0.32 | Apache-2.0 | Archive upload |
| pytest, httpx | 8.x / 0.27+ | MIT, BSD-3-Clause | Tests |
| React, React DOM | 19.3 | MIT | UI |
| TypeScript | 5.9 | Apache-2.0 | UI build |
| Vite, @vitejs/plugin-react | 7.3 / 5.2 | MIT | UI build |
| Playwright + Chromium | preinstalled | Apache-2.0 / BSD | Browser e2e test only |

Built-in device models are generic educational parameter sets written for this project (MIT).
No vendor models or PDK data are included. User-imported models keep their own source and license
fields, which are shown in the Models screen and in every run manifest.
