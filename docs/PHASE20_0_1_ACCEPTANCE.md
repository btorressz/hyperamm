# Phase 20.0 and 20.1 acceptance

Frozen `main` is `57b5b57f56f92215f174522b2eec7c2ded8e3ac0`, the merge of PR #115. The implementation review used the Phase 18 discovery and financial contracts, Audit 4.0H-A through H-D, and the durable-state owners and integration changes in PRs #110–#115. The predecessor reported 4,435 backend tests, 969 frontend tests and four byte-identical financial captures at its own acceptance cutoff. [Phase 19 acceptance](PHASE19_ACCEPTANCE.md) · [Phase 20 architecture](PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md)

## Discovery and admission boundaries

- The existing discovery owner captures the inventory independently of full catalog qualification. Core and named HIP-3 scopes are selected by network and DEX. Continuation pages use the retained generation. Expiry and eviction require an explicit restart.
- Scoped evidence covers namespace identity and listing metadata. Optional financial and trading-state fields retain their source uncertainty. Existing market summaries, risk evidence, asset-policy and PAPER admission, and advisory agents require the authoritative catalog and use the established source checks.
- Recovery review disables the discovery transport at the lifespan owner. The existing process-death fixture checks all three scoped endpoints with that owner disabled, SDK construction trapped, and the existing recovery, receipt and emergency Kill checks active.
- Scoped reads share the rolling Hyperliquid provider budget and measurement path. The only provider operations introduced by the scoped discovery flow are public `perpDexs` and scoped `meta` reads. Official verification and fixture traffic are recorded independently.

## Deterministic fixture measurements

| Fixture | Observed result |
| --- | --- |
| Large traversal | 71 namespaces and all 4,615 canonical instruments traversed exactly once, across 72 provider calls. The owner retained 16 scoped namespace generations and 1,040 rows at the end. |
| Retention | The record-cap fixture reached 12,288 retained rows. Eviction retired the oldest scope and its continuation required restart. |
| Concurrent acquisition | Peak of three simultaneous provider sends and six distinct admitted scope acquisitions. A canceled queued acquisition made zero provider sends. |
| Shared admission | Budget exhaustion, HTTP 429 and cooldown were exercised through the existing HTTP transport and rolling coordinator. Continuations reused retained evidence. |
| Lifecycle and legacy binding | Material precision, index, collateral, margin and listing changes were detected. Failed scopes and missing rows supplied incomplete evidence. The concurrent-refresh fixture rejected publication of an older conflicting research binding. |

[Capacity and safety fixtures](../backend/tests/test_phase20_scoped_discovery.py) · [Metadata lifecycle fixtures](../backend/tests/test_phase2001_metadata_lifecycle.py)

## Local regression and browser checks

The complete candidate backend suite passed 4,473 tests in 864.52 seconds with zero failures or skips. It used CPython 3.12.14 and `pytest -n 3 --dist loadfile -q -rs --tb=short` on Linux. Frozen main ran `pytest -q -rs --tb=short` in the same environment, with 4,434 passed, one HEAD fallback failure and zero skips in 2,380.25 seconds. Six baseline warnings covered the Starlette TestClient deprecation, three advisory-test Pydantic deprecations, one deliberate malformed portfolio serializer warning and a scikit-learn deprecation. The candidate reported eight warnings because each of its three workers imported TestClient.

The candidate wheel built and passed a DEMO lifespan smoke from outside the checkout. Health, the disabled scoped endpoints, HEAD rejection and graceful shutdown passed, and `pip check` found no broken requirements.

The focused backend run passed 130 tests with one Starlette TestClient/httpx deprecation warning. It covers the scoped owner, metadata lifecycle, API compatibility, shared provider admission and predecessor discovery and financial metadata tests. A final focused run passed 57 tests with the same warning after adding the process-restart cursor case.

The locked frontend install, typecheck and Vite production build passed. The frontend suite passed 972 tests with zero failures or skips, compared with 969 on frozen main. Vite repeated the existing React Query directive and chunk-size warnings. npm repeated the esbuild install-script notice.

