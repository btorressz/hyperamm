# Phase 20.6 Market Explorer acceptance

Remote `main` and the local checkout matched at `b3ec445c75a8ac537d42f21788c8a4616279bd16` before development. The first-parent changes and acceptance records for PRs #116, #117 and #118 established the discovery, capability and scoped PAPER contracts. PR #118 reported 4,590 backend passes, 975 frontend passes and three subsequently added backend cases that passed separately. Those counts are historical. [Discovery acceptance](PHASE20_0_1_ACCEPTANCE.md) · [Capability acceptance](PHASE20_2_3_ACCEPTANCE.md) · [Scoped PAPER acceptance](PHASE20_4_5_ACCEPTANCE.md)

## Search and evidence coverage

| View | What the reported count covers |
| --- | --- |
| Namespace inventory | Retained Core and HIP-3 identities, including provider positions and conflicts. With incomplete inventory, the complete namespace total is unknown. |
| Selected namespace | Retained metadata matches after canonical coin or instrument search, exact identity lookup, listing, qualification, explicit trading state, payoff or lifecycle filters. The original scope count and the visible page count stay separate. |
| Retained scopes | Currently usable, already-qualified namespace generations under the retained inventory. The response lists the scopes searched. A newly acquired or retired scope can change that set and retire its cursor. |
| Page observations | Up to 12 visible selections in one explicitly requested context batch. Details can keep one explicitly selected book and its context while the results move to another page. |

Search is case-insensitive. Exact identity retains the canonical network, type, DEX and case. Metadata order uses canonical identity or the selected numeric field with a stable identity tie-break. Cursor v1 continues to serve the unfiltered canonical view. Cursor v2 authenticates the normalized query and original continuation bindings. The longest tested v2 token was 480 characters against the existing 512-character limit. Filtered zeroes describe available evidence within the reported scope. [Discovery architecture](PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md) · [Search fixtures](../backend/tests/test_phase206_market_search.py)

The Explorer retains bounded immutable React Query pages and resets cursor history with the query. Desktop uses a semantic results table and compact widths use cards. Starter shows core identity and evidence, Pro expands comparable page metrics, and Institutional exposes additional source and capability evidence. The selection stays bound to its original generation and row identity. Restart retires stale views. [Explorer and results](../frontend/src/components/markets/MarketExplorer.tsx) · [Scoped query hook](../frontend/src/hooks/useScopedMarketPages.ts)

## Observations, lifecycle and PAPER

- Scoped IDs and metadata fingerprints bind each public observation. Context and selected book retain independent source clocks and field quality. One-sided books retain their qualified side. Mark and day notional retain reported quote denominations. Base-unit open interest is an instrument quantity. Financial ordering applies to the current observed page in a single namespace, using as-reported numbers and leaving unavailable or expired values at the end. [Observation architecture](PHASE20_CAPABILITY_AND_OBSERVATION_ARCHITECTURE.md)
- Details exposes the five independent capability decisions, precision, provider-local index, trading evidence, lifecycle, context and book provenance. Lifecycle changes come from the retained discovery owner. The first capture establishes its comparison baseline. Delisting requires explicit source evidence. Collateral and margin remain qualified separately and the operator can explicitly resolve the selected profile. [Scoped discovery owner](../backend/app/market_data/market_universe_discovery.py) · [Capabilities](../backend/app/market_data/market_capabilities.py)
- Open Research hands the selection and current observation snapshot to the existing Generalized PAPER workspace. The operator prepares the hypothetical reference and scenario, chooses Constant Product or Concentrated Liquidity, checks eligibility and submits explicitly. Admission applies to the scenario that was checked. Historical receipts remain inspectable through the existing journal even after a generation retires. Recovery review continues to block new provider acquisition and simulation. [PAPER architecture](PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md) · [Recovery acceptance](PHASE19_ACCEPTANCE.md)

## Resource verification

The deterministic backend large-universe fixture traversed 71 namespaces and 4,615 distinct canonical instruments. It deliberately acquired each scope once for 72 provider calls including inventory. Retained namespace, selected-market and cross-scope searches added zero calls. Retained traversal, exact identity and scope coverage were checked independently from the legacy catalog capacity guard. [Large-universe fixture](../backend/tests/test_phase20_scoped_discovery.py)

| Browser workload | Measured fixture traffic |
| --- | --- |
| Initial qualification | One inventory and one Core metadata call. Namespace search and traversal held the total at two. |
| Large namespace | The explicit selection added one metadata call for 132 retained markets. Case-normalized and exact searches, filters, metadata sorting, paging and cache eviction tests held the total at three. |
| Retained scopes and modes | The cross-scope search, mode switches and opening PAPER from the refreshed selection each added zero upstream calls. |
| Page and selected observations | Three context-only API batches selected 11 listed rows each. Twelve selected API requests asked for one book apiece. With cache reuse the fixture recorded five context and six book calls overall. Consecutive explicit selected refreshes added one and zero provider calls. |
| Complete Explorer-to-PAPER sequence | 16 namespace GETs, 39 market-page GETs and 15 scoped observation POSTs, with zero legacy catalog GETs. The fixture recorded 17 total provider operations, including one explicit collateral lookup. PAPER performed four handoff profile requests, three presets, three policy previews, three eligibility requests and two explicitly submitted simulations. |

