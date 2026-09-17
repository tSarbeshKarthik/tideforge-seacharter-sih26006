# SIH external demonstration

## Supported environment

Python **3.12.10** (exact patch required by frozen research manifests); Node **24 LTS** (verified 24.20.0), npm 11 (verified 11.19.0). macOS / Linux. Windows may use the equivalent venv activation and environment assignment. Routing uses SCGraph 3.4.1 with C++ acceleration disabled. The dependency lock contains no private data or model artifacts. On x86 only, set the NumPy execution flag below before starting Python: x86 SIMD partitioning can change floating-point tail-reduction order and therefore full-output hashes. This selects the portable partition path without changing formulas, seeds, scenarios, or frozen expected values. The demo launcher supplies this default on x86; separate x86 processes and verification must export it. Leave this x86 flag unset on ARM, where those dispatch targets do not exist.

From a clean checkout:

```sh
python3.12 -m venv services/intelligence/.venv
. services/intelligence/.venv/bin/activate
case "$(uname -m)" in
  x86_64|amd64) export NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4 ;;
esac
python -m pip install -r services/intelligence/requirements-routing-build.lock
SKBUILD_CMAKE_ARGS=-DSKIP_CPP_BUILD=ON python -m pip install --no-build-isolation -r services/intelligence/requirements-demo.lock
python -m pip install --no-deps -e 'services/intelligence[dev]'
npm ci
npm run verify
```

## Jury startup

With the venv active, run **`npm run demo`**. This launches backend on `127.0.0.1:8000` and frontend on `127.0.0.1:3000`. Open `http://localhost:3000`. Ctrl+C stops both processes. The launcher forces **DEFAULT GOVERNED MODE**, never silently enabling v8 or v6.4. Copy `.env.example` to `.env` only when configuring optional private adapters or a durable ledger location.

1. Open Freight Forecast or Mission Control. Operator planning is the default.
2. Enter cargo, geography, dates, classes, grid and explicit risk weight; check readiness.
3. Read each evidence gate. No approved commercial route-rate model is bundled: MODEL REQUIRED / BLOCKED is correct.
4. Evaluate a plan or evaluate and save its decision record. A blocked assessment can still have a durable receipt.
5. Inspect candidates/constraints, Charter Decision, War Room and Intelligence. Missing values remain unavailable.
6. Click **Load TF-RC01 Reference Demo** for the frozen, labelled synthetic presentation. The reference snapshot remains usable without the backend. Optional live API failures are shown separately.
7. Research / evidence displays archived index evaluation separately; it cannot become a commercial USD/MT forecast.

Advanced inputs use the JSON schema linked in the form (`/v1/product/schema`), with full examples in `docs/domain/external-planning-v2.md`. Operational observations and offers need authentic provenance and rights. Tests contain synthetic fixtures and must not be used as operational inputs.

## Separate production processes

```sh
# Terminal 1, venv active; export environment variables from your deployment secrets manager.
case "$(uname -m)" in
  x86_64|amd64) export NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4 ;;
esac
cd services/intelligence
python -m uvicorn main:app --host 127.0.0.1 --port 8000
# Terminal 2, repository root
npm run build
npm run start --workspace=apps/web -- --hostname 127.0.0.1 --port 3000
```

Keep the repository reference-data tree with the deployment; do not deploy an isolated Python wheel without its reference assets. No runtime path references the author's home directory. The web proxy defaults to loopback; configure `TIDEFORGE_INTELLIGENCE_API_URL` for separate services. `GET /health` checks service liveness; `GET /v1/product/sources` checks source categories, and POST readiness checks actual scope. Liveness does not imply model or execution readiness.

## Storage and access boundary

Set `TIDEFORGE_LEDGER_PATH` to an **absolute path on a private persistent volume** for deployments. Default direct-service path is `.local/decision-ledger.sqlite3` relative to the service working directory; the demo launcher explicitly uses repository-root `.local/`. SQLite WAL + FULL synchronous transactions append immutable receipts; triggers reject UPDATE/DELETE. Mount writable storage, use a dedicated service account and restrictive file permissions, back up SQLite using its online backup facility, and retain WAL files consistently. Never serve this directory as static web content. A lost ephemeral container volume is not durable deployment storage.

Receipts contain plan/request IDs, input/output/evidence/model fingerprints, engine versions, scenario identity/seed/count, readiness, aggregated recommendation and timestamp. They do not duplicate original fixture rows, vessel inputs or private file paths. Reads verify receipt integrity. Replay is a read of the recorded outcome; independent recomputation requires the original authorized inputs and matching dependencies. SHA-256 integrity is not a digital signature against a malicious database administrator.

`POST /v1/planning/commit` computes and atomically persists; persistence failure returns 503 with `durable: false`. `/procurement-plan` and `/scenario-analysis` are explicitly uncommitted computations. GET records is capped at 50 (UI 10); plan ID lookup returns the most recent receipt. There is no deletion API.

The public web app has **no enterprise user identity or tenant isolation**. Host behind an authenticated reverse proxy / organization gateway and enforce user access, CSRF policy, rate limits, TLS and network restrictions there. Do not expose an anonymous Internet deployment containing private procurement records. Optional `TIDEFORGE_API_KEY` protects all `/v1/` backend paths and is forwarded only by the server-side web proxy. It does not authenticate web users; never put it in `NEXT_PUBLIC_*`. Health is public and non-sensitive. Run one backend worker for the documented two-in-flight computation bound; configure gateway concurrency limits if scaling workers.

Backend limits: 1 MiB streamed payload, 10-second upload deadline, two concurrent `/v1/` requests per worker; typed scenarios 20–20,000, vessels ≤20, alternative routes ≤20, loading dates ≤30, review dates ≤10, offers ≤10, fixation fractions ≤11, voyages ≤12, horizon ≤730 days, search states/evaluations ≤100,000 and solver budget ≤120 seconds. Quantity enumeration has an explicit grid bound. The proxy times out after 130 seconds and browser after 135 seconds. Disconnects do not cancel a synchronous solver; its own budget remains authoritative. Use gateway request deadlines/resource quotas in shared deployments.

## Private data and model governance

Optional `TIDEFORGE_ROUTE_RATE_DATASET`, `TIDEFORGE_ROUTE_RATE_REGISTRY` and `TIDEFORGE_PLANNING_EVIDENCE` refer to administrator-installed, schema-validated evidence. Keep these files outside public/static paths and Git. Rights, point-in-time boundaries, source lineage and promotion gates still apply. No trained commercial model is installed by setup.

Private internal artifacts remain under ignored `data/incoming/internal_models/`; this release does not recover or promote canonical v8. For a separate, explicitly authorized **research** session only, start the backend manually with `TIDEFORGE_INTERNAL_ML_MODEL=v64` and existing approved private inputs. H14 remains the governed historical baseline path; internal model failure stays fail-closed under existing governance.

## Verification

```sh
npm run verify
python -m pip check
npm audit --audit-level=moderate
npx playwright install chromium
npm run web:e2e
```

CI repeats this public-repository path without private model/data assets. Browser tests use dedicated loopback ports 3100/8100 and an ignored test ledger. They test real API blocked behavior, explicit reference loading, accessibility, responsive layouts and request races; they do not claim market-model accuracy.

Set `TIDEFORGE_WEB_ORIGIN` to the exact public HTTPS origin in a gateway deployment. Without it, the planning proxy checks the browser Origin host against the incoming Host header, supporting both localhost and loopback demonstration URLs. The gateway must validate/overwrite forwarded host headers. This check supplements authentication; it is not user identity.