Chromium 156.0.8078.79 with Playwright 1.62.0 and axe-core 4.11.1 passed three scoped Explorer workflow groups at 390 and 1,440 CSS pixels. The checks covered Core continuation through an empty filtered view and final page, selected Details across pages, partial inventory, continuing across namespace pages, isolated provider failure, late request retirement and restart in the three experience modes. Both scoped accessibility scans, browser page-error tracking and request write tracking were clear. The recovery suite passed 11 workflows, including the scoped transport guard and suppression of the Explorer in read-only review. The existing 10 recovery groups passed on frozen main. [Scoped browser harness](../frontend/tests/browser-phase2001.py) · [Recovery browser harness](../frontend/tests/browser-phase194.py)

The existing Phase 18.7 Chromium harness passed 14 groups, including the Generalized PAPER handoff, asset-aware PAPER, Portfolio, Replay, all 13 terminal routes in three modes and actual 200% Chromium zoom. Its 71 viewport checks and 26 automated accessibility scans passed. Audit 4.0H-D passed seven workflows for selected Details, observed funding, request retirement and provider failure. It retained the 13-key summary selection bound. Both completed runs recorded zero page errors and zero automated accessibility violations. Earlier compatibility attempts exposed a missing research-catalog selection after remount and an expiring fixture during mode switches. The final harness opts into the research catalog and uses a fresh fixture window before the PAPER handoff. [Phase 18.7 and H-D harness](../frontend/tests/browser-phase187.py)

The fresh dependency resolution included FastAPI 0.170.4. Its automatic HEAD fallback invoked the frozen discovery GET handler and reproduced an existing test's expected-405 failure. The candidate returns HTTP 405 before provider admission on legacy and scoped discovery HEAD requests. The route schemas retain their explicit GET operations. [HTTP compatibility tests](../backend/tests/test_phase181_market_universe_api.py)

## Controlled financial comparison

All four candidate files matched frozen main byte for byte. Both trees used the published capture utilities with fixed inputs, clocks and the same Python environment. The standard and asset-aware probes serialize the complete captured receipts and results. The native probe binds 39 datasets and three BTC/ETH/SOL market results with portfolio evidence. The Replay utility covers 16 cases. [PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Replay probe](../backend/tests/phase166a_parity.py)

| Capture | Scope | Published digest reproduced by the frozen baseline |
| --- | --- | --- |
| Standard Generalized PAPER | 38 comparison pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 comparison pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native PAPER and portfolio | 39 datasets and BTC/ETH/SOL | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` (combined evidence digest) |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

## Official public provider verification

The read-only check ran on December 29, 2026 from 23:45:43 to 23:45:48 UTC. It exercised the three discovery routes against the official transport under one shared process budget. Seven public Info calls each charged 20 weight, for a measured rolling peak of 140 against the default process ceiling of 900. Every attempted upstream operation returned HTTP 200 and passed the bounded JSON transport. Core continuation pages and four individual metadata lookups used cached scope evidence without further sends.

| Network | Requests and weight | Inventory and qualification |
| --- | --- | --- |
| Mainnet | One `perpDexs`, two scoped `meta` and one Core `metaAndAssetCtxs`. Weight 80. | Inventory enumerated 11 validated entries. Metadata qualified 235 Core records and the sampled builder market `abcd:USA500` at local index 0. The separate Core context check observed 235 metadata rows and 235 positional contexts. |
| Testnet | One `perpDexs` and two scoped `meta`. Weight 60. | The provider returned 301 inventory entries. One entry failed identity validation. The first page returned 50 rows and a continuation with an unknown total and partial inventory evidence. Metadata qualified 213 Core records and the sampled builder market `KNETIQ:kHYPE` at local index 0. |

Qualification counts describe metadata for the observed scopes, including any retained delisted records. The check covered one builder scope per network. Bulk metadata, category, DEX status and DEX limits were reviewed against the official docs, with deployed compatibility left open. Wider coverage and repeated availability require separate observation. [Provider contracts](PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md#official-provider-contracts)

## Scope of follow-up

Phase 20.2 can use the same qualified metadata identities to define capabilities by provenance and freshness. Phase 20.3 can use existing observation owners to bind additional quote, funding and other market context to supported scopes. Phase 20.7 owns the timestamped provider coverage report. Signed venue readiness has a separate Phase 22 gate.