Default bounds are 900 provider weight per rolling minute, three discovery workers, six admitted scoped acquisitions, 48 waiters, 16 retained scoped generations, 12,288 retained records and 100 records per discovery page. Observation admission still allows 13 selections, three active acquisitions, 24 cache entries, 24 starts per minute and a six-second deadline. The existing 15-second cache, five-second explicit refresh cooldown and separate context and book freshness checks remain in effect. PAPER keeps two active and four admitted preflight calls and one simulation slot. [Discovery bounds](PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md#resource-bounds-and-compatibility) · [Observation and PAPER bounds](PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md#resource-limits-and-follow-up)

## Controlled financial parity

The published probes ran from separate frozen-main and candidate worktrees in one CPython 3.12.14 dependency environment. All captures matched byte for byte and reproduced the predecessor hashes.

| Capture | Coverage | SHA-256 |
| --- | --- | --- |
| Standard Generalized PAPER | 38 comparison pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 comparison pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL and portfolio | 39 datasets | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

[PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Replay probe](../backend/tests/phase166a_parity.py)

## Local verification

| Check | Executed result |
| --- | --- |
| Full backend | 4,610 passed in 1,039.71 seconds with zero failures, errors or skips. Eight warnings covered three worker imports of the Starlette TestClient deprecation, three Pydantic instance-field deprecations, one scikit-learn deprecation and one intentional malformed-serialization fixture. |
| Focused retained search and scoped discovery | 35 passed with one existing Starlette TestClient deprecation. |
| Scoped observation, provider resources and PAPER compatibility | 147 passed in 31.83 seconds with one Starlette TestClient deprecation. Covered independent clocks and selected books, both curves and scoped financial inputs, explicit worker admission and receipt recovery after retirement and backup restore. |
| Frontend | 979 tests passed in 28.92 seconds with zero failures, cancellations or skips. Locked npm install, TypeScript typecheck and production build passed. npm reported the existing esbuild install-policy notice. The unit suite reported the Zustand storage notice. Vite reported the existing React Query directive and chunk-size notices. |
| Phase 20.6 Chromium | 15 workflows, 11 viewport measurements, seven axe scans and actual 200% zoom. Included both explicit PAPER runs with distinct results, late request rejection, visibility and cache cleanup, explicit selected refresh, generation restart and restored receipts. Zero page errors, automated violations or manual findings. |
| Phase 18.7 Chromium | 14 workflows, 39 route and mode checks, 71 viewport measurements, 26 axe scans and actual 200% zoom passed. Zero page errors and automated violations. The legacy large-catalog fixture mounted 12 cards at a time for 2,006 records. |
| Audit 4.0H-D Chromium | Seven workflows, five viewport measurements, two axe scans and actual 200% zoom passed. Zero page errors, automated violations or manual findings. Covered legacy off-page Details, provider rate limiting, stale evidence and late response retirement. |
| Phase 19.4 Chromium recovery | 11 workflows passed. Scoped discovery and both search modes stayed disabled, selected observation POST returned 403 and historical inspection and emergency Kill worked. Five widths and actual 200% zoom had no overflow. One axe scan recorded zero violations or manual findings. Zero page errors. |

Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1 covered 320, 390, 768, 1,024, 1,440 and 1,920 CSS pixels. At 200% browser zoom, the 1,440-pixel viewport measured 720 CSS pixels with device pixel ratio 2 and a document width of 720. The desktop fixture mounted up to 12 market rows per page, including a 132-record namespace, and used keyboard focus to navigate Details. The harness simulated a hidden document to check refresh suppression. The Vite proxy logged four terminal WebSocket resets while the scoped workflow ran. [Scoped Chromium harness](../frontend/tests/browser-phase2001.py) · [Recovery harness](../frontend/tests/browser-phase194.py)

The full backend used CPython 3.12.14 with `python -m pytest -n 3 --dist loadfile -q -rs --tb=short` and a JUnit report. The frontend used Node 24.22.3 and npm 11.19.1 for `npm ci`, `npm run typecheck`, `npm test` and `npm run build`.

Preliminary browser runs caught a development-server reload, a missing selected observation refresh action, keyboard focus modality, an observation that expired during screenshots, and a race reading a successful run response after navigation. The final harness disables hot reload, drives actual Tab navigation, explicitly refreshes selected evidence before handoff and records the response before releasing it to the UI. [Desktop table](acceptance/phase206/market-results-1440.png) · [Mobile cards](acceptance/phase206/market-results-390.png) · [Selected evidence](acceptance/phase206/selected-market-1440.png) · [PAPER workspace](acceptance/phase206/scoped-paper-1440.png)

The Phase 18.7 rerun reproduced the seven manual contrast entries and two Replay table entries. Six contrast entries pointed to the same decorative mobile navigation icon and one pointed to the shared market title. Chromium computed ratios of 13.58:1 for the icon at 390 pixels and 15.04:1 for the title at 1,440 pixels against their inherited backgrounds. The two table entries point to the Replay book at 390 and 1,440 pixels. Firefox, Safari, physical devices and manual assistive technology remain unverified. [Phase 18.7 evidence](acceptance/phase187f/browser-matrix.json) · [Phase 18.7 harness](../frontend/tests/browser-phase187.py)

Phase 20.7 owns repeatable official provider verification and the wider coverage matrix. Phase 22 owns signed venue acceptance. Fixture counts and simulated results describe their recorded inputs and scope.
