# HyperAMM Backend

FastAPI backend for HyperAMM Phases 1–4. It separates normalized market data, AMM mathematics, quote compilation, risk, and execution. The default configuration is `DEMO` market data + `PAPER` execution so no wallet is required.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
pytest
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers --timeout-graceful-shutdown 30
```

Public live Hyperliquid market data can be enabled with `MARKET_DATA_MODE=LIVE`. Signed testnet execution additionally requires `EXECUTION_MODE=TESTNET`, `ENABLE_HYPERLIQUID_TESTNET_ORDERS=true`, and a testnet signing key supplied through environment variables. Mainnet execution is intentionally absent.

### Phase 16.6C.1 local research troubleshooting

For optional historical replay, configure the existing trusted private `HISTORICAL_REPLAY_ROOT` and admit data using the existing secure operator-side importer. The browser cannot upload arbitrary history. The backend's `/api/v1/health` endpoint reports general market/Redis health, **not** per-job research progress or archive authenticity. The frontend preflight/status panels use existing validated dataset metadata and HTTP errors, without guessing ETA, progress or worker cancellation. See [the research UX and local release runbook](../docs/PHASE166C1_RELEASE_UX.md).

Local startup, SIGTERM shutdown, storage admission/failure and Redis outage behavior are tested in [Phase 16.6C.2 acceptance](../docs/PHASE166C2_ACCEPTANCE.md). Redis disabled uses the existing local worker; optional outage reports DEGRADED; enabled research coordination returns 503 during outage; required unavailable Redis prevents startup. Refresh source metadata and submit manually after reconnecting. Browser disconnection does not release admitted worker capacity. Physical Redis integration was blocked in that environment.

### Audit 1.0: dependency hygiene (A1-017)

HyperAMM has no current direct NumPy usage in its runtime, tests, or tooling.
The project intentionally retains `numpy>=2.1,<3` as a direct core dependency
for future quant/research use. This is a project dependency-policy decision,
not a requirement of the current numerical implementation; A1-017's removal
recommendation is deferred. Numerical code continues to use `Decimal` and
Python `math`, including the A1-016 Phase 6 volatility estimator.

NumPy is installed because HyperAMM explicitly declares it. That differs from
a transitive dependency installed to satisfy another package's requirements;
such a third-party requirement alone would not justify a direct declaration.

The scoped compatibility review covered serialization/fingerprint helpers,
legacy PnL and execution-callback adapters, terminal quote aliases, SDK version
support, and the chart compatibility entry point. No additional removal was
justified while preserving the existing domain boundaries and public behavior.


### Audit 1.0: local deployment boundary (A1-009)

HyperAMM currently supports **local, single-operator, research-only** use with
one backend worker. PAPER is the default; TESTNET still requires explicit mode,
order-enable flag and testnet credentials. No mainnet execution is supported.
Bind to loopback, keep the frontend local, and do not expose the backend through
public/LAN interfaces, reverse proxies, tunnels or port forwarding. Remote/public
deployment is unsupported. CORS is browser policy, **not authentication**.

Startup rejects non-loopback `--host`/`--bind` and `UVICORN_HOST`, and worker
counts other than one in `--workers`/`-w`, `WEB_CONCURRENCY` or `UVICORN_WORKERS`.
HTTP and WebSocket requests require a loopback peer, local Host, and local browser
Origin when present; forwarded headers do not grant access. These checks do not
make a loopback proxy or separately launched backend processes supported. Use
one instance only; there is no multi-process coordination. Local Uvicorn reload
remains supported. Starlette's in-process test transport is accepted for tests.

Future remote deployment requires operator authentication/authorization,
request/resource admission, WebSocket client controls, TLS/proxy policy, audit
logging, and a secrets lifecycle before exposure. These are future work, not
features provided by this hardening.

### Audit 1.0: terminal publisher (A1-010)

One runtime publisher observes terminal state on a one-second cadence, caches
and serializes the latest `phase12-v1` snapshot, and fans it out read-only.
Readers never observe domain state or advance sequence/history/events.
Each client has a one-slot queue: newer snapshots replace pending older ones.
At most 32 terminal clients may subscribe; sends time out after five seconds,
and disconnects cancel tasks and release subscriptions. Sequence gaps can reflect
coalescing, not missing trades. Process/session identity and history/event APIs
retain their existing contract. Before the first publication, readers wait for
the publisher; a domain change appears on its next publication.
