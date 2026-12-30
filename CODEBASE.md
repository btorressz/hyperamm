# HyperAMM — Codebase & Repository Guide

Phase 21 reuses `backend/app/portfolio_research/` for generalized portfolio previews and coordinated runs. `generalized_preview.py` binds retained sources and `execution.py` checks them at admission. `generalized_execution.py` coordinates the frame stages exposed by `simulation/engine.py`. `generalized_execution_verification.py` reconciles the preserved PAPER ledger and quote decisions offline for the existing research journal. [Phase 21 architecture](docs/PHASE21_PORTFOLIO_AND_RISK_MODEL.md)

Phase 21.6 acceptance utilities consume the existing API, worker and journal outputs in `backend/tests/`. The independent accounting probe checks retained orders, fills, ledger events and native/reporting balances using Decimal booking and exact-ratio expectations. The institutional UI applies separate client-side presentation and workload guards. [Acceptance and reproduction](docs/PHASE21_ACCEPTANCE.md)

The explicit generalized stress route dispatches one job through the same worker. `generalized_stress.py` binds both executions to one preview and checks their shared pre-shock history. `generalized_stress_scenarios.py` regenerates transformed scoped inputs for both live research and offline verification. `generalized_stress_finance.py` projects retained ledgers and portfolio risk, and `generalized_stress_agents.py` projects the existing supervisory and advisory evidence. The Phase 19 journal owns durable comparison verification and readback.

`generalized_authorization.py` reconstructs the full authorized quote ladder from retained economics and compact metadata. `generalized_agent_authority.py` matches bounded recommendation material to the existing supervisor fingerprint. The portfolio verifier uses the scenario compiler, accounting service, local firewall, market risk evaluator and quote reconciler to check the original modeled frame. `recovery/receipts.py` binds the evidence version when admitting a durable result. [Checkpoint evidence](docs/PHASE21_3_4_ACCEPTANCE.md)

Phase 20.0 and 20.1 reuse `MarketUniverseDiscovery` for both authoritative research catalogs and read-only namespace browsing. `market_universe_scopes.py` defines versioned page and generation evidence. The existing API router exposes `GET /market-universe/namespaces`, `/market-universe/markets` and `/market-universe/metadata` under `/api/v1`. Market Explorer binds continuation requests to retained snapshots. The lifespan owns transport, budget and shutdown for both discovery paths. [Phase 20 architecture](docs/PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md)

Phase 20.2 and 20.3 derive current capability decisions in `market_capabilities.py`. The same `MarketSummaryObservations` owner supports authoritative-catalog summaries and separately versioned scoped contexts and books. The existing Explorer Details panel uses the scoped POST for the selected market. [Capability and observation architecture](docs/PHASE20_CAPABILITY_AND_OBSERVATION_ARCHITECTURE.md)

Phase 20.4 and 20.5 add the selected-market evidence contract in `market_data/scoped_paper_evidence.py` and editable research defaults in `simulation/asset_presets.py`. `market_universe_discovery.py` resolves the scope and `api/market_universe.py` passes it to the existing generalized PAPER admission and worker. `recovery/receipts.py` validates accepted scoped inputs offline. [Scoped PAPER architecture](docs/PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md)

Phase 20.6 applies search, metadata filtering and ordering to retained discovery records before slicing pages. `useScopedMarketPages.ts` owns frontend query identity, cursor history and restart. `useMarketSummaries.ts` owns bounded page and selected observations. `MarketExplorer.tsx` presents coverage and results beside the selected evidence and keeps the existing research-market handoff. [Explorer acceptance](docs/PHASE20_6_EXPLORER_ACCEPTANCE.md)

Phase 20.7 adds explicit offline acceptance entry points under `backend/tests`. The bounded market coverage probe calls the existing discovery, observation and PAPER owners. The fixed-input scoped compatibility probe exercises both curves and journal readback. [Coverage and reproduction](docs/PHASE20_PERP_COVERAGE_MATRIX.md) · [Owner crosswalk](docs/PHASE20_MARKET_ACCEPTANCE.md)

Phase 19.4 adds local maintenance through `app.recovery` and a redacted `GET /api/v1/recovery/status`. Backup holds the original directory leases in research, venue, historical order. Immutable readers share the existing schema, event-chain and historical-vault validators. Phase 19.5 checks overlapping roots before opening active stores. Read-only review can reopen staged evidence after an original volume is lost. The health API reports review mode independently of the storage scan, and the terminal uses it to present restored evidence and emergency Kill. [Phase 19 acceptance](docs/PHASE19_ACCEPTANCE.md)

## Phase 19.1 implementation map

| Entry point | Responsibility |
| --- | --- |
| `backend/app/config.py`, `main.py` | Optional `RESEARCH_STORE_ROOT`, off-loop recovery, admission and shutdown after the worker drains |
| `app/simulation/executor.py`, `service.py`, `engine.py` under backend | Existing single worker, capture of proposal provenance and shared engine identity calculation. The optional Redis wrapper still owns its lease. |
| `backend/app/local_directory.py`, `app/recovery/files.py` | Descriptor walk shared with the import path, private storage checks, writer lock and no-clobber publication |
| `backend/app/recovery/contracts.py`, `journal.py`, `receipts.py` | Phase 19.0 state graph, SQLite event chain, recovery, typed input/result checks and source binding |
| `backend/app/api/research_jobs.py` | Local, bounded GETs and optional completion header |
| `frontend/src/components/research/ResearchHistory.tsx`, `src/utils/researchJobs.ts` | Explicit selection, response validation and read-only presentation in Simulation and Portfolio |
| `backend/tests/test_phase191_journal.py`, `phase191_process.py`, `frontend/tests/phase191-receipts.test.cjs`, `browser-phase182.py --receipts` | [Acceptance matrix, fault boundaries and limits](docs/PHASE19_1_ACCEPTANCE.md) |

## Merged baseline

> **Current developer orientation — December 21, 2026, through merged Phase 19.0 / PR #110.** Start with the latest architecture and recovery maps below. The original Phase 17–18.7 and older dated source maps are preserved for engineering history. See the [Phase 19 architecture](docs/PHASE19_ARCHITECTURE.md), [Audit 4.0](AUDIT_REPORT_4.0.md), and [Phase 18.7 acceptance matrix](docs/PHASE18_7_ACCEPTANCE_MATRIX.md) for scope and remaining gates.

**Purpose.** This is a code navigation and dependency guide: what the directories/files do, which code calls which domain, what information crosses each boundary, how to run or test it, and where changes belong. For project history see [README](README.md), [Summary](Summary.md), [Architecture](docs/ARCHITECTURE.md) and [Roadmap](docs/ROADMAP.md).

**System identity.** HyperAMM is a *noncustodial virtual AMM quote compiler for Hyperliquid's central limit order book (CLOB)*, **not** a deployed AMM pool. Existing constant-product/concentrated virtual curves propose order-book liquidity. **PAPER** is the default; the guarded Hyperliquid **TESTNET execution adapter is currently fail-closed**, pending qualified same-network operational evidence, recovery and separately authorized venue testing. There is **no mainnet/custody/withdrawal/bridging capability**. Supported deployment remains loopback, one trusted operator, one research executor—not public multi-tenant SaaS.


## Current implementation map — merged Phase 18.7F, Audit 4.0H-A–D, Phase 19.0

**Repository cutoff:** reviewed `main` through merged [PR #110](https://github.com/btorressz/hyperamm/pull/110), December 21, 2026, following the complete Audit 4.0 hardening series. This section is the *current* developer entry point. Older source maps below are retained as historically dated references and do not supersede these boundaries.

### Implementation state and trust domains

| Domain | Implemented capability | Strict limitation |
| --- | --- | --- |
| Operational AMM | One operational market; virtual constant-product or concentrated quotes, six supervisory agents, RiskFirewall, FinalQuoteAuthorization, OrderManager and local PAPER | Qualified Mainnet data and synthetic DEMO are **not** qualified same-network signed TESTNET evidence. Signed TESTNET is blocked; no Mainnet or HIP-3 signed execution is certified. |
| Market Explorer | Read-only server pages for Hyperliquid Core and HIP-3 metadata. Research catalog offers selected mark, hourly funding, previous-day reference, volume and OI. | Authoritative research catalog covers up to 64 namespaces, 4,096 records and 13 selected or visible summary keys. Scoped pages confer only discovery evidence. |
| Generalized and asset-aware PAPER | One eligible qualified Core/HIP-3 instrument per run; synthetic hypothetical scenarios; existing two AMMs, simulation worker, optional collateral/margin study and policy constraints | No automatic observed mark insertion, actual venue fills, same-DEX capital pooling, or universal all-perp executable AMM. |
| Native observation and portfolio research | Independent read-only BTC/ETH/SOL public SDK streams; Phase 17 isolated shared-capital BTC/ETH/SOL PAPER portfolio and stress | Not universal HIP-3 live observation or real multi-market portfolio execution. |
| Observational agents | Three additional read-only research agents: Market Eligibility, Funding/Basis, Quote Economics | Distinct from six supervisory agents; none can authorize orders, override risk or permit unsupported PAPER. |
| Phase 19.0 | Passive versioned recovery contracts, architecture/threat model and local storage decision record | No durable journal writer, receipt restore, migrations, startup recovery gate, frontend recovery UI or automatic replay. Phase 19.1–19.5 remains future work. |

```text
OPERATIONAL:    DEMO or Mainnet LIVE source -> StrategyConfig -> AMM / QuoteEngine
                -> six supervisors -> RiskFirewall -> FinalQuoteAuthorization
                -> OrderManager -> local PAPER / blocked guarded TESTNET
PUBLIC DATA:    official Hyperliquid Info -> Core/HIP-3 identity + catalog
                -> observed summaries / risk metadata / read-only advisories
PAPER RESEARCH: qualified catalog + explicit synthetic scenario
                -> bounded off-loop preflight -> one SimulationExecutor
                -> existing simulated fills, accounting, receipts, display
NATIVE:         BTC/ETH/SOL read-only WS/REST -> independent history
                -> Phase 17 BTC/ETH/SOL portfolio PAPER and stress
PHASE 19.0:     passive Pydantic recovery contracts and design only;
                no active persistence, restore or new execution permission
```

Source timestamps and local receipt timestamps have different meanings. Public mark/oracle/funding are **observations**, not executable bids/asks or guaranteed universal USD quote units. PAPER prices, fills, reference curves and funding may be explicitly hypothetical. A SHA-256 content fingerprint is not exchange authentication, proof of data rights or trading authorization.

### Audit 4.0H source changes — read these before changing runtime/data owners

| Merged milestone | Relevant source files | Correct behavior / acceptance boundary |
| --- | --- | --- |
| [H-A · PR #106](https://github.com/btorressz/hyperamm/pull/106), A4-005/007/010 | [`api/market_universe.py`](backend/app/api/market_universe.py), [`simulation/executor.py`](backend/app/simulation/executor.py), [`GeneralizedPaper.tsx`](frontend/src/components/simulation/GeneralizedPaper.tsx), [`App.tsx`](frontend/src/App.tsx), [`Markets.tsx`](frontend/src/pages/Markets.tsx), [`Risk.tsx`](frontend/src/pages/Risk.tsx) | Off-event-loop bounded Generalized PAPER preflight; completed PAPER remains historical after catalog/admission expiry; old terminal state marked stale, Start/Resume gated, emergency Kill still accessible. [Local evidence](docs/AUDIT4_HA_ACCEPTANCE.md). |
| [H-B · PR #107](https://github.com/btorressz/hyperamm/pull/107), A4-001/002/011 | [`config.py`](backend/app/config.py), [`runtime.py`](backend/app/runtime.py), [`execution/hyperliquid.py`](backend/app/execution/hyperliquid.py), [`execution/venue_inventory.py`](backend/app/execution/venue_inventory.py) | DEMO/Mainnet operational evidence cannot authorize TESTNET, whole-account unknown venue inventory quarantines issuance even with empty local orders, private SDK partial initialization/shutdown owns resources. **Unsigned tests only; no signed readiness.** [Evidence](docs/AUDIT4_HB_ACCEPTANCE.md). |
| [H-C · PR #108](https://github.com/btorressz/hyperamm/pull/108), A4-003/004/008 | [`market_data/live_streams.py`](backend/app/market_data/live_streams.py), [`market_data/provider_budget.py`](backend/app/market_data/provider_budget.py), [`market_data/hyperliquid.py`](backend/app/market_data/hyperliquid.py), [`main.py`](backend/app/main.py) | Scoped native component recovery without retiring healthy sibling markets, shared weighted Hyperliquid REST admission and backoff, bounded operational callback ingress/wakeups. Gaps fail closed. [Evidence](docs/AUDIT4_HC_ACCEPTANCE.md). |
| [H-D · PR #109](https://github.com/btorressz/hyperamm/pull/109), A4-006/009 | [`market_data/public_perp_financials.py`](backend/app/market_data/public_perp_financials.py), [`market_data/market_summaries.py`](backend/app/market_data/market_summaries.py), [`market_data/advisory_market_observations.py`](backend/app/market_data/advisory_market_observations.py), [`agents/funding_basis.py`](backend/app/agents/funding_basis.py), [`MarketExplorer.tsx`](frontend/src/components/markets/MarketExplorer.tsx) | Same inclusive ±0.005 official hourly funding bound, quote/collateral compatibility and honest Funding/Basis confidence; selected off-page Explorer Details renders correctly bound mark and hourly funding. [Evidence](docs/AUDIT4_HD_ACCEPTANCE.md). |

**Provider budget:** `backend/app/market_data/provider_budget.py` is the shared FastAPI-lifespan weighted request coordinator: by default `HYPERLIQUID_REST_WEIGHT_PER_MINUTE=900` in a rolling minute (config accepts 60–1,150), below the provider's documented 1,200 weight/minute **per public IP**. It covers application-owned public REST pathways, with request weights, priority/headroom, deadlines and shared 429 cooldown. It cannot cap unrelated processes on the same IP; WebSocket policy is separate. Reuse this owner, do not add independent per-feature provider throttlers or assume valid cached evidence is eternal.

**Explorer limits:** Qualified identity includes network, DEX namespace, source coin, market ordinal, catalog generation/fingerprint, listing and precision. A November 2026 audit snapshot observed 570 records, 354 listed perpetuals and 11 namespaces (Core plus 10 DEXs); this is **historical**, not guaranteed continuously current support. The observed full TESTNET discovery inventory exceeded the 64-namespace guard. The public summary batch is capped at 13 including an off-page selected market; source clock is local server receipt, not independently verified exchange event time.

### Current local recovery

[Phase 19.1](docs/PHASE19_1_ACCEPTANCE.md) owns accepted research receipts and the historical readback routes. [Phase 19.2](docs/PHASE19_2_ACCEPTANCE.md) adds an independent owner-only SQLite intent journal, unsigned account inventory fixtures and passive diagnostics in `GET /api/v1/risk`. Restored venue identities stay quarantined. Signing and qualified account accounting remain separate gates.

Phase 19.3 keeps the historical vault under `HISTORICAL_REPLAY_ROOT`. `research_replay/storage.py` owns admission, locked readback and optional legacy upgrades. `research_replay/integrity.py` defines the manifest and catalog diagnostics. Historical Replay uses the original validated dataset, and restored research receipts use their own journal. [Phase 19.3 acceptance](docs/PHASE19_3_ACCEPTANCE.md)

### Phase 19.0 recovery design at merge

[Phase 19.0 / PR #110](https://github.com/btorressz/hyperamm/pull/110) merged December 21, 2026, **architecture-only**. Do not mistake the following interfaces for installed recovery services.

| Owner | Current responsibility | Planned use (not active yet) |
| --- | --- | --- |
| [`backend/app/recovery/contracts.py`](backend/app/recovery/contracts.py), [`__init__.py`](backend/app/recovery/__init__.py) | Passive immutable/strict Pydantic models for versioned research transitions, accepted-result pointers, venue-intent transitions and journal manifest integrity; no runtime imports or side effects | Future writer/readback validator and recovery state-machine contracts, never order authority on their own. |
| [`docs/PHASE19_ARCHITECTURE.md`](docs/PHASE19_ARCHITECTURE.md) | Owner mapping, trust classes, crash windows, security boundaries, legal transitions, invariant matrix and 19.1–19.5 handoff | Implementation specification, **not** proof that jobs or orders survive restart. |
| [`docs/PHASE19_STORAGE_DECISION.md`](docs/PHASE19_STORAGE_DECISION.md) | Provisional proposal: local transactional SQLite WAL journal alongside owner-only POSIX immutable evidence vault | Decision subject to local filesystem, fsync, locking, migration, rollback, backup and crash/fault acceptance. SQLite is **not** installed or wired by 19.0. |
| [`backend/app/simulation/executor.py`](backend/app/simulation/executor.py), [`backend/app/api/simulation.py`](backend/app/api/simulation.py), [`api/market_universe.py`](backend/app/api/market_universe.py) | One lifespan-owned worker, bounded separate preflight, source rechecks and in-memory result processing | 19.1 commits validated immutable receipts; HTTP disconnect is **not** worker cancellation; no auto-rerun on startup. |
| [`backend/app/research_replay/storage.py`](backend/app/research_replay/storage.py), [`api/historical_replay.py`](backend/app/api/historical_replay.py) | Owner-only bounded POSIX datasets, locks, atomic no-clobber writes and canonical readback | 19.1/19.3 add durable result pointers, dataset manifests, migrations and integrity checks while preserving source rights/limitations. |
| [`backend/app/execution/order_manager.py`](backend/app/execution/order_manager.py), [`execution/hyperliquid.py`](backend/app/execution/hyperliquid.py), [`execution/venue_inventory.py`](backend/app/execution/venue_inventory.py) | In-session intent and H-B unsigned inventory quarantine; unmatched historical fills still cannot be fully recovered after restart | 19.2 proposes transactional MAY_HAVE_SENT/CANCEL_MAY_HAVE_SENT fences and account-authoritative reconciliation. Uncertain sends cannot be blindly retried. |
| [`backend/app/accounting/`](backend/app/accounting/), [`backend/app/portfolio_research/`](backend/app/portfolio_research/) | Deterministic PAPER ledgers, source/fingerprint-bound portfolio results | Future read-only rebuild and receipt verification, **not** persistent real exchange balances or automatically reconstructed order authority. |
| [`backend/app/main.py`](backend/app/main.py), [`runtime.py`](backend/app/runtime.py), [`frontend/src/pages/Settings.tsx`](frontend/src/pages/Settings.tsx), [`Logs.tsx`](frontend/src/pages/Logs.tsx) | One app lifespan/shutdown and current-session operator views | 19.4 startup/upgrade/backup procedures and recovery UI after data integrity has been accepted. No recovery panel in 19.0. |
| [`backend/tests/test_phase190_contracts.py`](backend/tests/test_phase190_contracts.py) | 50 focused state-contract tests reported by PR #110 | 19.5 requires subprocess crash/fault and full backend/frontend/browser regression. |

The data classes are: **(1)** authoritative intent and uncertainty evidence; **(2)** immutable accepted historical research result; **(3)** admitted local historical dataset; **(4)** operational finance/account state requiring independent reconciliation; **(5)** disposable caches/UI/Redis. Redis and the terminal history are **not authoritative durable journals**. Persisted `COMPLETED` must only follow immutable receipt commit and readback; an interrupted worker remains interrupted/unverifiable, never silently successful. A journal must record `MAY_HAVE_SENT` before an external call, but this cannot guarantee **exactly-once venue effects**. A local hash does not authenticate an exchange or confer licensing rights.

**Phase 19.1:** durable completed PAPER/Replay/portfolio receipts with restart-safe historical readback. **Phase 19.2:** intent/quarantine journal under unsigned fixtures. **Phase 19.3:** historical vault manifests and integrity/migrations. **Phase 19.4:** deployment, controlled upgrade, backups, restore/status presentation. **Phase 19.5:** process-kill, corruption, failure and rollback acceptance. This paragraph describes the Phase 19.0 review cutoff. Signed venue acceptance is separately authorized later, not part of Phase 19.0.

### Source navigation for the next developer

| Want to change | First inspect |
| --- | --- |
| Operational runtime / single lifespan | [`backend/app/main.py`](backend/app/main.py), [`runtime.py`](backend/app/runtime.py), [`config.py`](backend/app/config.py), [`deployment.py`](backend/app/deployment.py). |
| Public provider budget and active data sources | [`market_data/provider_budget.py`](backend/app/market_data/provider_budget.py), [`market_data/live_streams.py`](backend/app/market_data/live_streams.py), [`market_data/hyperliquid.py`](backend/app/market_data/hyperliquid.py), [`market_data/market_universe_discovery.py`](backend/app/market_data/market_universe_discovery.py), [`market_data/market_summaries.py`](backend/app/market_data/market_summaries.py). |
| Core/HIP-3 identity, risk and financial observation | [`market_data/market_universe_contracts.py`](backend/app/market_data/market_universe_contracts.py), [`market_data/public_perp_financials.py`](backend/app/market_data/public_perp_financials.py), [`market_data/market_risk_metadata.py`](backend/app/market_data/market_risk_metadata.py), [`risk/market_risk_engine.py`](backend/app/risk/market_risk_engine.py). |
| Research engines and single-worker admission | [`simulation/executor.py`](backend/app/simulation/executor.py), [`simulation/generalized_market_profiles.py`](backend/app/simulation/generalized_market_profiles.py), [`portfolio_research/`](backend/app/portfolio_research/), [`research_replay/`](backend/app/research_replay/). |
| Order uncertainty, account inventory and safety | [`execution/order_manager.py`](backend/app/execution/order_manager.py), [`execution/venue_inventory.py`](backend/app/execution/venue_inventory.py), [`execution/hyperliquid.py`](backend/app/execution/hyperliquid.py), [`risk/authorization.py`](backend/app/risk/authorization.py). |
| Agent authority and source-bound advisories | [`agents/supervisor.py`](backend/app/agents/supervisor.py), [`agents/advisory_coordinator.py`](backend/app/agents/advisory_coordinator.py), [`agents/funding_basis.py`](backend/app/agents/funding_basis.py), [`agents/market_eligibility.py`](backend/app/agents/market_eligibility.py), [`agents/quote_economics.py`](backend/app/agents/quote_economics.py). |
| React freshness, Explorer and PAPER results | [`frontend/src/App.tsx`](frontend/src/App.tsx), [`pages/Markets.tsx`](frontend/src/pages/Markets.tsx), [`pages/Risk.tsx`](frontend/src/pages/Risk.tsx), [`components/markets/MarketExplorer.tsx`](frontend/src/components/markets/MarketExplorer.tsx), [`components/simulation/GeneralizedPaper.tsx`](frontend/src/components/simulation/GeneralizedPaper.tsx), [`hooks/useMarketSummaries.ts`](frontend/src/hooks/useMarketSummaries.ts). |
| Recovery design and contract tests | [`recovery/contracts.py`](backend/app/recovery/contracts.py), [`test_phase190_contracts.py`](backend/tests/test_phase190_contracts.py), [`docs/PHASE19_ARCHITECTURE.md`](docs/PHASE19_ARCHITECTURE.md). |

### Acceptance truth and outstanding gates

The [Phase 18.7F acceptance](docs/PHASE18_7_FINAL_ACCEPTANCE.md) was **PASS only for bounded single-operator loopback DEMO/PAPER on Linux/Chromium**, not live trading. The original [Audit 4.0](AUDIT_REPORT_4.0.md) recorded 11 findings. H-A/H-B/H-C/H-D describe targeted **local/fixture** remediations; the latest [H-D report](docs/AUDIT4_HD_ACCEPTANCE.md) records **4,122 backend tests, 952 frontend tests, Chromium checks and 38 standard + 18 asset-aware controlled PAPER pairs with unchanged financial evidence**, plus native BTC/ETH/SOL portfolio digest parity. The merged 19.0 PR reports **50 targeted contract tests and successful Python compilation only**, not a new full suite run. These are recorded historical PR results, **not re-executed by this documentation update**.

Still pending: durable job/receipt storage and restore, account-order journal/reconciliation after process crash, real signed TESTNET source and venue acceptance, sustained official provider soak, historical source authenticity/licensing, PR #100 aggregate SHA reproduction, Firefox/WebKit/native OS/mobile and manual VoiceOver/NVDA verification. No broader production or institutional deployment readiness is asserted. Use [roadmap](docs/ROADMAP.md), [release runbook](docs/PHASE18_RELEASE_RUNBOOK.md) and [H-A](docs/AUDIT4_HA_ACCEPTANCE.md) / [H-B](docs/AUDIT4_HB_ACCEPTANCE.md) / [H-C](docs/AUDIT4_HC_ACCEPTANCE.md) / [H-D](docs/AUDIT4_HD_ACCEPTANCE.md) as the owning evidence.

---

## Historical source map — Phases 17–18.7 (pre-Audit 4.0 hardening)

The release candidate uses merged baseline `dd9e1488e027061a42cffd77e0761f8461de7226`. Phase 18.6A–E introduced the research workspaces and Phase 18.6H added public Core/HIP-3 market summaries and the expanded Starter/Pro/Institutional presentation. Phase 18.7A–C verified controlled cross-market parity and bounded provider behavior. [Phase 18.6 implementation acceptance](docs/PHASE18_6_IMPLEMENTATION_ACCEPTANCE.md) · [18.6H hardening acceptance](docs/PHASE18_6_HARDENING_ACCEPTANCE.md) · [18.7A–C evidence](docs/PHASE18_7ABC_ACCEPTANCE.md)

**Historical source map:** the Phase 17–18.7 baseline below is retained as an engineering snapshot. Its former present-tense language, source/route scope and original test counts describe that stage; consult the *current implementation map above* for H-A–D, Phase 19.0 and the latest readiness boundaries.

### Current responsibility and authority boundaries

```text
                            Operational quote/execution path
Feed / perp context / references → existing vAMM + StrategyConfig + QuoteEngine
    → six supervisory agents → RiskFirewall → FinalQuoteAuthorization
    → OrderManager → local PAPER / separately guarded optional TESTNET
       (only the established runtime has operational decision authority)

                            Research and read-only paths
Official Hyperliquid public /info → catalog discovery (Core + HIP-3)
    → canonical network + DEX + instrument + catalog fingerprint
      ├── namespace-batched market summaries (mark, hourly funding,
      │   previous-day comparison, volume, OI; source/expiry/units)
      │   → Market Explorer / selected market observed summary
      ├── Phase 18.3 source collateral and margin evidence
      └── Phase 18.4 Market Eligibility / Funding-Basis / Quote Economics
          (all three advisory-only, never quote or signing authority)

Discovered market + user-supplied SYNTHETIC reference/scenario
    → Phase 18.2 Generalized PAPER admission and existing research worker
    → optional Phase 18.3 risk; optional Phase 18.5 asset-aware AMM policy
    → existing AMM, six-agent quote evaluation, simulated fills,
      accounting, RiskFirewall and typed results
    → Guided Starter / Pro research / Institutional read-only presentation

Historical replay and native BTC/ETH/SOL portfolio research remain separate
validated research inputs/workspaces. Multi-market discovery does NOT imply
shared collateral, all-HIP-3 portfolio accounting or multi-market live execution.
```

**Non-negotiable trust split:** official public mark/oracle/funding and size data are **observations**, not strategy/PAPER price anchors. PAPER scenario prices, books, capital, fees and funding may be **hypothetical**. A SHA-256 fingerprint proves deterministic evidence content/binding, not authenticated trade readiness. The six operational agents and three observational advisory agents have distinct authority. The browser and the advisory services have no signing, order-submission, leverage or RiskFirewall-override powers.

### Phase 17: existing native portfolio research (still active)

Phase 17's [final local acceptance](docs/PHASE176_FINAL_ACCEPTANCE.md) describes a **separate, bounded native BTC/ETH/SOL** research path: versioned hypothetical capital allocations + reserve → one shared worker admission → isolated sequential native PAPER simulations → independently reconciled capital/PnL/fees/funding, exposure and risk → modeled stress and compact provenance-bound terminal results. Its source owners are [`portfolio_research/`](backend/app/portfolio_research/), [`api/portfolio_research.py`](backend/app/api/portfolio_research.py), [`pages/PortfolioResearch.tsx`](frontend/src/pages/PortfolioResearch.tsx) and [`components/portfolio/`](frontend/src/components/portfolio/).

The existing `/api/v1/portfolio-research/preview`, `/run`, `/analyze`, `/stress` and `/terminal` operations reuse `SimulationEngine`, `SimulationExecutor`, accounting and risk; they do not create a durable job queue or control operational orders. Supported native market subsets and common modeled clocks are **not** empirical cross-market synchronization, authenticated market correlation, live balances or shared multi-DEX collateral. Phase 18's broader Core/HIP-3 **discovery and single-market PAPER** must not be conflated with the narrower Phase 17 portfolio research market list. The 18.6 Institutional UI reuses these portfolio results rather than introducing new financial aggregation.

### Backend: Phase 18 source ownership and entry points

| Code owner | Role / reuse rule |
| --- | --- |
| [`market_data/market_universe_contracts.py`](backend/app/market_data/market_universe_contracts.py), [`market_universe_discovery.py`](backend/app/market_data/market_universe_discovery.py) | Versioned qualified Core/HIP-3 identities, listed/size precision, bounded namespace discovery, catalog generation/freshness and source retirement. Metadata-only responses are **not** live price observations. |
| [`market_data/advisory_market_observations.py`](backend/app/market_data/advisory_market_observations.py) | Bounded read-only per-selected-market `metaAndAssetCtxs`, `l2Book` and `fundingHistory` evidence for Phase 18.4 advisory evaluation; separate local-receipt versus provider-event clocks. Not a per-card Explorer polling loop. |
| [`market_data/market_summaries.py`](backend/app/market_data/market_summaries.py) | Phase 18.6H namespace-batched `metaAndAssetCtxs` owner, typed `phase186h-v1` summaries, current-catalog and returned-universe binding, exact Decimal fields and bounded cache/rate/backoff/cleanup. No new WebSocket per market. |
| [`api/market_universe.py`](backend/app/api/market_universe.py) | `GET /api/v1/market-universe`, Phase 18.3 read-only risk evidence, Phase 18.4 advisories, Phase 18.5 policy preview, existing Generalized PAPER eligibility/run, and Phase 18.6H bounded read-only market-summary route. |
| [`market_data/market_risk_metadata.py`](backend/app/market_data/market_risk_metadata.py), [`risk/market_risk_contracts.py`](backend/app/risk/market_risk_contracts.py), [`risk/market_risk_engine.py`](backend/app/risk/market_risk_engine.py) | Phase 18.3 observed versus hypothetical collateral, margin modes/tiers, units, source-constrained limitations and research-only risk/quote retirement. No verified cross-market netting or production liquidation. |
| [`agents/advisory_contracts.py`](backend/app/agents/advisory_contracts.py), [`market_eligibility.py`](backend/app/agents/market_eligibility.py), [`funding_basis.py`](backend/app/agents/funding_basis.py), [`quote_economics.py`](backend/app/agents/quote_economics.py) | Phase 18.4 three source-bound advisory assessments; statuses such as READY/STALE/UNSUPPORTED are **research evidence states**, never trading admission. |
| [`agents/advisory_coordinator.py`](backend/app/agents/advisory_coordinator.py), [`agents/advisory_evidence.py`](backend/app/agents/advisory_evidence.py) | Bounded advisory snapshot orchestration, evidence fingerprints, catalog recheck, server-owned short-lived PAPER receipts, independent per-agent failures and provider lifecycle. |
| [`amm/asset_policy_contracts.py`](backend/app/amm/asset_policy_contracts.py), [`amm/asset_policy.py`](backend/app/amm/asset_policy.py) | Phase 18.5 immutable `phase185a-v1` research declarations, operator-declared asset families, deterministic mapping into the **existing** `StrategyConfig`, precision and quote feasibility. No new curve or exchange-verified taxonomy. |
| [`simulation/generalized_market_profiles.py`](backend/app/simulation/generalized_market_profiles.py), [`simulation/market_profiles.py`](backend/app/simulation/market_profiles.py) | Qualified, one-market-per-scenario synthetic PAPER admission, existing price/lot normalization, optional asset-aware research/risk settings, worker-start source checks, legacy-disabled fingerprints and result binding. |
| [`main.py`](backend/app/main.py) | One FastAPI lifespan owns the operational `HyperAmmRuntime`, research executor, discovery, advisory and market-summary owners, optional live native observers and their shutdown chain. Do not create a second trading runtime. |

**API guide (all paths prefixed `/api/v1`):**

| Route | Source / behavior |
| --- | --- |
| `GET /market-universe` | Core/HIP-3 **catalog metadata only**, network-qualified and fingerprinted; retains `phase181-v1` response semantics. |
| `POST /market-universe/market-summaries` | Phase 18.6H read-only batch of 1–13 canonical keys, active catalog fingerprint and optional manual refresh. Returns `phase186h-v1` market rows and per-field availability. |
| `GET /market-universe/risk-evidence` | Read-only Phase 18.3 source collateral/margin evidence; source-constrained PAPER checks remain independent. |
| `POST /market-universe/advisory` | Existing bounded read-only Phase 18.4 advisory operation, evidence provenance and result receipts. |
| `POST /generalized-paper/asset-policy/preview` | Read-only Phase 18.5 versioned research-policy preview, not admission or execution authority. |
| `POST /generalized-paper/eligibility` and `POST /generalized-paper/run` | Existing authoritative local PAPER admission and simulation, with optional risk and asset-aware policy; no signed exchange execution. |
| `GET /live-markets/...`, `/ws/live-markets/...` | **Separate native BTC/ETH/SOL** observed REST/stream workspaces, not automatically generalized to HIP-3. |
| `/historical-replay/...`, `/portfolio-research/...` | Existing bounded historical and supported native portfolio research; source-specific authority and limits remain. |

**Observed price semantics:** `markPx` is a **mark**, not a last-traded price; `prevDayPx` supports a provider-reference comparison, not necessarily a trade-to-trade 24h return. The public context's hourly funding is a current reported **rate**, not future realized funding. `dayNtlVlm` is provider notional quote volume, `openInterest` is base exposure, and quote denomination is not universally verified for every HIP-3 instrument. `metaAndAssetCtxs` fields have no verified exchange event timestamp: `provider_event_at=null` with observation clock `LOCAL_RECEIPT`. Unavailable fields remain null (not zero); expired values retire rather than being advertised as current.

**Summary limits implemented in PR #100:** up to **13** requested keys, **3** active namespace acquisitions, **24** namespace cache entries, **15-second** cache reuse, **30-second** maximum source age, **24** owner acquisitions per rolling minute and **6-second** request budget. Browser polling is **20 seconds** while visible; its validator caps a response at **32 KiB**. An entire page from one DEX reuses one namespace acquisition (not one call per card), with current catalog binding and rate-limit backoff. Check the implementation rather than duplicating these budgets elsewhere.

### Frontend: Phase 18.6H active UX and ownership

**One React app, 13 legacy routes.** `frontend/src/utils/navigation.ts` owns the same typed route registry; additive workspace hashes for PAPER, Replay, Results and comparison do not replace those routes. `frontend/src/stores/display.ts` persists a **presentation-only** Starter, Pro or Institutional mode. Switching modes never changes API permissions, underlying PAPER worker, operational market selection or strategy authorization.

| Frontend area | Owner and behavior |
| --- | --- |
| [`pages/Markets.tsx`](frontend/src/pages/Markets.tsx), [`components/markets/MarketExplorer.tsx`](frontend/src/components/markets/MarketExplorer.tsx) | Search/filter/paginate Core and HIP-3 catalog, use observed summary cards, selected market detail and network/DEX/fingerprint-qualified handoff to existing PAPER. Cards never substitute observations for a user-supplied synthetic scenario. |
| [`utils/marketSummaries.ts`](frontend/src/utils/marketSummaries.ts), [`hooks/useMarketSummaries.ts`](frontend/src/hooks/useMarketSummaries.ts), [`components/markets/ObservedMarketSummary.tsx`](frontend/src/components/markets/ObservedMarketSummary.tsx) | Strict `phase186h-v1` source/identity/fingerprint/units validation, visible-only bounded query, monotonic expiry and selected market summary. |
| [`components/ExperienceModeSwitch.tsx`](frontend/src/components/ExperienceModeSwitch.tsx), [`Header.tsx`](frontend/src/components/Header.tsx), [`Sidebar.tsx`](frontend/src/components/Sidebar.tsx), [`phase186.css`](frontend/src/phase186.css) | Accessible segmented Starter/Pro/Institutional buttons and responsive shared shell; preserves current route and focus/navigation behavior. |
| [`pages/Dashboard.tsx`](frontend/src/pages/Dashboard.tsx), [`pages/Simulation.tsx`](frontend/src/pages/Simulation.tsx) | Reused operational dashboard and Pro research overview; native status and selected research market are distinct. Guided Starter keeps one Generalized PAPER submission/admission owner. |
| [`components/simulation/GeneralizedPaper.tsx`](frontend/src/components/simulation/GeneralizedPaper.tsx), [`GuidedPaperResearch.tsx`](frontend/src/components/simulation/GuidedPaperResearch.tsx) | The same eligibility-first PAPER worker and retained simulation state across mode switches; separate observed-public and hypothetical reference-price presentation. |
| [`GeneralizedPaperRisk.tsx`](frontend/src/components/simulation/GeneralizedPaperRisk.tsx), [`GeneralizedPaperAdvisory.tsx`](frontend/src/components/simulation/GeneralizedPaperAdvisory.tsx), [`GeneralizedPaperAssetPolicy.tsx`](frontend/src/components/simulation/GeneralizedPaperAssetPolicy.tsx) | Existing collateral/margin, three advisory assessments and two-model asset-aware AMM settings. All are source-bound research; no new agent/runtime owner. |
| [`pages/PortfolioResearch.tsx`](frontend/src/pages/PortfolioResearch.tsx), [`components/portfolio/`](frontend/src/components/portfolio/) | Institutional presentation of existing supported native portfolio stress, capital, modeled risk and provenance—not a live cross-DEX ledger. |
| [`pages/Agents.tsx`](frontend/src/pages/Agents.tsx), [`components/AgentPanel.tsx`](frontend/src/components/AgentPanel.tsx) | Existing six operational supervisory agents; three **additional** observational advisories remain in Generalized PAPER. None is removed or converted into a shared trading score. |

The 13 canonical destinations are Dashboard, Markets, Strategy, AMM Settings, Execution, Risk, Supervisory Agents, Vault, Analytics, Simulation & Optimization, Portfolio Research, Logs and Settings. Old deep links must remain reachable in every presentation mode. Charts, research panels, stream status, advanced configuration, historical replay and risk authority are **reused**, not replaced.

### Current acceptance, reproducibility and outstanding gates

- **Audit 4.0H-D.** Explorer and Funding/Basis share exact public hourly validation. Funding/Basis checks collateral consistency and source-bound relative price compatibility before basis. Selected Explorer Details shows mark and hourly funding from the current qualified receipt even when the selected card is off-page. [H-D acceptance](docs/AUDIT4_HD_ACCEPTANCE.md)

- **Audit 4.0H-C.** Native recovery preserves healthy market streams in their validated generation. All lifespan-owned public Hyperliquid REST operations share weighted admission. Operational LIVE callback gaps revoke market readiness until a fresh snapshot is accepted. [Provider and runtime acceptance](docs/AUDIT4_HC_ACCEPTANCE.md)

- **Audit 4.0H-B.** Operational DEMO is synthetic and operational LIVE observes Hyperliquid Mainnet. Both configurations are blocked for TESTNET. The private adapter validates bounded account inventory, quarantines unmanaged orders and retains owned SDK resources through shutdown. [Unsigned acceptance](docs/AUDIT4_HB_ACCEPTANCE.md)

- **Audit 4.0H-A.** Generalized PAPER preflight runs on bounded resources owned by the existing executor. Completed browser results retain their captured sources. Operational freshness follows the validated terminal envelope and transport. [Local acceptance](docs/AUDIT4_HA_ACCEPTANCE.md)

- **Phase 18.6A–E:** merged PR #99; search, source-qualified handoff, guided Starter, Pro/Institutional navigation, all nine agent access and legacy 13-route preservation.
- **Phase 18.6H:** merged PR #100; official public market summaries, verified Mainnet Core BTC and HIP-3 `xyz:XYZ100` at a point in time, segmented modes, overview enhancements and source-expiry UX. These are **recorded PR acceptance outcomes**, not independently rerun during this documentation update.
- **Recorded Phase 18.6H validation:** **3,944** full backend tests and **949** frontend tests passed; **249** focused backend tests included 30 market-summary cases; eight Phase 18.6H browser workflows, 35 viewport measurements, 14 scoped axe scans and six legacy browser suites passed. Legacy compatibility compared **56** fixed-clock standard and asset-aware PAPER admission/result pairs byte-for-byte against PR #99. See [hardening acceptance](docs/PHASE18_6_HARDENING_ACCEPTANCE.md) and [browser evidence](docs/acceptance/phase186h/browser-results.json).
- **Captured browser screenshots are DEMO/provider fixtures**; the separate actual public provider receipts in the acceptance report are point-in-time observations, **not** an always-current price feed or proof of uninterrupted connectivity.
- **Phase 18.7 gates.** Track financial and browser evidence, historical aggregate hashes, independent browser and OS coverage, screen-reader review, sustained provider recovery, signed TESTNET reconciliation and rollout in the [acceptance matrix](docs/PHASE18_7_ACCEPTANCE_MATRIX.md). The full Testnet DEX inventory exceeded the existing **64-namespace discovery cap** at the recorded check.
- The bounded local candidate has an explicit rollout decision and per-surface dispositions. The provider probe drives existing owners and retains compact measurements. Use the runbook to reproduce the backend, frontend, browser, public read-only and physical Redis runs. [Final acceptance](docs/PHASE18_7_FINAL_ACCEPTANCE.md) · [Runbook](docs/PHASE18_RELEASE_RUNBOOK.md)

Follow the independent release gates in the acceptance report for provider availability, external platforms, signed venue operation, source verification and durable recovery. Reuse the source-bound APIs and existing browser and test owners.

---

## Historical architecture additions — Phases 15–16 (2026-11-11 snapshot)

**Historical status at the time of this source map:** Phases 15.5A/B and 16.1A–16.5C.2 were merged through PR #66. The operational core remains one `HyperAmmRuntime` and the shared local `SimulationExecutor`. Comparison reuses same-job scenario provenance, independent replay segments and the existing quantitative engine. Phase 16.4.1/C.2 recorded native/frontend/Chromium acceptance; independent D-phase findings and actual current results are in [Phase 16.5D acceptance](docs/PHASE165D_ACCEPTANCE.md). Genuine permitted venue delivery, source licensing and independent macOS verification remain separate gates. The November 5 inventories and October audit below retain their historical context.

### Three intentionally separate paths

```text
Operational market_data/perp/references
  → QuoteEngine → Inventory/Adaptation/Agents → RiskFirewall
  → FinalQuoteAuthorization → OrderManager → PAPER / opt-in TESTNET
                  (real operational economic authority)

Phase 15: opt-in public Hyperliquid SDK REST / WebSocket
  → market_data.live_observations / live_streams / live_history
  → api.live_markets / live_market_streams
  → React components/markets / research-comparison
                  (observation-only, never strategy or order authority)

Phase 16: trusted local JSON admission, no web collector
  → research_replay.importers / validation → HistoricalStorage (private POSIX)
  → research_replay.runner / adapter / contracts
  → SAME SimulationExecutor → SimulationEngine / PAPER / accounting / risk
  → api.historical_replay (bounded local research APIs)
  → React components/replay (display and hypothetical comparisons)
                  (no live subscription, account signer or auto-deployment)
```

**Source truth:** `phase16-replay-v1` distinguishes `RECORDED_NATIVE` from `SYNTHETIC_FIXTURE`; original order-book/context observations, receipt clocks, observer generations and explicit gaps stay immutable. Source identity, rights and certain provider time labels are **operator/user assertions**, not independently authenticated. Content SHA-256 is an integrity/reproducibility fingerprint, **not** a signature, proof of market completeness or license verification. Missing mark/oracle/funding/open-interest or valid depth yields explicit rejection/exclusion; no history or economics is imputed.

### New backend file ownership

| Module | Responsibility / constraints |
|---|---|
| [`market_data/live_models.py`](backend/app/market_data/live_models.py), [`live_observations.py`](backend/app/market_data/live_observations.py) | Typed official SDK observation-only REST snapshots, coherence, freshness and source identity for BTC/ETH/SOL |
| [`live_stream_models.py`](backend/app/market_data/live_stream_models.py), [`live_streams.py`](backend/app/market_data/live_streams.py), [`live_history.py`](backend/app/market_data/live_history.py) | Immutable stream source/status, bounded callbacks/subscriptions/history, observer generation/retirement, gap and provider-health handling |
| [`api/live_markets.py`](backend/app/api/live_markets.py), [`api/live_market_streams.py`](backend/app/api/live_market_streams.py) | Bounded read-only native-market and streaming HTTP/WebSocket routes; no operational strategy mutation |
| [`api/research_market_comparison.py`](backend/app/api/research_market_comparison.py) | Snapshotted market-versus-hypothetical research comparison, separate provenance, no automatic computation/trading |
| [`research_replay/models.py`](backend/app/research_replay/models.py), [`provenance.py`](backend/app/research_replay/provenance.py) | Immutable historical evidence, source assertions, coverage/gaps and component/dataset fingerprints |
| [`research_replay/validation.py`](backend/app/research_replay/validation.py), [`importers.py`](backend/app/research_replay/importers.py), [`storage.py`](backend/app/research_replay/storage.py) | Bounded trusted local JSON admission; descriptor-relative symlink/special-file checks; owner-only POSIX vault, atomic no-clobber writes, locks, corruption/readback verification |
| [`research_replay/contracts.py`](backend/app/research_replay/contracts.py), [`adapter.py`](backend/app/research_replay/adapter.py), [`runner.py`](backend/app/research_replay/runner.py) | Versioned replay request/result contracts; chronological receipt adapter; explicit gap/segment resets and structured missing-economics rejection; isolate each PAPER simulation in the *existing* research worker |
| [`research_replay/summary.py`](backend/app/research_replay/summary.py), [`api/historical_replay.py`](backend/app/api/historical_replay.py) | Bounded, read-only dataset summary/catalog/provenance and computational replay API; no raw-data download, browser ingestion or execution authority |
| [`execution/research.py`](backend/app/execution/research.py), [`execution/paper.py`](backend/app/execution/paper.py), [`simulation/engine.py`](backend/app/simulation/engine.py) | Phase 16.3 `phase163-v1` opt-in latency, slippage, depth participation and partial-fill sensitivities; reuse exact Decimal accounting/risk and preserve crossing-only baseline |

### New frontend file ownership

| Module | Responsibility / constraints |
|---|---|
| [`components/markets/`](frontend/src/components/markets/), [`components/research-comparison/`](frontend/src/components/research-comparison/) | Independent native BTC/ETH/SOL evidence, chart/book/health, observation versus hypothetical research comparisons |
| [`components/replay/HistoricalReplayWorkspace.tsx`](frontend/src/components/replay/HistoricalReplayWorkspace.tsx) | Phase 16.4 research-only coordinator mounted within [`pages/Simulation.tsx`](frontend/src/pages/Simulation.tsx); no extra sidebar page |
| [`components/replay/ReplayDatasetSelector.tsx`](frontend/src/components/replay/ReplayDatasetSelector.tsx), [`ReplayProvenance.tsx`](frontend/src/components/replay/ReplayProvenance.tsx) | Stored metadata selection, permission/source limits, receipt coverage, gaps and fingerprints |
| [`components/replay/ReplayControls.tsx`](frontend/src/components/replay/ReplayControls.tsx), [`ReplayMarketChart.tsx`](frontend/src/components/replay/ReplayMarketChart.tsx), [`ReplayOrderBook.tsx`](frontend/src/components/replay/ReplayOrderBook.tsx) | Browser-only play/pause/segment navigation; retained L2/mark/oracle frames, no fabricated OHLCV or live ticks |
| [`components/replay/ReplayExecutionAssumptions.tsx`](frontend/src/components/replay/ReplayExecutionAssumptions.tsx), [`ReplayPerformance.tsx`](frontend/src/components/replay/ReplayPerformance.tsx), [`ReplayComparison.tsx`](frontend/src/components/replay/ReplayComparison.tsx) | Versioned hypothetical execution inputs, isolated per-segment PnL/risk/trace and backend-derived baseline/model comparison |
| [`types/replay.ts`](frontend/src/types/replay.ts), [`utils/replayEvidence.ts`](frontend/src/utils/replayEvidence.ts), [`api/client.ts`](frontend/src/api/client.ts), [`phase164.css`](frontend/src/phase164.css) | Strict display types/defensive request retirement and bounded validation, historical API client, scoped terminal styling; UI validation cannot authenticate evidence |
| [`tests/phase164-replay.test.cjs`](frontend/tests/phase164-replay.test.cjs), [`backend/tests/test_phase164_catalog.py`](backend/tests/test_phase164_catalog.py) | Added focused catalog/validation tests; presence is **not** evidence that tests ran at PR #60 |

### Local historical replay operation and API

- `HISTORICAL_REPLAY_ROOT` is an **optional backend setting** (see [`config.py`](backend/app/config.py)). If unset, replay HTTP APIs return 503. The operator must pre-provision a trusted owner-only POSIX directory and explicitly import a permitted local JSON record through `import_file` and `HistoricalStorage.save`. No browser upload, automatic collector or supplied licensed native archive exists.
- Phase 16 APIs: `GET /api/v1/historical-replay/datasets` (IDs), `GET /dataset-summaries` (typed bounded metadata), `GET /provenance?dataset_id=...`, and `POST /run` (isolated computational PAPER replay). All require the local deployment boundary, use no-store responses and the existing single-slot worker. Busy work returns 429, disabled admission 503, rejected/incomplete evidence 422.
- The request binds dataset ID + fingerprint, market, receipt pairing/interval policy, available economic evidence, precision, frame/trace budgets and optional PAPER execution sensitivity. `SimulationService`, `SimulationExecutor`, `SimulationEngine` and `SimulationTrace` are reused. Cancellations do not free worker admission while a computation still owns it.
- Results carry source/configuration/model/result provenance and independent accounting segments. A replay gap, source reset or unviable frame does **not** establish a continuous return. Baseline-versus-modeled session PnL and fill-count differences come from the backend, **not frontend financial recomputation**.
- **Current comparison:** `POST /api/v1/research-comparison/scenario-historical` runs bounded replay and same-job scenario evidence sequentially in the shared worker, then projects descriptive metrics and independent traces. See the comparison integration source map at the end of this guide. Those phases were future work as of this November 11 snapshot; use the current map above for later implementation. Historical static failures and their D-phase documentation correction are recorded in the final acceptance report.

## 1. Fast orientation

| Question | Read here |
|---|---|
| Where does the app start? | [`main.py`](backend/app/main.py) (FastAPI lifespan/routers) and [`main.tsx`](frontend/src/main.tsx) (React root) |
| Who owns real decisions and current economic state? | [`runtime.py`](backend/app/runtime.py) and domain implementations under `backend/app/` |
| What generates AMM quote prices and quantities? | [`quote_engine.py`](backend/app/strategy/quote_engine.py) calling [`discretizer.py`](backend/app/amm/discretizer.py) and related AMM modules |
| Who can block order submission? | [`firewall.py`](backend/app/risk/firewall.py), [`authorization.py`](backend/app/risk/authorization.py), [`limits.py`](backend/app/risk/limits.py) and runtime's transmission guard |
| Who submits/cancels orders? | [`order_manager.py`](backend/app/execution/order_manager.py) through [`paper.py`](backend/app/execution/paper.py) or [`hyperliquid.py`](backend/app/execution/hyperliquid.py) |
| Where is accounting truth? | [`service.py`](backend/app/accounting/service.py) and [`ledger.py`](backend/app/accounting/ledger.py) |
| How does the terminal get data? | [`service.py`](backend/app/terminal/service.py) → [`websocket.py`](backend/app/api/websocket.py) → [`terminalSocket.ts`](frontend/src/utils/terminalSocket.ts) → [`terminal.ts`](frontend/src/stores/terminal.ts) |
| How does UI invoke actions? | [`client.ts`](frontend/src/api/client.ts) → FastAPI `/api/v1/` router → `HyperAmmRuntime` method |
| How to find a test? | `backend/tests/` (pytest), `frontend/tests/` (Node test runner and optional Chromium harness) |
| Current acceptance and rollout gates? | [Phase 18.7 acceptance matrix](docs/PHASE18_7_ACCEPTANCE_MATRIX.md), [roadmap](docs/ROADMAP.md) and [changelog](CHANGELOG.md) |

## 2. Repository shape

~~~text
hyperamm/
├── .env.example                 # example local configuration, not secret storage
├── README.md / Summary.md       # overview / long project narrative
├── AUDIT_REPORT_1.0.md / AUDIT_REPORT_2.0.md
├── CODEBASE.md                  # this source/dependency guide
├── backend/
│   ├── pyproject.toml           # Python package, extras and pytest configuration
│   ├── app/
│   │   ├── main.py              # API process / lifespan / router composition
│   │   ├── runtime.py           # single authoritative strategy engine
│   │   ├── config.py            # environment settings and provider switches
│   │   ├── deployment.py        # loopback and single-worker boundary
│   │   ├── market_data/  amm/  strategy/  agents/
│   │   ├── references/   risk/ execution/ accounting/
│   │   ├── simulation/   research_replay/ research/ml/ terminal/ infrastructure/ api/
│   │   └── dependencies.py / diagnostics.py
│   ├── scripts/                  # terminal schema generator
│   └── tests/                    # pytest unit/integration/acceptance
├── frontend/
│   ├── package.json / package-lock.json / vite.config.ts
│   ├── src/
│   │   ├── main.tsx / App.tsx
│   │   ├── pages/                # thirteen active operator screens
│   │   ├── components/           # charts, controls, tables, visual evidence
│   │   ├── api/                  # typed REST consumer
│   │   ├── stores/               # accepted terminal and display preferences
│   │   ├── hooks/                # socket/history/navigation subscriptions
│   │   ├── utils/                # validation, freshness, financial formatting
│   │   ├── contracts/            # generated terminal.schema.json
│   │   ├── types/                # TypeScript domain/wire data contracts
│   │   └── styles.css / phase*.css
│   └── tests/                    # Node/contract + optional browser scripts
├── docs/                         # architecture, domain deep dives, acceptance
└── scripts/                      # local startup and source ZIP packaging
~~~

The repository includes historical styles and components alongside active ones; presence of a file alone does not imply it is mounted into a current route. Python `__init__.py` files mark package/import surfaces; use the package README and import references to identify their actual public exports.

## 3. Dependency/authority graph

~~~text
Hyperliquid public market / explicit DEMO      Optional external oracle sources
               │                                 │
               ▼                                 ▼
     market_data + perp_context          references (consensus)
               │                                 │
               ├─> fair_value / perp_policy      │
               ▼                                 │
       amm virtual-reserve curve                 │
               ▼                                 │
      normalized quote discretizer               │
               ▼                                 │
       strategy inventory + L2/volatility        │
               ▼                                 │
          strategy_quotes                        │
               ▼                                 │
       agent supervisor (bounded advice) <───────┤
               ▼                                 │
            agent_quotes                         │
               ▼                                 ▼
          RiskFirewall <──── inventory / positions / vault / venue uncertainty
               ▼
      structurally validated risk quotes
               ▼
       FinalQuoteAuthorization ──────────────┐
               │                            │
               ▼                            │  versions / fingerprints /
        OrderManager + lock <────────────────┘  last-moment authority recheck
               ▼
    PAPER fill simulation / guarded TESTNET
               ├──────────> accounting ledger / vault ──> risk/capital next cycle
               ├──────────> agent fill telemetry
               └──────────> terminal read-only publication
                                       │
               ┌───────────────────────┴─────────────────────┐
               ▼                                             ▼
        /ws/terminal                                 REST history/events
               │                                             │
               ▼                                             ▼
        validated Zustand state                         TanStack Query
               └────────────────────┬────────────────────────┘
                                    ▼
                     React operator terminal (no authority)
~~~

The runtime is **not** a chain of independently authoritative autonomous agents. Agents may recommend bounded, conservative changes. Mathematical quote generation cannot sign or transmit. Risk and final authorization gate CREATE/REPLACE; CANCEL is allowed to remove risk even when new-order authority is unavailable. The React client displays/requests, but cannot grant its own trading permission.

### 3.1 Process creation, startup and shutdown

1. `app.main` loads `Settings` from environment/optional root `.env`, builds the FastAPI app and mounts REST under the configured `/api/v1` plus `/ws/terminal`.
2. The FastAPI lifespan enforces `validate_local_deployment()`, creates **one** `HyperAmmRuntime` and **one** `SimulationExecutor`; `app.state` owns them.
3. If `REDIS_ENABLED` is opted in, an optional `RedisInfrastructure` and `RedisTerminalTransport` are created; `REDIS_RESEARCH_ENABLED` can wrap research admission. Redis never becomes the engine, ledger or risk authority.
4. `runtime.start_services()` starts the selected normalized feed and runtime tasks. The terminal publisher creates immutable display observations on approximately a one-second cadence.
5. API dependencies retrieve the runtime from `request.app.state.runtime`. Request handlers must not instantiate a second trading engine.
6. Lifespan shutdown joins research work, stops runtime services and closes transport/Redis resources in owned order. Lifecycle lock precedes execution lock when both are needed; feed transport awaits must not deadlock the execution lock.

### 3.2 A live quote cycle

1. `MarketDataService` yields validated ordered BBO/L2; `PerpContextService` may provide mark/oracle/funding/OI context. Invalid/stale LIVE data does **not** fall back silently to DEMO.
2. `calculate_fair_value` computes market fair value; `PerpContextPolicy` may produce a bounded strategy reference.
3. `QuoteEngine` creates neutral AMM curve quotes (constant-product or concentrated), applies inventory hard limits/skew, then conservative realized-volatility/L2-imbalance widening and sizing.
4. `AgentSupervisor` consumes immutable accepted evidence/telemetry and emits bounded pre-risk quote recommendations; SHADOW predictions remain display-only.
5. `ReferenceService` supplies source timestamps, consensus/quality/deviation, so `RiskFirewall` can choose NORMAL, WIDEN, REDUCE or HALT using evidence, exposure, venue uncertainty and vault/capital.
6. After quote normalization and structural checks, `FinalQuoteAuthorization` hashes and versions the bound material state, including market/inventory/perp/reference/agent/risk/accounting.
7. `OrderManager` compares authorized desired levels with resting evidence (KEEP/CREATE/REPLACE/CANCEL). The shared execution lock and last-moment runtime authority callback revalidate the **concrete** request before CREATE/REPLACE.
8. PAPER deterministic touch/cross fills or guarded TESTNET venue/account observations feed agent telemetry and `AccountingService`. Risk consumes updated economics and capital reservation on later cycles. Observations are copied into the terminal, never used as a second authorization path.

**Identity caution.** Terminal sequence IDs, order client IDs, runtime material versions, final-authorization hashes, accounting ledger identities and simulation fingerprints each have distinct meanings. They do not automatically prove complete raw provider history, durable replay or build provenance. See [Architecture](docs/ARCHITECTURE.md).

### 3.3 Emergency kill and recovery

`POST /api/v1/risk/kill` invokes runtime kill handling: revoke future create permission, serialize with in-flight execution, cancel known strategy orders and latch the stop state. If cancellation is unconfirmed, do not claim all orders disappeared. `POST /api/v1/risk/resume` uses existing safety/reconciliation checks to clear the manual latch; **resume does not implicitly start** the strategy. Automatic firewall HALT/recovery is distinct from the manual latch. The Header/QuickStrategyControl React buttons are clients, not alternative authority.

### 3.4 Accounting and PAPER economics

Confirmed normalized fills feed `AccountingService`; the append-only idempotent ledger records trade/fee/funding economic identities and fingerprint linkage. Shared average-cost position transitions derive realized/unrealized PnL, equity, peak/drawdown and capital reservations. A fill/ledger mismatch makes authority unavailable rather than silently adjusting economic truth. TESTNET exposes only supported verified account/position economics and must keep unsupported fields partial/unavailable; no custody or durable database is implied.

### 3.5 Research is isolated

`SimulationExecutor` runs bounded scenarios/grid optimization in isolated PAPER/DEMO state, reusing the production strategy, risk, execution and accounting components with deterministic inputs/clocks. Results are evidence, not strategy deployment or permission to order. Optional offline ML dataset/training/evaluation files are separate from live runtime; JSON classifier artifacts can be loaded for SHADOW inference only.


## 4.1 Backend package: `market_data/`

Normalizes LIVE Hyperliquid and explicit DEMO L2/market/perpetual evidence; enforces timestamps, versions and freshness.

**Wiring:** Hyperliquid SDK or DEMO → MarketDataService → QuoteEngine, ReferenceService, RiskFirewall and TerminalService.

**Domain reference:** [`backend/app/market_data/README.md`](backend/app/market_data/README.md).

| Source | Responsibility |
|---|---|
| [`history.py`](backend/app/market_data/history.py) | Bounded unique normalized midpoint history used by Phase 6 volatility and agent research signals. |
| [`hyperliquid.py`](backend/app/market_data/hyperliquid.py) | Hyperliquid public market-data adapter and normalization logic. |
| [`mock.py`](backend/app/market_data/mock.py) | Deterministic DEMO data source used for local development/tests; it remains explicitly simulated. |
| [`models.py`](backend/app/market_data/models.py) | Normalized market/book/level contracts, data mode, timestamps, freshness and sequence metadata. |
| [`perp_context.py`](backend/app/market_data/perp_context.py) | Normalizes mark, oracle, funding, open interest and account-position context; includes deterministic DEMO context. |
| [`service.py`](backend/app/market_data/service.py) | Starts/stops the selected operational adapter, accepts ordered updates, exposes the current snapshot and notifies runtime listeners. |
| [`live_models.py`](backend/app/market_data/live_models.py), [`live_observations.py`](backend/app/market_data/live_observations.py) | Phase 15 independent read-only native snapshot models and service; never changes operational market selection. |
| [`live_stream_models.py`](backend/app/market_data/live_stream_models.py), [`live_streams.py`](backend/app/market_data/live_streams.py), [`live_history.py`](backend/app/market_data/live_history.py) | Phase 15 bounded SDK stream lifecycle, retained evidence, freshness, generation and history with explicit gaps. |

## 4.2 Backend package: `amm/`

Contains pure Decimal virtual-pool, concentration, curve sampling, normalization and quote diagnostics.

**Wiring:** Perpetual/fair-value strategy reference → virtual reserves/curve → normalized neutral quote ladder → QuoteEngine.

**Domain reference:** [`backend/app/amm/README.md`](backend/app/amm/README.md).

| Source | Responsibility |
|---|---|
| [`concentrated.py`](backend/app/amm/concentrated.py) | Applies bounded concentration weighting so more of the fixed liquidity budget can sit near the active reference range. |
| [`constant_product.py`](backend/app/amm/constant_product.py) | Core `x * y = k` invariant, marginal-price and virtual swap calculations. |
| [`diagnostics.py`](backend/app/amm/diagnostics.py) | Read-only effective liquidity grouped by executable price, exposing logical slot collapse without changing order placement. |
| [`discretizer.py`](backend/app/amm/discretizer.py) | Compiles mathematical curve output into normalized CLOB bids/asks using tick size, size precision, budgets and no-cross rules. |
| [`liquidity_curve.py`](backend/app/amm/liquidity_curve.py) | Samples the virtual curve and derives liquidity/reserve movement across quote levels. |
| [`models.py`](backend/app/amm/models.py) | AMM models such as virtual pool state, curve points and quote-lineage fields. |
| [`numeric.py`](backend/app/amm/numeric.py) | Shared Decimal guards, executable quote-distance calculation, and up/down size quantization rules. |
| [`virtual_reserves.py`](backend/app/amm/virtual_reserves.py) | Initializes virtual reserves and recenters the pool around a supplied strategy reference. |

## 4.3 Backend package: `strategy/`

Turns normalized market evidence and the AMM ladder into inventory/perp/volatility-adapted pre-agent proposals.

**Wiring:** Market/perp context + AMM → inventory and market adaptation → strategy_quotes → AgentSupervisor.

**Domain reference:** [`backend/app/strategy/README.md`](backend/app/strategy/README.md).

| Source | Responsibility |
|---|---|
| [`fair_value.py`](backend/app/strategy/fair_value.py) | Computes the normalized market fair value from valid market state. |
| [`inventory.py`](backend/app/strategy/inventory.py) | Phase 5 inventory state, reservation-price skew, side-size skew and hard-limit side suppression. |
| [`market_adaptation.py`](backend/app/strategy/market_adaptation.py) | Phase 6 bounded realized-volatility and top-N L2 imbalance decisions; widening/reduction transforms only. |
| [`models.py`](backend/app/strategy/models.py) | `StrategyConfig`, execution/data modes, strategy state and validated configuration. |
| [`perp_policy.py`](backend/app/strategy/perp_policy.py) | Phase 7 bounded mark/oracle/funding-based perpetual strategy reference. |
| [`quote_engine.py`](backend/app/strategy/quote_engine.py) | Composes fair value, virtual AMM, inventory, perp context and market adaptation into the pre-agent ladder. |

## 4.4 Backend package: `agents/`

Analyzes accepted evidence; composes bounded deterministic/heuristic recommendations and observational ML SHADOW.

**Wiring:** Strategy proposals + telemetry/references/perp → AgentSupervisor → agent_quotes → RiskFirewall.

**Domain reference:** [`backend/app/agents/README.md`](backend/app/agents/README.md).

| Source | Responsibility |
|---|---|
| [`common.py`](backend/app/agents/common.py) | Shared utility functions used by agent policies and evidence calculations. |
| [`config.py`](backend/app/agents/config.py) | Versioned thresholds and constraints for supervisor and individual agent behavior. |
| [`evidence.py`](backend/app/agents/evidence.py) | Builds normalized immutable input evidence for deterministic/heuristic agents. |
| [`execution_quality.py`](backend/app/agents/execution_quality.py) | Measures observed capture, markout, churn and available PAPER execution-lifecycle quality. |
| [`liquidity_quality.py`](backend/app/agents/liquidity_quality.py) | Assesses top-N L2 depth, spreads, concentration, imbalance and market instability. |
| [`ml_features.py`](backend/app/agents/ml_features.py) | Fixed passive-adverse-v1 feature order, units and missing-input validation. |
| [`model_artifact.py`](backend/app/agents/model_artifact.py) | Validates bounded JSON shadow-model artifact and fingerprint/provenance without executable deserialization. |
| [`models.py`](backend/app/agents/models.py) | Agent input/output/state and evidence/version/health contracts. |
| [`perp_crowding.py`](backend/app/agents/perp_crowding.py) | Heuristic funding/OI/basis crowding assessment from distinct timestamped perp observations. |
| [`predictive_adverse_selection.py`](backend/app/agents/predictive_adverse_selection.py) | Observational SHADOW-only adverse-fill inference; no quote/execution authority. |
| [`regime.py`](backend/app/agents/regime.py) | Heuristic market-regime classification using volatility, momentum, basis and reference context. |
| [`snapshot.py`](backend/app/agents/snapshot.py) | Published complete cycle agent-state snapshot used by API and terminal reads. |
| [`supervisor.py`](backend/app/agents/supervisor.py) | Conservatively combines agent recommendations and applies bounded quote transformations. |
| [`toxic_flow.py`](backend/app/agents/toxic_flow.py) | Observed post-fill adverse-selection/markout telemetry with immutable first-eligible horizon evidence. |

## 4.5 Backend package: `references/`

Maintains independent price-source health, consensus and outlier evidence; Yahoo is observational only.

**Wiring:** External and native price observations → ReferenceService → consensus/deviation evidence → firewall and agent evidence.

**Domain reference:** [`backend/app/references/README.md`](backend/app/references/README.md).

| Source | Responsibility |
|---|---|
| [`consensus.py`](backend/app/references/consensus.py) | Deterministic median/outlier/quorum policy and confidence classification. |
| [`models.py`](backend/app/references/models.py) | Provider IDs, transports, provider status, normalized evidence, consensus and deviation contracts. |
| [`providers.py`](backend/app/references/providers.py) | RedStone Live + HTTP fallback, Kraken, CoinGecko and supporting provider adapters/normalization. |
| [`service.py`](backend/app/references/service.py) | Owns provider lifecycles, combines native Hyperliquid evidence with external evidence, versions snapshots and wakes strategy recomputation. |
| [`yahoo.py`](backend/app/references/yahoo.py) | Optional Yahoo Finance research observation; explicitly excluded from the material price-reference/authorization quorum. |

## 4.6 Backend package: `risk/`

Evaluates exposure, provider disagreement, capital and kill/firewall state; binds the only final quote authorization.

**Wiring:** agent_quotes + references + inventory/accounting → RiskFirewall → conservative transformation → FinalQuoteAuthorization → execution gate.

**Domain reference:** [`backend/app/risk/README.md`](backend/app/risk/README.md).

| Source | Responsibility |
|---|---|
| [`authorization.py`](backend/app/risk/authorization.py) | Canonical SHA-256 fingerprints and `FinalQuoteAuthorization` binding quote/evidence/risk/agent/accounting versions. |
| [`firewall.py`](backend/app/risk/firewall.py) | Phase 8 exposure, reference deviation, liquidation, drawdown, capital and venue-uncertainty evaluation; state machine and conservative quote transform. |
| [`kill_switch.py`](backend/app/risk/kill_switch.py) | Manual kill/resume state handling used by the runtime. |
| [`limits.py`](backend/app/risk/limits.py) | Structural quote validation and execution-authority checks used close to transmission. |
| [`models.py`](backend/app/risk/models.py) | Core risk status model. |

## 4.7 Backend package: `execution/`

Reconciles authorized quote levels to orders, maintains PAPER fill state and guarded TESTNET venue interactions.

**Wiring:** authorized_quotes → reconciler/OrderManager + lock → PAPER or TESTNET; order/fill states → telemetry/accounting/terminal.

**Domain reference:** [`backend/app/execution/README.md`](backend/app/execution/README.md).

| Source | Responsibility |
|---|---|
| [`base.py`](backend/app/execution/base.py) | Common execution-adapter interface. |
| [`fills.py`](backend/app/execution/fills.py) | Bounded/simple fill storage helper. |
| [`hyperliquid.py`](backend/app/execution/hyperliquid.py) | Guarded TESTNET adapter, account inventory reconciliation, owned SDK cleanup and position/account normalization. |
| [`models.py`](backend/app/execution/models.py) | Normalized order request, strategy order and fill contracts. |
| [`order_manager.py`](backend/app/execution/order_manager.py) | Serializes reconciliation, performs venue reconciliation when available, rechecks authority before CREATE/REPLACE, and issues cancel/submit calls. |
| [`paper.py`](backend/app/execution/paper.py) | In-memory deterministic PAPER order/fill adapter used by runtime and simulation. |
| [`quote_reconciler.py`](backend/app/execution/quote_reconciler.py) | Deterministically compares desired quote levels with existing orders and emits KEEP/CREATE/REPLACE/CANCEL actions. |

## 4.8 Backend package: `accounting/`

Maintains deterministic noncustodial economic truth, immutable ledger chain and conservative capital sufficiency.

**Wiring:** fills/marks/funding → ledger/PnL/VaultSnapshot → capital/risk authority and read-only terminal.

**Domain reference:** [`backend/app/accounting/README.md`](backend/app/accounting/README.md).

| Source | Responsibility |
|---|---|
| [`config.py`](backend/app/accounting/config.py) | Research accounting configuration: initial capital, fees, funding/capital limits and retention behavior. |
| [`fees.py`](backend/app/accounting/fees.py) | Deterministic PAPER fee calculations and identities. |
| [`funding.py`](backend/app/accounting/funding.py) | Deterministic funding interval/economic calculations for research accounting. |
| [`ledger.py`](backend/app/accounting/ledger.py) | Append-only idempotent ledger, event identity/economic fingerprints and chained ledger fingerprint. |
| [`models.py`](backend/app/accounting/models.py) | Ledger/accounting/vault contracts, completeness and execution-accounting consistency state. |
| [`pnl.py`](backend/app/accounting/pnl.py) | Shared average-cost position transitions, reversal handling and PnL breakdown helpers. |
| [`service.py`](backend/app/accounting/service.py) | Stateful accounting authority coordinating fills, fees, funding, marks, reservations, snapshots, consistency checks and reconciliation. |
| [`vault.py`](backend/app/accounting/vault.py) | Capital reservation and vault-related helpers. |

## 4.9 Backend package: `simulation/`

Reuses strategy/risk/execution/accounting in isolated deterministic PAPER scenarios and bounded optimization.

**Wiring:** isolated scenarios/replay → production-stack components with PAPER only → metrics/fingerprints/optimizer → research REST.

**Domain reference:** [`backend/app/simulation/README.md`](backend/app/simulation/README.md).

| Source | Responsibility |
|---|---|
| [`config.py`](backend/app/simulation/config.py) | Simulation limits, accounting assumptions and optimization objective configuration. |
| [`engine.py`](backend/app/simulation/engine.py) | Recreates fresh strategy/agent/risk/execution/accounting state and runs the production pipeline frame-by-frame. |
| [`executor.py`](backend/app/simulation/executor.py) | Lifespan-owned single-slot research worker thread/private event loop so heavy research does not block FastAPI. |
| [`metrics.py`](backend/app/simulation/metrics.py) | Accumulates PnL, drawdown, inventory, fill, spread-capture, markout, churn, risk and regime metrics. |
| [`models.py`](backend/app/simulation/models.py) | Immutable datasets, frames, traces, metrics, candidate/optimization results and stable fingerprints. |
| [`optimizer.py`](backend/app/simulation/optimizer.py) | Deterministic bounded grid search over explicit strategy/agent allowlists with immutable safety fields, baseline and train/validation separation. |
| [`references.py`](backend/app/simulation/references.py) | Builds explicitly simulated provider evidence using the real reference contracts/policy. |
| [`replay.py`](backend/app/simulation/replay.py) | Bounded dataset/frame replay helpers. |
| [`scenarios.py`](backend/app/simulation/scenarios.py) | Built-in deterministic market/perp/reference stress scenarios. |
| [`service.py`](backend/app/simulation/service.py) | Research-facing facade that forces DEMO/PAPER strategy copies and exposes scenario/optimization operations. |
| [`version.py`](backend/app/simulation/version.py) | Code-owned simulation engine version used in provenance/fingerprints. |

**Phase 16 separation:** [`backend/app/research_replay/`](backend/app/research_replay/) owns immutable historical evidence/admission/replay adapters and typed receipts. It does **not** replace `simulation/replay.py` or create a second simulator; `simulation/engine.py` and the same one-slot worker remain authoritative for hypothetical PAPER execution.

## 4.10 Backend package: `terminal/`

Publishes read-only versioned snapshots/history/events without influencing the engine.

**Wiring:** runtime authoritative outputs → TerminalService snapshot → in-process or Redis observational fanout → /ws/terminal and React.

**Domain reference:** [`backend/app/terminal/README.md`](backend/app/terminal/README.md).

| Source | Responsibility |
|---|---|
| [`history.py`](backend/app/terminal/history.py) | Bounded in-memory current-session history, supported ranges and deterministic response sampling. |
| [`models.py`](backend/app/terminal/models.py) | Code-owned terminal contract version, `TerminalSnapshot`, history points, events and health models. |
| [`service.py`](backend/app/terminal/service.py) | Builds observations, assigns process/session/sequence metadata, appends safe history, aggregates health and normalizes/redacts structured events. |

## 4.11 Backend package: `api/`

Thin REST/WebSocket routers that delegate into lifespan-owned runtime/research services.

**Wiring:** HTTP controls/read endpoints → app.state.runtime; heavy research → app.state.simulation_executor; WS → serialized transport.

**Domain reference:** [`backend/app/api/README.md`](backend/app/api/README.md).

| Source | Responsibility |
|---|---|
| [`accounting.py`](backend/app/api/accounting.py) | Read-only vault, PnL, position, ledger and accounting-event endpoints. |
| [`agents.py`](backend/app/api/agents.py) | Read-only Phase 9 agent state/events. |
| [`health.py`](backend/app/api/health.py) | Runtime/service health summary. |
| [`markets.py`](backend/app/api/markets.py) | Normalized market and order-book reads. |
| [`orders.py`](backend/app/api/orders.py) | Read-only order/fill views. |
| [`positions.py`](backend/app/api/positions.py) | Normalized inventory/position observability. |
| [`risk.py`](backend/app/api/risk.py) | Risk state/evidence/events/final authorization plus manual kill/resume controls. |
| [`simulation.py`](backend/app/api/simulation.py) | Bounded research scenario and optimizer endpoints using `SimulationExecutor`. |
| [`strategy.py`](backend/app/api/strategy.py) | Strategy state/config plus approved start/stop/update controls and AMM/market/perp summaries. |
| [`terminal.py`](backend/app/api/terminal.py) | Read-only bounded terminal history/events APIs. |
| [`websocket.py`](backend/app/api/websocket.py) | Primary current-state `/ws/terminal` stream. |
| [`live_markets.py`](backend/app/api/live_markets.py), [`live_market_streams.py`](backend/app/api/live_market_streams.py) | Phase 15 separate read-only public-market REST/WebSocket observation. |
| [`research_market_comparison.py`](backend/app/api/research_market_comparison.py) | Observed-versus-hypothetical comparison, no execution. |
| [`research_markets.py`](backend/app/api/research_markets.py), [`research_vault.py`](backend/app/api/research_vault.py) | Isolated research market catalog, presets and assumptions. |
| [`historical_replay.py`](backend/app/api/historical_replay.py) | Phase 16 local read-only catalog/provenance and computational replay with no ingestion or signer interface. |

## 5. Backend top-level and optional infrastructure

| Source | Role |
|---|---|
| [`config.py`](backend/app/config.py) | Pydantic settings loaded from environment and optional root .env; mode/provider/Redis/testnet switches. |
| [`dependencies.py`](backend/app/dependencies.py) | FastAPI dependency that retrieves the lifespan-owned runtime from app.state. |
| [`deployment.py`](backend/app/deployment.py) | Loopback-only/single-worker launch and request boundary; not user authentication. |
| [`diagnostics.py`](backend/app/diagnostics.py) | Sanitizes public diagnostics, sensitive paths and credential-like errors. |
| [`main.py`](backend/app/main.py) | FastAPI application factory module and lifespan wiring for runtime, research executor, optional Redis and routers. |
| [`runtime.py`](backend/app/runtime.py) | HyperAmmRuntime: authoritative composition root, lifecycle/execution locking, strategy/risk/accounting pipeline and terminal publisher. |

### 5.1 Infrastructure and offline research

**`backend/app/infrastructure/`**

| Source | Role |
|---|---|
| [`redis.py`](backend/app/infrastructure/redis.py) | Optional redis.asyncio wrapper, health reporting, bounded Redis leases/admission and TTL infrastructure. |
| [`research.py`](backend/app/infrastructure/research.py) | Optional shared research admission/status/result mirrors around the unchanged local SimulationExecutor. |
| [`terminal_transport.py`](backend/app/infrastructure/terminal_transport.py) | Latest-only in-process transport and opt-in Redis mirror/relay; no trading-state ownership. |

**`backend/app/research/ml/`**

| Source | Role |
|---|---|
| [`dataset.py`](backend/app/research/ml/dataset.py) | Builds deterministic offline labeled datasets from typed historical normalized evidence. |
| [`shadow_evaluation.py`](backend/app/research/ml/shadow_evaluation.py) | Evaluates observational shadow predictions separately from execution or strategy authority. |
| [`training.py`](backend/app/research/ml/training.py) | Offline optional scikit-learn logistic model training/validation CLI and inert JSON artifact generation. |
| [`validation.py`](backend/app/research/ml/validation.py) | Research dataset and validation split/metric constraints for offline modeling. |

**Redis boundary:** Optional `REDIS_ENABLED` provides latest-only serialized terminal Pub/Sub/cache, expiring client admission, heartbeat, and optional bounded research admission/result mirrors. It does **not** distribute economic decision state, enable multiple Uvicorn workers, or add operator authentication. `InProcessTerminalTransport` remains the ordinary local path. See [Redis runtime](docs/REDIS.md) and [Redis design](docs/REDIS_DESIGN.md).

**Configuration and safety:** [`config.py`](backend/app/config.py) controls backend-only credentials/provider enables. [`deployment.py`](backend/app/deployment.py) enforces loopback, host/origin and single-worker boundaries; it is not identity-based authorization. `.env` and private keys are not part of the repo's tracked source.


## 6. Frontend: boot, state and routes

**Bootstrap:** [`main.tsx`](frontend/src/main.tsx) mounts React StrictMode inside TanStack Query; [`App.tsx`](frontend/src/App.tsx) starts the terminal socket, reads validated Zustand state, applies the display-only freshness projection, loads health, and renders one page by the typed route registry.

**Page routing:** [`navigation.ts`](frontend/src/utils/navigation.ts) defines thirteen canonical hash URLs plus additive workspace routes, [`usePageNavigation.ts`](frontend/src/hooks/usePageNavigation.ts) subscribes to URL changes, and [`Sidebar.tsx`](frontend/src/components/Sidebar.tsx) uses accessible links. Refresh/back/forward preserve the active page. `Planned.tsx` is not one of the thirteen live routes.

**Rendering contract:** UI receives `TerminalState` from [`index.ts`](frontend/src/types/index.ts) after the runtime JSON schema validation. It does not import Python domain implementations or recompute authorization. Financial values often arrive as Decimal strings. Chart-only conversions may use JS numbers; order evidence sorting uses exact decimal-aware logic when material precision matters.

### 6.1 Pages and what they consume

| Page module | Operator purpose |
|---|---|
| [`Agents.tsx`](frontend/src/pages/Agents.tsx) | Supervisory-agent readiness, evidence, reasons and SHADOW observation. |
| [`AmmSettings.tsx`](frontend/src/pages/AmmSettings.tsx) | Advanced strategy configuration and settings editor host. |
| [`Analytics.tsx`](frontend/src/pages/Analytics.tsx) | Performance, history, attribution and risk/research analytics. |
| [`Dashboard.tsx`](frontend/src/pages/Dashboard.tsx) | Primary workspace: KPI cards, chart, book, controls, liquidity and recent execution. |
| [`Execution.tsx`](frontend/src/pages/Execution.tsx) | Active/recent order evidence, status filters/sorting, expandable rows, fills and reconciliation timeline. |
| [`Logs.tsx`](frontend/src/pages/Logs.tsx) | Read-only structured terminal and operational event history. |
| [`Markets.tsx`](frontend/src/pages/Markets.tsx) | Market microstructure, L2 book, price chart, perp context and references. |
| [`Planned.tsx`](frontend/src/pages/Planned.tsx) | Legacy/planned-page placeholder component; not an active route in the 13-page navigation. |
| [`PortfolioResearch.tsx`](frontend/src/pages/PortfolioResearch.tsx) | Existing native BTC/ETH/SOL portfolio research, modeled capital/stress/provenance and Institutional overview. |
| [`Risk.tsx`](frontend/src/pages/Risk.tsx) | Manual kill, firewall/authorization status, projected exposure and risk events. |
| [`Settings.tsx`](frontend/src/pages/Settings.tsx) | Local terminal display preferences and diagnostic settings. |
| [`Simulation.tsx`](frontend/src/pages/Simulation.tsx) | Scenario simulation and bounded research optimization user interface. |
| [`Strategy.tsx`](frontend/src/pages/Strategy.tsx) | Strategy control, quote-stage/lineage detail, AMM and inventory/perp panels. |
| [`Vault.tsx`](frontend/src/pages/Vault.tsx) | Research accounting, equity/PnL, ledger and provenance observability. |

### 6.2 Components by responsibility

| UI component | Role |
|---|---|
| [`AccountingLedger.tsx`](frontend/src/components/AccountingLedger.tsx) | Read-only ledger rows and accounting provenance. |
| [`AgentPanel.tsx`](frontend/src/components/AgentPanel.tsx) | Agent-specific status, outputs and explanatory evidence. |
| [`Badge.tsx`](frontend/src/components/Badge.tsx) | Compact severity/status label. |
| [`EffectiveLiquidity.tsx`](frontend/src/components/EffectiveLiquidity.tsx) | Read-only distinct executable-price depth and logical-slot collapse warnings. |
| [`EventTimeline.tsx`](frontend/src/components/EventTimeline.tsx) | General retained events/history presentation. |
| [`ExecutionActivity.tsx`](frontend/src/components/ExecutionActivity.tsx) | Execution/reconciliation activity summary. |
| [`ExecutionTimeline.tsx`](frontend/src/components/ExecutionTimeline.tsx) | Phase 13.2.1 read-only order/reconciliation event timeline scoped to the observed session. |
| [`Header.tsx`](frontend/src/components/Header.tsx) | Selected market and current/historical mode/risk status; immediate manual kill control. |
| [`HistoryChart.tsx`](frontend/src/components/HistoryChart.tsx) | Retained terminal history plotted in financial series. |
| [`InventoryPanel.tsx`](frontend/src/components/InventoryPanel.tsx) | Position, targets and inventory policy state. |
| [`InventorySkewChart.tsx`](frontend/src/components/InventorySkewChart.tsx) | Inventory-skew visualization. |
| [`LiquidityCurve.tsx`](frontend/src/components/LiquidityCurve.tsx) | Visual representation of virtual-liquidity curve outputs. |
| [`LiquidityDistributionChart.tsx`](frontend/src/components/LiquidityDistributionChart.tsx) | Neutral/strategy/authorized quote distribution visualizations. |
| [`LiquidityPipeline.tsx`](frontend/src/components/LiquidityPipeline.tsx) | One quote-level lineage through the transformation and final-authorization stages. |
| [`MarketAdaptationPanel.tsx`](frontend/src/components/MarketAdaptationPanel.tsx) | Phase 6 volatility/L2-imbalance policy evidence. |
| [`MetricCards.tsx`](frontend/src/components/MetricCards.tsx) | Reusable statistic-card presentation. |
| [`NavIcon.tsx`](frontend/src/components/NavIcon.tsx) | Sidebar icon primitives added in Phase 13.1. |
| [`OrderBook.tsx`](frontend/src/components/OrderBook.tsx) | Normalized visible L2 bids/asks, spread and cumulative depth. |
| [`PerpContextPanel.tsx`](frontend/src/components/PerpContextPanel.tsx) | Mark/oracle/funding/OI and strategy-reference evidence. |
| [`PhaseStatus.tsx`](frontend/src/components/PhaseStatus.tsx) | Phase/status presentation helper. |
| [`PnlBreakdown.tsx`](frontend/src/components/PnlBreakdown.tsx) | PnL breakdown including realized/unrealized/funding/fees. |
| [`PriceChart.tsx`](frontend/src/components/PriceChart.tsx) | Price-series/chart component. |
| [`PriceLiquidityChart.tsx`](frontend/src/components/PriceLiquidityChart.tsx) | Lightweight Charts market/reference/authorized quote history with bounded timescales. |
| [`QuickStrategyControl.tsx`](frontend/src/components/QuickStrategyControl.tsx) | Approved strategy start/stop/kill/resume buttons and compact controls. |
| [`QuoteLadder.tsx`](frontend/src/components/QuoteLadder.tsx) | Pre-agent/post-agent/final quote tables with conservative order-evidence classification. |
| [`RecentExecution.tsx`](frontend/src/components/RecentExecution.tsx) | OrderTable; common order rows, filtering/sorting/details and recent activity. |
| [`RiskFirewallPanel.tsx`](frontend/src/components/RiskFirewallPanel.tsx) | Reference-source health, risk reasons and authorization/evidence display. |
| [`Sidebar.tsx`](frontend/src/components/Sidebar.tsx) | Thirteen preserved routes, mode-organized navigation, collapse setting and accessible mobile drawer. |
| [`SimulationPanel.tsx`](frontend/src/components/SimulationPanel.tsx) | Simulation output presentation helper. |
| [`StrategyAttribution.tsx`](frontend/src/components/StrategyAttribution.tsx) | Strategy movement/attribution evidence. |
| [`StrategyControls.tsx`](frontend/src/components/StrategyControls.tsx) | Config form, edit/dirty/reset/save/error workflows and backend validation messages. |
| [`SystemHealth.tsx`](frontend/src/components/SystemHealth.tsx) | Subsystem/transport health evidence. |
| [`TerminalBoundary.tsx`](frontend/src/components/TerminalBoundary.tsx) | React error boundary around the active page. |
| [`TerminalDiagnostics.tsx`](frontend/src/components/TerminalDiagnostics.tsx) | Envelope age, session, rejections and transport/source health. |
| [`TerminalKpis.tsx`](frontend/src/components/TerminalKpis.tsx) | Summary portfolio/position/equity/PnL/capital/quote health metrics. |
| [`TerminalPrimitives.tsx`](frontend/src/components/TerminalPrimitives.tsx) | Shared panel, metrics, empty/loading and status-banner UI. |
| [`VaultSummary.tsx`](frontend/src/components/VaultSummary.tsx) | Research vault/equity/capital summary. |
| [`YahooObservationPanel.tsx`](frontend/src/components/YahooObservationPanel.tsx) | Research-only Yahoo provider readings; never quote-authoritative. |

### 6.3 Hooks, stores, transport and utilities

**Hooks**

| File | Responsibility |
|---|---|
| [`useMobileNavigation.ts`](frontend/src/hooks/useMobileNavigation.ts) | Media-query subscription for responsive sidebar behavior. |
| [`usePageNavigation.ts`](frontend/src/hooks/usePageNavigation.ts) | Hash-route subscription with safe fallback and document navigation. |
| [`useTerminalHistory.ts`](frontend/src/hooks/useTerminalHistory.ts) | TanStack Query session-bound bounded terminal history reads. |
| [`useTerminalSocket.ts`](frontend/src/hooks/useTerminalSocket.ts) | Hook that owns/cleans up the current terminal WebSocket controller. |

**Zustand stores**

| File | Responsibility |
|---|---|
| [`display.ts`](frontend/src/stores/display.ts) | Persisted local UI settings: density, history range/size, collapsed sidebar and Starter/Pro/Institutional presentation preference. |
| [`terminal.ts`](frontend/src/stores/terminal.ts) | Zustand validated terminal snapshot, active/retired identity, sequence, freshness, connection and rejection counters. |

**Utilities**

| File | Responsibility |
|---|---|
| [`authorizationLineage.ts`](frontend/src/utils/authorizationLineage.ts) | Read-only final quote evidence checks and authorized fingerprint display. |
| [`effectiveLiquidity.ts`](frontend/src/utils/effectiveLiquidity.ts) | Aggregate normalized quotes at effective executable prices for display. |
| [`format.ts`](frontend/src/utils/format.ts) | Financial/date/status formatting helpers. |
| [`freshness.ts`](frontend/src/utils/freshness.ts) | Read-only aging/projection and source-price selection; never renews provider data. |
| [`navigation.ts`](frontend/src/utils/navigation.ts) | Thirteen-page typed hash-route registry, additive research workspace hashes and presentation mode grouping. |
| [`orderView.ts`](frontend/src/utils/orderView.ts) | Order status/mode evidence, exact Decimal parsing, filtering and sorting. |
| [`quoteEvidence.ts`](frontend/src/utils/quoteEvidence.ts) | Matches proposal/authorized quotes to conservative retained-order statuses. |
| [`terminalHistory.ts`](frontend/src/utils/terminalHistory.ts) | Bounded merge/sample utilities for chart history and session identity. |
| [`terminalIntegrity.ts`](frontend/src/utils/terminalIntegrity.ts) | Terminal 5s age/2s skew guards, ordering helpers and replay diagnostics. |
| [`terminalSocket.ts`](frontend/src/utils/terminalSocket.ts) | Single WebSocket controller with accepted-frame watchdog, bounded reconnect and generation ownership. |
| [`validateTerminal.ts`](frontend/src/utils/validateTerminal.ts) | Runtime validation of the versioned generated terminal schema. |

**REST:** [`client.ts`](frontend/src/api/client.ts) is the central fetch client for bounded history, accounting, risk, agents, simulation and allowed controls. [`vite.config.ts`](frontend/vite.config.ts) proxies `/api` to `http://127.0.0.1:8000` and `/ws` to `ws://127.0.0.1:8000` while Vite serves the frontend on port **5173**.

**WebSocket:** `startTerminalSocket()` owns one controller (also across StrictMode replacements). Opening the socket leaves health CONNECTING until a **schema-valid, timely, identity/sequence-valid** frame is accepted. Bad/stale/future/replayed frames cannot refresh `lastValidFrameAt`. Retired identities and out-of-order sequences are tracked conservatively, and stale/closed sockets reconnect with bounded backoff.

**Source freshness:** Envelope-time freshness is separate from underlying provider timestamps; a newly received JSON frame does not renew an old RedStone, Kraken, CoinGecko or Hyperliquid source. Display projections are observational. With historical/disconnected evidence, relevant pages identify last-known status instead of claiming current prices/active venue certainty.

**UI safety:** `QuickStrategyControl` and `Header` invoke established REST controls; they do not grant quote authority. `quoteEvidence` and `orderView` distinguish proposals, authorized levels, open/partial/unknown/historical order evidence. PR #43 added execution filters/sorting/details and a read-only reconciliation timeline without changing backend order states.

### 6.4 Versioned terminal schema

[`models.py`](backend/app/terminal/models.py) owns the Pydantic `phase12-v1` snapshot schema. [`generate_terminal_contract.py`](backend/scripts/generate_terminal_contract.py) is the generator; the committed artifact is [`terminal.schema.json`](frontend/src/contracts/terminal.schema.json). [`validateTerminal.ts`](frontend/src/utils/validateTerminal.ts) validates incoming JSON **before** it reaches accepted app state. Generated-schema currency should be checked; do not edit only the frontend JSON by hand, and do not paper over a mismatch by disabling tests.

### 6.5 Styles and build

[`styles.css`](frontend/src/styles.css) and tracked `frontend/src/phase*.css` are historical/current stylesheet layers; [`phase13.css`](frontend/src/phase13.css) contains the shared institutional dark visual foundation. [`package.json`](frontend/package.json) declares React, TypeScript, Vite, Zustand, TanStack Query and Lightweight Charts. `npm test` invokes [`run.cjs`](frontend/tests/run.cjs) to compile selected TypeScript modules then execute Node's case runner.


## 7. Interface boundaries and request mapping

| Trigger | Client/transport | Backend owner | Result/authority |
|---|---|---|---|
| Observe terminal | `useTerminalSocket` → `/ws/terminal` | `TerminalService` / `api.websocket` | Versioned read-only snapshot; **no mutation** |
| Read chart history/events | `useTerminalHistory` / REST | `api.terminal` → bounded history/event buffer | Current-session read-only data |
| Observe market/perp | Markets/Dashboard, REST/WS | `api.markets` / `api.strategy` | Normalized BBO/L2/mark/oracle/funding evidence |
| Change configuration | AMM Settings → `PUT /api/v1/strategy` | `api.strategy` → `runtime.update_config` | Backend-validated change; invalid configs return 422 |
| Start/stop | QuickStrategyControl → POST | `api.strategy` → runtime | Strategy intent with runtime guards |
| Emergency kill/resume | Header/Risk → POST | `api.risk` → runtime kill state | Backend latch + cancellation/reconciliation |
| Observe orders/fills | Execution/RecentExecution and REST | `api.orders` / terminal publisher | Retained order/fill **evidence**, not proof of all venue history |
| Observe risk/references | Risk and reference panels | `api.risk` | Snapshot, reasons, authorization, sources |
| Observe agents | Agents panel | `api.agents` | Read-only bounded agent state/events |
| Observe vault/ledger | Vault and REST | `api.accounting` | Read-only economic snapshots/ledger |
| Run scenario or optimize | Simulation → `api.simulation` | `SimulationExecutor` / SimulationService | Isolated PAPER research; never auto-deploy |
| Observe native BTC/ETH/SOL | Markets → `api.live_markets` / `api.live_market_streams` | Independent official SDK observation service | Read-only provider data, distinct from strategy evidence |
| Compare observation vs research | Markets → `api.research_market_comparison` | Bounded research comparison policy | Separate source epochs and hypothetical outputs |
| Browse admitted history | Replay Studio → `api.historical_replay` dataset/provenance GETs | Existing `HistoricalStorage` via shared executor | No raw archive download or browser ingestion |
| Run historical PAPER replay | Replay Studio → `api.historical_replay.run` | `research_replay.runner` / shared `SimulationExecutor` | Partial segment returns, zero live trading authority; 429 busy |

Typical API prefixes/routes are described in [README's API map](README.md) and directly under `backend/app/api/`. The OpenAPI explorer at `http://127.0.0.1:8000/docs` reflects current mounted REST handlers. WebSocket is `/ws/terminal`, outside the REST prefix.


## 8. Environment, installation and local operation

**Supported environment:** Python 3.12+ (package minimum), local Node/npm compatible with the checked-in Vite toolchain, one FastAPI worker bound to `127.0.0.1`. Run from repo root unless indicated.

~~~bash
cp .env.example .env
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

In a separate terminal:

~~~bash
cd frontend
npm ci
npm test
npm run typecheck
npm run build
npm run dev
~~~

Browser: `http://127.0.0.1:5173`; REST/OpenAPI: `http://127.0.0.1:8000/docs`. Convenience wrappers: [`run_backend.sh`](scripts/run_backend.sh) and [`run_frontend.sh`](scripts/run_frontend.sh). [`package_zip.sh`](scripts/package_zip.sh) creates a source ZIP while excluding local credentials, venv, node_modules and build/test caches.

**Dependencies:** [`pyproject.toml`](backend/pyproject.toml) defines core packages and `test`, `redis`, `ml`, `yahoo` optional extras. The declared direct NumPy dependency is currently retained as project policy, not the live Decimal math engine. `frontend/package-lock.json` pins npm resolution.

**Sample modes.** The sample environment uses `MARKET_DATA_MODE=DEMO` and `EXECUTION_MODE=PAPER`. Operational LIVE uses public Mainnet observations. Both sources require PAPER execution. [Sample environment](.env.example) · [Audit 4.0H-B acceptance](docs/AUDIT4_HB_ACCEPTANCE.md)

**Providers:** RedStone (primary external oracle, live with one-provider HTTP fallback), native Hyperliquid oraclePx, Kraken (independent exchange), CoinGecko (tertiary aggregate). Hyperliquid mid/mark supply separate venue/perp evidence. Yahoo is a research observation only and cannot enter quote authority. Provider health, source timestamps and quorum constraints are not browser freshness decisions.

**Redis:** Disabled by default. Enable only for its optional ephemeral terminal fanout, client admission and research coordination with a locally provisioned Redis instance. Disabling Redis must leave core local PAPER strategy operation functional. Remote/public deployment and multi-worker execution are **not** made safe by Redis.


## 9. Testing, fixture ownership and acceptance

**Core AMM/strategy/risk:** [`test_amm.py`](backend/tests/test_amm.py), [`test_api.py`](backend/tests/test_api.py), [`test_execution.py`](backend/tests/test_execution.py), [`test_integration.py`](backend/tests/test_integration.py), [`test_strategy_risk.py`](backend/tests/test_strategy_risk.py).

**Market/inventory/adaptation/perp:** [`test_phase5_inventory.py`](backend/tests/test_phase5_inventory.py), [`test_phase5_runtime.py`](backend/tests/test_phase5_runtime.py), [`test_phase6_market_adaptation.py`](backend/tests/test_phase6_market_adaptation.py), [`test_phase6_runtime.py`](backend/tests/test_phase6_runtime.py), [`test_phase7_perp_context.py`](backend/tests/test_phase7_perp_context.py), [`test_phase7_runtime.py`](backend/tests/test_phase7_runtime.py).

**Reference/firewall/provider:** [`test_phase82_redstone_http.py`](backend/tests/test_phase82_redstone_http.py), [`test_phase831_acceptance.py`](backend/tests/test_phase831_acceptance.py), [`test_phase8_authorization.py`](backend/tests/test_phase8_authorization.py), [`test_phase8_provider_observations.py`](backend/tests/test_phase8_provider_observations.py), [`test_phase8_references.py`](backend/tests/test_phase8_references.py), [`test_phase8_risk_firewall.py`](backend/tests/test_phase8_risk_firewall.py), [`test_phase8_runtime.py`](backend/tests/test_phase8_runtime.py), [`test_phase8_static.py`](backend/tests/test_phase8_static.py).

**Agents/ML shadow:** [`test_agent_expansion.py`](backend/tests/test_agent_expansion.py), [`test_phase9_agents.py`](backend/tests/test_phase9_agents.py), [`test_phase9_runtime.py`](backend/tests/test_phase9_runtime.py), [`test_phase9_static.py`](backend/tests/test_phase9_static.py).

**Simulation/optimization:** [`test_phase10_api.py`](backend/tests/test_phase10_api.py), [`test_phase10_executor.py`](backend/tests/test_phase10_executor.py), [`test_phase10_optimizer.py`](backend/tests/test_phase10_optimizer.py), [`test_phase10_scenarios.py`](backend/tests/test_phase10_scenarios.py), [`test_phase10_simulation.py`](backend/tests/test_phase10_simulation.py), [`test_phase10_static.py`](backend/tests/test_phase10_static.py).

**Ledger/vault/accounting:** [`test_phase11_accounting.py`](backend/tests/test_phase11_accounting.py), [`test_phase11_api_static.py`](backend/tests/test_phase11_api_static.py), [`test_phase11_fees_funding.py`](backend/tests/test_phase11_fees_funding.py), [`test_phase11_ledger.py`](backend/tests/test_phase11_ledger.py), [`test_phase11_runtime.py`](backend/tests/test_phase11_runtime.py), [`test_phase11_simulation.py`](backend/tests/test_phase11_simulation.py).

**Terminal, WS, frontend contracts:** [`test_audit_local_publisher.py`](backend/tests/test_audit_local_publisher.py), [`test_audit_read_observations.py`](backend/tests/test_audit_read_observations.py), [`test_audit_terminal_contract.py`](backend/tests/test_audit_terminal_contract.py), [`test_phase121_websocket_reliability.py`](backend/tests/test_phase121_websocket_reliability.py), [`test_phase122_amm_hardening.py`](backend/tests/test_phase122_amm_hardening.py), [`test_phase12_history.py`](backend/tests/test_phase12_history.py), [`test_phase12_static.py`](backend/tests/test_phase12_static.py), [`test_phase12_terminal.py`](backend/tests/test_phase12_terminal.py), [`test_phase12_websocket.py`](backend/tests/test_phase12_websocket.py).

**Redis optional transport/research:** [`test_redis_infrastructure.py`](backend/tests/test_redis_infrastructure.py), [`test_redis_lifespan.py`](backend/tests/test_redis_lifespan.py).

**Frontend Node cases:**

- [`agents.test.cjs`](frontend/tests/agents.test.cjs) — focused module/regression coverage for agents.
- [`audit-lineage.test.cjs`](frontend/tests/audit-lineage.test.cjs) — focused module/regression coverage for audit lineage.
- [`effective-liquidity.test.cjs`](frontend/tests/effective-liquidity.test.cjs) — focused module/regression coverage for effective liquidity.
- [`freshness.test.cjs`](frontend/tests/freshness.test.cjs) — focused module/regression coverage for freshness.
- [`navigation.test.cjs`](frontend/tests/navigation.test.cjs) — focused module/regression coverage for navigation.
- [`order-view.test.cjs`](frontend/tests/order-view.test.cjs) — focused module/regression coverage for order view.
- [`quote-evidence.test.cjs`](frontend/tests/quote-evidence.test.cjs) — focused module/regression coverage for quote evidence.
- [`terminal-integrity.test.cjs`](frontend/tests/terminal-integrity.test.cjs) — focused module/regression coverage for terminal integrity.
- [`terminal.test.cjs`](frontend/tests/terminal.test.cjs) — focused module/regression coverage for terminal.
- [`yahoo.test.cjs`](frontend/tests/yahoo.test.cjs) — focused module/regression coverage for yahoo.

**Integration harnesses:** [`socket-harness.cjs`](frontend/tests/socket-harness.cjs) exercises deterministic WebSocket scenarios, [`browser-phase131.py`](frontend/tests/browser-phase131.py) is a Chromium browser harness, and `docs/acceptance/phase1321/` records PR #43's scoped browser screenshots/results. Inspect required flags before running browser controls; use isolated DEMO/PAPER with signed TESTNET disabled.

**Schema acceptance:** `backend/tests/test_audit_terminal_contract.py` and nearby contract/static tests check generated terminal schema/validators. **Do not weaken schema currency checks**. Different installed Pydantic versions can change inline Decimal schema patterns, which must be investigated explicitly.

**Last verified PR #43 report (not a new test run):** frontend **213 passed**, TypeScript/build passed; backend with full extras **1,124 passed / 1 failed** on `test_generated_terminal_schema_is_current`, reported reproducible on Pydantic 2.13.5 and 2.12.5. Six-page DEMO/PAPER Chromium checks were reported; external provider, Redis service, signed TESTNET, macOS and long-soak acceptance remain separate. Documentation cannot mark those gates closed.

**Basic checks:**

~~~bash
cd backend
python -m pip install -e '.[test,ml,redis,yahoo]'
python -m pip check
python -m compileall -q app
python -m pytest -q

cd ../frontend
npm ci
npm test
npm run typecheck
npm run build
~~~

This docs-only PR must not claim to have fixed the existing Pydantic/schema issue.


## 10. Where to implement a change

| Want to change... | Ownership and recommended tests |
|---|---|
| Hyperliquid L2 normalization/reconnect | `market_data/hyperliquid.py`, `market_data/service.py`; market/perp/integration tests |
| Virtual invariant/reserve recentering | `amm/constant_product.py`, `amm/virtual_reserves.py`; AMM tests |
| Concentration, tick/size/quote feasibility | `amm/concentrated.py`, `amm/discretizer.py`, `amm/numeric.py`, `strategy/quote_engine.py`; Phase 12.2 tests |
| Inventory/volatility/perp reference | `strategy/inventory.py`, `strategy/market_adaptation.py`, `strategy/perp_policy.py`; Phase 5–7 tests |
| Independent provider or reference quorum | `references/providers.py`, `references/service.py`, `references/consensus.py`; Phase 8/provider tests; never silently expand provider votes |
| Agent recommendation or SHADOW features | `agents/`, `research/ml/`; Phase 9 + offline validation; no new execution authority |
| Risk posture or FinalQuoteAuthorization | `risk/firewall.py`, `risk/authorization.py`, `runtime.py`; adversarial risk and integration acceptance |
| Orders, cancellations, venue uncertainty | `execution/quote_reconciler.py`, `execution/order_manager.py`, adapters; execution/venue lifecycle tests |
| Fill/fee/funding/capital/ledger | `accounting/`; Phase 11 ledger/economic tests; avoid direct UI truth edits |
| Research scenarios/grid objectives | `simulation/`; Phase 10 deterministic research tests |
| Add or change REST routes | `api/` + app wiring + frontend API client + backend API tests |
| Terminal wire schema | `terminal/models.py` → generator → JSON contract → TypeScript validator + WS/API/browser tests |
| WebSocket transport/disconnect | `api/websocket.py`, `infrastructure/terminal_transport.py`, frontend socket/store; lifecycle/replay tests |
| UI screen/interaction | `frontend/src/pages/` and relevant components; Node tests, typecheck/build, actual browser |
| Risk/readiness labels in UI | Backend evidence fields + `utils/freshness.ts` + `utils/authorizationLineage.ts`; never fabricate current data |
| Local browser accessibility/navigation | `App.tsx`, `Sidebar.tsx`, nav hooks, `phase13.css`; navigation and Chromium tests |


## 11. Architecture constraints and technical debt

- **Single-process engine:** one authoritative `HyperAmmRuntime` under loopback-only local research. There is no supported remote/multi-operator authorization or multi-worker distributed order lifecycle.
- **No production persistence:** current PAPER, account/ledger and history are in-memory research state. Redis is ephemeral only; PostgreSQL is shown in design documents as a *future*, not a tracked implementation.
- **Market versus transport truth:** an open WebSocket does not imply fresh oracle/provider evidence, and a fresh terminal envelope does not imply that quotes are authorized.
- **Semantic versus physical quote levels:** logical level slots can collapse to the same executable tick. Phase 12.2 exposes observational effective liquidity but does not automatically choose a coalesce/trim/reject policy. See [Phase 12.2 acceptance](docs/PHASE122_ACCEPTANCE.md).
- **Testnet truth:** venue reconciliation/unknown orders and supported positions are not equivalent to a complete signed fill/fee ledger; unsupported details are intentionally unavailable.
- **Simulation truth:** deterministic PAPER crossing is not a backtest of real queue position, hidden liquidity, stochastic fills or real latency.
- **External acceptance:** macOS, real external providers, real Redis, signed TESTNET and extended soak can remain pending even when local tests pass. Phase 13.2 A–E UI work remained planned after PR #43.
- **Documentation versus implementation:** never infer that a README/roadmap future phase is an active import, route or safety feature. If behavior changes, update this guide and its owning domain document after checking source and tests.


## 12. Reference documents and provenance

Each file below exists in the inspected Git tree. Read the source code first for actual behavior; these provide deeper intent, formulas, audits, and historical acceptance records.

| Existing document | Topic |
|---|---|
| [`ACCOUNTING.md`](docs/ACCOUNTING.md) | Capital, ledger, PnL and accounting authority. |
| [`AGENTS.md`](docs/AGENTS.md) | Supervisor behavior, telemetry and optional SHADOW inference. |
| [`AMM_MATH.md`](docs/AMM_MATH.md) | Virtual constant-product and concentrated liquidity mathematics. |
| [`ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Primary architecture and safety/identity design. |
| [`HYPERLIQUID_INTEGRATION.md`](docs/HYPERLIQUID_INTEGRATION.md) | Hyperliquid public-data and guarded TESTNET adapter integration. |
| [`INVENTORY_SKEW.md`](docs/INVENTORY_SKEW.md) | Inventory policy formulas and hard-limit behavior. |
| [`MARKET_ADAPTATION.md`](docs/MARKET_ADAPTATION.md) | Volatility and top-N book adaptation constraints. |
| [`PERP_CONTEXT.md`](docs/PERP_CONTEXT.md) | Perpetual mark/oracle/funding/OI strategy context. |
| [`PHASE122_ACCEPTANCE.md`](docs/PHASE122_ACCEPTANCE.md) | Phase 12.2 local AMM quote hardening acceptance. |
| [`PHASE123_ACCEPTANCE.md`](docs/PHASE123_ACCEPTANCE.md) | Phase 12.3 frontend timestamp/session/replay acceptance. |
| [`PHASE131_ACCEPTANCE.md`](docs/PHASE131_ACCEPTANCE.md) | Phase 13.1 navigation/design/browser acceptance. |
| [`PHASE132_PARTIAL_EXECUTION_UX.md`](docs/PHASE132_PARTIAL_EXECUTION_UX.md) | PR #42 focused quote-ladder status integrity record. |
| [`PHASE1321_ACCEPTANCE.md`](docs/PHASE1321_ACCEPTANCE.md) | Phase 13.2.1 execution UX and browser acceptance; known backend schema failure. |
| [`REDIS_DESIGN.md`](docs/REDIS_DESIGN.md) | Preimplementation Redis state/authority inventory and design constraints. |
| [`REDIS.md`](docs/REDIS.md) | Implemented opt-in ephemeral transport/admission behavior. |
| [`REFERENCE_INTEGRITY.md`](docs/REFERENCE_INTEGRITY.md) | Provider policy, quorum and outlier detection. |
| [`RISK_FIREWALL.md`](docs/RISK_FIREWALL.md) | Risk decisions, exposure, authorization and escalation. |
| [`ROADMAP.md`](docs/ROADMAP.md) | Phase delivery and pending acceptance gates. |
| [`SIMULATION.md`](docs/SIMULATION.md) | Deterministic scenarios, PAPER replay and bounded optimizer. |
| [`TERMINAL.md`](docs/TERMINAL.md) | Terminal observation contract, history, frontend and WebSocket integration. |

Additional root documents: [`README.md`](README.md), [`Summary.md`](Summary.md), [`AUDIT_REPORT_1.0.md`](AUDIT_REPORT_1.0.md), [`AUDIT_REPORT_2.0.md`](AUDIT_REPORT_2.0.md), [`LICENSE`](LICENSE) and [`.gitignore`](.gitignore). The tracked `backend/app/*/README.md` files serve as per-domain entry guides.

### Maintenance rule

Before modifying this guide in later phases, recheck the repository tree and the real import/call graph. Update file roles, routes, examples, authoritative boundaries and acceptance status together. **Treat a recorded PR test count as historical evidence, never as a new passing run.**

---
**Revision inspected:** `50f6ab9b42cbd72f905b2ffc319f0ea90b7252c4` — merged PR #43. **Purpose:** documentation and navigation only; this file introduces no runtime behavior, schema change, API endpoint or execution permission.


## Phase 13.3.1 — Agents and Vault workspace additions

Implemented against verified main `616ab5b7dc1b48c2573cad5c4f41dffadc4cf1c4`.
The original source inventory above remains historical; these changes add
presentation and client attribution safeguards without backend domain changes.
See [acceptance](docs/PHASE1331_ACCEPTANCE.md) for actual results and limitations.

| Source | Responsibility |
| --- | --- |
| [`AgentDetails.tsx`](frontend/src/components/agents/AgentDetails.tsx) | Six tailored observation/recommendation/reason/evidence cards, exact available detail fields and version-matched input provenance. |
| [`AgentAuthoritySummary.tsx`](frontend/src/components/agents/AgentAuthoritySummary.tsx) | Separates reported agent recommendation, RiskFirewall, final authorization and execution observations; checks declared agent binding without claiming causal attribution. |
| [`AgentEvents.tsx`](frontend/src/components/agents/AgentEvents.tsx) | Typed existing GET event response, agent filtering, manual refresh, bounded retention and terminal-only historical fallback. |
| [`AccountingConsistency.tsx`](frontend/src/components/vault/AccountingConsistency.tsx) | Backend CONSISTENT/DIVERGED/UNAVAILABLE status and supported fill counts/timestamps; no repair action. |
| [`AccountingProvenance.tsx`](frontend/src/components/vault/AccountingProvenance.tsx) | Versions, source/completeness, full inspectable fingerprints and session scope. |
| [`useResearchSession.ts`](frontend/src/hooks/useResearchSession.ts) | Observes accepted terminal store transitions; a connection epoch rejects requests across reconnects even if React batches transitions. |
| [`researchEvidence.ts`](frontend/src/utils/researchEvidence.ts) | Session freshness, ledger response/context matching, bounded event validation and exact decimal presentation. |
| [`phase1331.css`](frontend/src/phase1331.css) | Research-page-scoped dark terminal layout, responsive cards, keyboard details and scrollable financial tables. |
| [`research-workspace.test.cjs`](frontend/tests/research-workspace.test.cjs) | Agent/accounting evidence, precision, filtering, authority and deferred-request regressions. |
| [`browser-phase1331.py`](frontend/tests/browser-phase1331.py) | Optional real Chromium local acceptance, isolated read-only browser fixtures and dedicated backend stop/restart. |

Existing Agents/Vault routes, AgentPanel, VaultSummary, PnlBreakdown and
AccountingLedger are enhanced. AgentPanel retains its compact Dashboard default;
only the Agents route selects the workspace variant. Badge, TerminalPrimitives,
format utilities, exactDecimal, API client, terminal store and Analytics SessionCharts
are reused. Analytics implementation remains unchanged. Ledger filtering keeps
backend newest-first sequence order; it does not introduce financial calculations
or sorting through binary floating-point values. The static backend UI guard follows
the relocated consistency component and session-keyed Vault mount while retaining
read-only route/custody protections.

`GET /agents/events` is an oldest-first array of retained events with a 250 limit;
`GET /accounting/ledger` provides newest-first rows plus mode/market/version/hash,
not a terminal session ID. Queries bind process/session and connection epoch, consume
AbortSignal and check accepted terminal evidence again after completion. Ledger
responses additionally match mode/market/version/fingerprint at request and render.
No previous-session placeholder is shown. Identical genesis fingerprints alone
cannot prove session provenance; this residual wire limitation is documented.

## Phase 13.3.2 — Analytics and isolated research studio

Implemented on freshly fetched `8085c5810ce72169f63a0a6c3a0619741b518852`, with
PRs #43–#45 verified merged. This extends the historical inventories above;
[local acceptance](docs/PHASE1332_ACCEPTANCE.md) records actual tests, screenshots
and remaining gates. Backend application/contracts/economics remain unchanged.

| Source | Responsibility |
| --- | --- |
| [`Analytics.tsx`](frontend/src/pages/Analytics.tsx) | Backend session overview, range preferences/retention, four chart views, execution explanations and returned-observation distributions; exports the session-default shared Vault charts. |
| [`HistoryChart.tsx`](frontend/src/components/HistoryChart.tsx) | Existing Lightweight Charts with reconciled series/segments, signed baseline plots, units, exact readouts/tables, finite display coordinates and time or explicitly labeled frame axis. Missing values split contiguous series; resize/unmount cleans observers. |
| [`useTerminalHistory.ts`](frontend/src/hooks/useTerminalHistory.ts) | Abortable process/session/connection-epoch/range/size keyed reads, completion freshness/session checks and same-identity historical freeze; no previous-session placeholders. |
| [`terminalHistory.ts`](frontend/src/utils/terminalHistory.ts) | Preserved sequence/second-bucket compaction; backend-range availability fallback, bounded response checks, sample counts and once-only finite percentage coordinates. |
| [`StateDistribution.tsx`](frontend/src/components/StateDistribution.tsx) | Shared sample-count meters for returned session observations or reported simulated frame-state counts; no duration/causal claims. |
| [`Simulation.tsx`](frontend/src/pages/Simulation.tsx) | Backend catalog/descriptions, whole-frame validation, existing grids, captured request headers, one active submission, actionable errors and read-only result/provenance workflow. |
| [`SimulationPanel.tsx`](frontend/src/components/SimulationPanel.tsx) | Exact reported economic metrics and expandable execution/inventory/lifecycle/state evidence; backend return percent distinguished from fractional drawdown/rates. |
| [`SimulationTrace.tsx`](frontend/src/components/simulation/SimulationTrace.tsx) | Six separate units/series views from bounded actual response trace plus original frame timestamp/state details. Backend sequence is frame identity; same-second frames never collapse into terminal history. |
| [`CandidateComparison.tsx`](frontend/src/components/simulation/CandidateComparison.tsx) | Baseline/backend-ranked candidates, two selectors, separate strategy/agent updates, training/validation aggregates and scenario scores, full identities, missing scores and rejected reasons. |
| [`simulationResearch.ts`](frontend/src/utils/simulationResearch.ts) | Unchanged preset grids, validation bounds, synchronous request gate/generation retirement, unique-sequence trace bounds and display-only metric units. |
| [`phase1332.css`](frontend/src/phase1332.css) | Scoped Analytics/Simulation presentation using the existing dark palette and responsive research primitives. |
| [`analytics-simulation.test.cjs`](frontend/tests/analytics-simulation.test.cjs) | 48 focused range/session/series/gap/unit/trace/comparison/error regressions; registered in the existing runner. |
| [`browser-phase1332.py`](frontend/tests/browser-phase1332.py) | Optional local Uvicorn/Vite/Chromium acceptance, read-only browser fixtures, actual backend restart, real PAPER research and chart observer cleanup. |

`App.tsx` gives Analytics a process/session keyed mount and historical prop.
`useResearchSession` also accepts a missing terminal for shared history startup;
its synchronous epoch and existing ledger/event checks remain intact. The API
client adds history AbortSignal and research-specific error advice while preserving
existing 429 handling. No new endpoint or terminal parsing relaxation.

Analytics ranges use server `available_ranges`, not browser-clock filtering.
Unavailable saved ranges temporarily use SESSION without overwriting display
preferences; response samples and retention totals are separately labeled. REST
history has a session ID but **no process ID**; a client process/connection key is
an attribution safeguard, not authenticated server process identity. Vault retains
its session-default charts, accounting consistency/provenance and all Phase 13.3.1
safeguards. Agents/Vault/Dashboard are not redesigned in this phase.

Trace plotting uses display-only frame sequence coordinates and retains original
backend timestamps. Coordinate numbers never feed financial calculations; metric
values keep exact Decimal strings. `return_pct` already has percent units; other
reported fractional rates are scaled once. Simulation/optimizer results remain
isolated PAPER research, separate from runtime history. Backend ranking/objective,
fill assumptions, allowlists, risk/signing/accounting and live configuration are
unchanged; no candidate deployment, saved strategy registry or durable notebooks.

Final frontend **310 passed**, typecheck/build passed; backend **1124 passed,
1 known generated-schema failure**, with **173 focused passed**. Local Chromium
**72 route/viewport checks + 26 workflows**, including actual PAPER results,
restart and shared Vault charts, pass with zero page exceptions. These scoped
13.3C/D results do not complete 13.3E/F/full G, Phase 13.2A–E, macOS, external
providers/Redis, signed TESTNET or extended soak. Dedicated draft PR only.


## Phase 13.3.3 — Operational evidence and local configuration workspace

Implemented on verified current main `fc8c6303f4ac0114d11b1a6b1f2da30a55e7b315`,
with PRs #43–#46 merged. [Acceptance](docs/PHASE1333_ACCEPTANCE.md) records complete
file inventory, actual browser workflows/screenshots and unresolved external/schema
gates. Backend application, terminal contracts and economic authority are unchanged.

| Source | Responsibility |
| --- | --- |
| `pages/Logs.tsx` | Loaded-evidence summary, backend category/100–500 bounds, local search, display order, explicit response/error states and selected-record JSON download. |
| `hooks/useTerminalEvents.ts` | Abortable process/session/connection-epoch/category/limit query, pre/post completion checks, five-second current polling, zero inactive cache retention and same-identity historical freeze. |
| `utils/terminalEventView.ts` | Event response/session/type/bound checks, loaded-only search, stable timestamp/response-position ordering, missing-state text and explicit export field allowlist/metadata. |
| `components/EventTimeline.tsx` | Existing table with stable native row expansion, full EventDetails, null/zero distinctions, SIMULATED flag and neutral categories; Execution retains its existing empty-state contract. |
| `pages/Settings.tsx` | Grouped browser preferences, explicit four-default reset confirmation, persistence feedback and read-only runtime/authority evidence; works before initial terminal acceptance. |
| `stores/display.ts` | Existing persistence key; validated owned hydration/partialization and atomic reset of density/sidebar/range/history size. |
| `components/settings/ProviderHealthSummary.tsx` | Actual reference rows with backend hierarchy, exact prices, source/observation times, advancing ages, reported stale/status/error/transport and historical labels. No added provider/poller/authority. |
| `components/SystemHealth.tsx` | Preserved subsystem statuses/reasons; matching fresh session required for current badges. |
| `phase1333.css` | Scoped institutional Logs/Settings styling, responsive controls and local horizontal table scroll. |
| `tests/logs-settings.test.cjs` | 66 additional contract/search/order/identity/export/persistence/health regressions, registered without replacing prior cases. |
| `tests/browser-phase1333.py` | Optional real DEMO/PAPER twelve-route/19-workflow Chromium acceptance, actual dedicated backend restart and isolated event/provider/storage/race fixtures. |

App keys Logs by process/session and passes historical state to Logs/Settings.
The existing shared TerminalDiagnostics panel supplies transport ages/rejections;
its connection calculations are not duplicated. Events REST declares session but
no authenticated process ID: client checks protect attribution only. Export
preserves selected declared event fields/nulls and excludes extra diagnostics,
storage, credentials and search text. It is bounded evidence, not a full archive.

Display reset owns all four fields (including sidebar): Comfortable, Expanded,
SESSION and 600 observations. It never clears terminal/research/ledger evidence
or calls a trading API. Unavailable saved ranges retain Analytics' temporary
SESSION fallback. Backend settings are read-only; TESTNET eligibility does not
prove account/order acceptance. Provider freshness stays backend-reported at
emission; absent source budgets/configuration/Redis remain unavailable.

Final frontend **376 passed**, TypeScript/build passed. Backend **1124 passed,
1 known schema failure**, focused **182 passed**. Re-executed six-page browser
acceptance totals **216 route/viewport checks + 61 workflows**, zero page exceptions.
Phase 13.3A–G is implemented/locally accepted; Phase 13.2A–E, macOS, external
providers/Redis, signed TESTNET, extended soak and unrelated audit/schema gates
remain open. Dedicated draft PR only; no merge or production-readiness claim.

## Phase 14 — Research assumptions and controlled PAPER comparison

- `backend/app/simulation/research_vault.py`: narrow strict/frozen Decimal contract,
  explicit AccountingConfig/SimulationConfig mapping, versioned canonical hashes,
  proposal provenance, pure preview/differences and actual result deltas.
- `backend/app/simulation/presets.py`: Python-owned immutable catalog, version 1
  Conservative Capital / Balanced Research / High-Cost Stress definitions.
- `backend/app/api/research_vault.py`: GET presets, POST validation-only preview,
  bounded comparison requests and pre-parsing research-body limit. `main.py`
  registers routes and sanitized research validation errors.
- Existing simulation API adds optional validated `research`; legacy defaults
  remain. Existing service captures comparison inputs once and reuses one dataset,
  sequential engine runs and the existing executor/admission wrapper. Simulation
  and optimization outputs add nullable research provenance. Engine/accounting/
  optimizer mathematics and active runtime authority remain unchanged.
- `frontend/src/stores/researchVault.ts`: separate in-memory preset/draft/validation/
  selection state, synchronous request/draft/connection generations; no persistence
  or terminal/strategy writes. `utils/researchVault.ts`: exact textual percent
  movement and response validation.
- `components/vault/ResearchConfiguration.tsx`, `ResearchPresets.tsx`,
  `ResearchPreview.tsx`: appended Vault studio, preserving all capital/PnL/session
  chart/ledger/provenance components. `phase14.css` scopes responsive styles.
- Simulation captures selected research assumptions for runs and bounded grids,
  reuses SimulationPanel/SimulationTrace/CandidateComparison, and adds
  `components/simulation/ResearchComparison.tsx` for controlled actual results.
- Focused pytest and Node tests plus `frontend/tests/browser-phase14.py` cover
  contracts, economics, async retirement, worker isolation, real browser workflows
  and all twelve routes. [Phase 14 acceptance](docs/PHASE14_ACCEPTANCE.md) records
  actual validation and remaining gates; no Phase 15 implementation is implied.
## Phase 14.6 — Single selected native perpetual for isolated research

- `backend/app/market_data/hyperliquid_metadata.py`: lifespan-owned read-only
  official SDK native metadata worker/cache, strict universe validation and
  explicitly permitted DEMO fallback. It owns no operational feed or Exchange.
- `backend/app/simulation/market_profiles.py`: frozen BTC/ETH/SOL metadata/profile
  contracts, code-owned calibration/fingerprints, Decimal price/size rules and
  isolated strategy adaptation; hard inventory/risk limits remain unchanged.
- `backend/app/api/research_markets.py`: bounded GET catalog, separate from active
  runtime `/markets`; existing run/optimize/compare requests add optional strict
  `research_market`. A validated server profile is captured before admission.
- Existing scenarios, service, engine and optimizer carry one optional profile
  through their existing PAPER stack. Legacy paths remain compatible; selected
  scenarios and run provenance commit to profile identity and effective precision.
- `frontend/src/stores/researchMarkets.ts`: in-memory shared ETH-default selection,
  catalog/profile/generation/connection evidence. Accounting drafts stay in the
  existing narrow Research Vault store; terminal configuration is never written.
- `components/markets/ResearchMarketSelector.tsx`, `ResearchMarketDetails.tsx`,
  `utils/researchMarkets.ts`, `phase146.css`: backend catalog, strict response
  evidence, honest source/anchor/precision labels, loading/unavailable/retry UI.
  Existing Vault studio and Simulation controls/results reuse these components.
- `backend/tests/test_phase146_research_markets.py`,
  `frontend/tests/research-markets.test.cjs`, `frontend/tests/browser-phase146.py`:
  native SDK lifecycle, precision, all asset/scenario pairs, isolation, client
  response retirement and real Chromium/restart/viewport acceptance. See
  [PHASE146_ACCEPTANCE](docs/PHASE146_ACCEPTANCE.md) and
  [SIMULATION](docs/SIMULATION.md#phase-146--validated-single-native-perpetual-research-selection).

## Phase 15.1 — Read-only native live observation foundation

Implemented against freshly fetched main
`66dbe4f1d1e6ffd8832a99916ba927e0b284655c`, with PRs #43–#49 confirmed merged.
[Acceptance](docs/PHASE151_ACCEPTANCE.md) documents executed tests, exact
contracts/settings, changed files, existing schema failure and live network blocker.

| Source | Responsibility |
| --- | --- |
| `backend/app/market_data/live_models.py` | Frozen strict phase151-v1 BTC/ETH/SOL metadata/book/perp/snapshot/overview contracts; Decimal strings, source/receipt/cache ages, errors and limitations |
| `backend/app/market_data/live_observations.py` | Independent optional native SDK observer, validated symbol maps, pure observation normalizers, finite workers/admission, coalescing/cache, temporal integrity and owned cleanup |
| `backend/app/api/live_markets.py` | Typed GET overview/snapshot, availability HTTP codes and safe evidence; no runtime dependency |
| `backend/tests/test_phase151_live_markets.py` | Native evidence, actual SDK with intercepted HTTP, resource/lifecycle/deadline regressions and seeded real-runtime authority isolation |
| `frontend/src/types/index.ts` | Additive future REST consumer bindings; string financial values, nullable source timestamps and component states |

`main.py` owns this service in lifespan and registers its router; `config.py`
provides validated `LIVE_OBSERVATIONS_ENABLED=false` and resource/freshness options.
No startup network, operational market switching or observer-to-trading edge.
The existing metadata validator/native price rules and perpetual parsing/math
are reused. Separate typed observation models preserve source times and immutable
bounded depth without altering legacy operational normalizers. No terminal wire
schema or React navigation changes. Fixture acceptance and genuine external live
verification remain separate; Phase 15.2–15.5 are future work.

## Phase 15.2 — Independent live streams and provider health

Built on verified merged main `3ba75863ccd4d7b4c80bde6f600b5aecd5269762` after
PRs #49/#50. [Acceptance](docs/PHASE152_ACCEPTANCE.md) records actual checks and
external blockers. This is public multi-market observation alongside the single
operational runtime; observations never acquire trading authority.

| Source | Responsibility |
| --- | --- |
| `backend/app/market_data/live_streams.py` | One owned public SDK connection/single worker, six native subscriptions, bounded thread ingress, independent state/replay/freshness, REST barriers, reconnect and verified shutdown |
| `backend/app/market_data/live_stream_models.py` | Frozen additive phase152-v1 status/component/envelope/history contracts, Decimal strings and distinct process/generation/publication identities |
| `backend/app/market_data/live_history.py` | Per-market accepted component history, fixed retention, deduplication, eviction/gap counts and accurate receipt coverage |
| `backend/app/references/live_provider_mappings.py` | Explicit native/external mapping contracts and pure provider/source identity gates; optional collectors disabled |
| `backend/app/references/live_provider_integrity.py` | Native source roles/ages and honest disabled external rows; one venue group, authority NONE, no operational consensus |
| `backend/app/api/live_market_streams.py` | Bounded read-only browser admission, current initial envelope, structured send/disconnect/slow-client cleanup |
| Existing `live_markets.py`, `config.py`, `main.py` | Typed GET status/snapshot/history/references, validated opt-in/resource settings and lifespan ownership |
| Existing `live_observations.py` | Shared canonical full-depth identity and context financial-value helper, unchanged phase151-v1 REST lifecycle/cache/contracts |
| `backend/tests/test_phase152_*.py` | Native/SDK, integrity, provider, resource, cancellation/reconnect and seeded real-runtime authority acceptance |
| `frontend/src/types/index.ts`, `api/client.ts` | Strict nullable/string observation contracts and read-only GET helpers for future Phase 15.3 |
| `frontend/tests/phase152-live-contracts.test.cjs` | GET identity/signal behavior and TypeScript financial/time/authority compatibility checks |

Existing operational SDK socket readiness, native metadata validation, strict
Phase 15.1 book/context validation and Phase 7 financial arithmetic are reused.
No operational feed/ref/risk/execution/accounting redesign or terminal wire-schema
change is made. Phase 15.3 UI, 15.4 comparison and 15.5 final acceptance remain
separate planned milestones; external live stream acceptance is open.

## Phase 15.3 — Live Markets workspace

| Source | Responsibility |
| --- | --- |
| `frontend/src/pages/Markets.tsx`, `App.tsx` | Default operational view preserved; independent live workspace accessible with no terminal snapshot |
| `frontend/src/components/markets/Live*.tsx`, `phase153.css` | Exact native selector, overview/book/context/connection/providers/chart/history and responsive evidence |
| `frontend/src/stores/liveMarkets.ts`, `hooks/useLiveMarket.ts` | Nonpersistent observational selection and one owned native browser socket |
| `frontend/src/utils/liveMarketEvidence.ts`, `liveMarketSocket.ts` | Runtime validation, snapshot boundary, observer/generation/sequence retirement and bounded reconnect |
| `frontend/src/hooks/useLiveMarketHistory.ts`, `utils/liveMarketHistory.ts` | Bounded query isolation and deterministic source/receipt-time segments without interpolation |
| `backend/app/market_data/live_stream_models.py`, `live_streams.py` | Additive status observer/evaluation/budgets and matching nested envelope identity |
| `frontend/tests/phase153-*`, `browser-phase153.py`, `phase153_browser_backend.py` | Node validation and actual native Chromium loopback fixture acceptance |
| `backend/tests/test_phase153_live_terminal_acceptance.py` | Per-market boundary/custom-budget/restart and actual runtime isolation checks |

Existing Phase 15.1/15.2 APIs, operational components and authority remain intact.
No production execution route, new chart dependency or persistent raw data.
[Acceptance](docs/PHASE153_ACCEPTANCE.md) records 1554 backend/539 frontend passes
and 13 Chromium workflows at six viewports; genuine venue acceptance remains open.

## Phase 15.4 — Market vs Research comparison and explainability

| Source | Responsibility |
| --- | --- |
| `backend/app/simulation/models.py`, `engine.py` | Optional strict/frozen assumptions from the last actual dataset frame; no economics or existing fingerprint change |
| `backend/app/research_comparison/assumptions.py` | Actual BBO/context/levels extraction, frame/profile/dataset attribution and assumptions fingerprint |
| `backend/app/research_comparison/models.py` | Bounded request/summary/performance/accounting provenance and typed Decimal comparison contracts |
| `backend/app/research_comparison/comparison.py` | Pure component freshness/market/depth eligibility and signed descriptive deltas |
| `backend/app/research_comparison/explainability.py`, `provenance.py` | Deterministic completeness/limitations and request-time-independent evidence identity |
| `backend/app/api/research_market_comparison.py`, `main.py`, `api/research_vault.py` | One computational POST, existing snapshot capture and shared body/error bounds |
| `frontend/src/pages/Simulation.tsx`, `stores/marketResearchComparison.ts` | Accepted completed results → bounded detached in-memory summaries; optimizer candidates excluded |
| `frontend/src/pages/Markets.tsx`, `components/research-comparison/*`, `phase154.css` | Explicit selection/capture/refresh, financial tables, paired independent timestamps, PAPER performance and audit/limitations |
| `frontend/src/hooks/useMarketResearchComparison.ts`, `utils/marketResearchComparison.ts` | Abortable TanStack request boundaries, evidence validation and sticky historical retirement |
| `frontend/tests/phase154-*`, `browser-phase154.py`, `phase154_browser_backend.py` | Reproducible real PAPER summaries/normalized fixtures, Node contracts and real Chromium assertions |
| `backend/tests/test_phase154_*.py`, `phase154_helpers.py` | All 39 scenario/market combinations, source arithmetic/provenance/security and real seeded runtime isolation |

Existing SimulationService/research_vault/scenarios/profile/accounting/executor/
optimizer and Phase 15 observer/history/provider contracts are reused. No second
simulation interface, live refresh, persistent registry, trading authority or new
chart dependency is introduced. [Acceptance](docs/PHASE154_ACCEPTANCE.md) records
actual checks and remaining external/Phase 15.5 gates; Phase 15 is not complete.

---

## 13. Historical repository review addendum — 2026-10-14 snapshot (superseded by 2026-11-05 source map)

> **Preservation and version note.** Sections 1–12 and the existing Phase 13.3–15.4 notes above are intentionally preserved verbatim. The opening reference to `50f6ab9b42cb` is the source baseline at which this guide was originally written, not the latest commit or the full state of the software. This addendum reviews `main` after merged PR #53 and subsequent documentation commits through `f0fac078c35b993752f955b068fb361172b770db`. It does not silently promote older acceptance results or rewrite historical notes.

### 13.1 Verified repository shape at the October 14 snapshot

A recursive GitHub tree inspection on 2026-10-14 returned **510 tracked files** (including documentation, screenshots, test fixtures, and other non-source artifacts). In that tree: `backend/app/` contains 146 files, `backend/tests/` 58, `frontend/src/` 137, `frontend/tests/` 45, and `docs/` 102. These counts describe the inspected tree, not a software release version. All **53 pull requests #1–#53 were merged** by this baseline; Phase 15.5 has not been implemented in that history.

| Area | Current tracked locations and developer meaning |
| --- | --- |
| Historical changes | [`CHANGELOG.md`](CHANGELOG.md) is now the dated account of merged PRs; [`Summary.md`](Summary.md) was extended through Phase 15.4 in plain English. These are documentation, not an execution-state source. |
| Backend entrypoints | `backend/app/main.py` constructs FastAPI and lifespan-owned services; `backend/app/runtime.py` remains the single operational strategy and economic authority; `backend/app/config.py` validates runtime settings; `backend/app/deployment.py` restricts supported local deployment. |
| Backend API | `backend/app/api/` has 18 tracked files, including operational endpoints, Phase 14 research, Phase 15 live-observation routes, and WebSockets. |
| Native public observation | `backend/app/market_data/live_models.py`, `live_observations.py`, `live_stream_models.py`, `live_streams.py`, and `live_history.py` implement a separate, read-only BTC/ETH/SOL data path. |
| External observational provider view | `backend/app/references/live_provider_mappings.py` and `live_provider_integrity.py` derive Phase 15 read-only source health. They do not feed the operational reference consensus. |
| Historical/DEMO research | `backend/app/simulation/` has 16 tracked files including presets, profiles, scenarios, runner, optimizer, and the one-worker executor. There is no Phase 16 historical replay feature in this tree. |
| Comparison implementation | `backend/app/research_comparison/` has six files: `__init__.py`, `models.py`, `assumptions.py`, `comparison.py`, `explainability.py`, and `provenance.py`. |
| Optional scientific research | `backend/app/research/ml/` contains dataset construction, validation, training, and shadow evaluation. No production ML execution authority exists. |
| Optional infrastructure | `backend/app/infrastructure/{redis.py,research.py,terminal_transport.py}` implements ephemeral coordination/observations, not a distributed economic ledger. |
| Frontend research/UI | `frontend/src/pages/` contains twelve active operator pages plus `Planned.tsx`; `frontend/src/components/markets/` and `components/research-comparison/` provide the independent Phase 14–15 research views. |
| Acceptance artifacts | `docs/acceptance/` includes phase-specific fixture/browser JSON, screenshots, and some command outputs, including `phase153/` and `phase154/`; do not mistake screenshots for live-venue acceptance. |

### 13.2 Current FastAPI lifespan ownership and shutdown

Source: [`backend/app/main.py`](backend/app/main.py). The app creates these **separate** objects during lifespan startup:

| Lifespan object | Implementation | Responsibility / boundary |
| --- | --- | --- |
| `app.state.runtime` | `HyperAmmRuntime(settings)` | Sole operational quote generation, market selection, strategy, risk, execution, kill state, and ledger/accounting authority. |
| `app.state.simulation_executor` | `SimulationExecutor()` | One isolated local PAPER research worker; optional Redis wrapper coordinates admission, but does not move computation into the trading runtime. |
| `app.state.research_market_catalog` | `HyperliquidMetadataCatalog(...)` | Read-only native-market metadata for single-market BTC/ETH/SOL research; DEMO fallback only under configured DEMO/PAPER conditions. |
| `app.state.live_market_observer` | `LiveMarketObservationService(settings)` | Opt-in, separately acquired native REST evidence and bounded cache; no operational configuration write. |
| `app.state.live_market_streams` | `LiveMarketStreamService(settings)` | Opt-in SDK public WebSocket observation, per-market history, and browser publication; separate from operational strategy feeds. |
| Optional Redis | `RedisInfrastructure`, `RedisTerminalTransport`, `CoordinatedSimulationExecutor` | TTL cache/health, relay and constrained admission; the local runtime and one research worker remain authoritative in their own domains. |

`main.py` validates supported deployment before startup, initializes optional Redis, starts operational services and the independent live stream, and owns cleanup of the research executor, streams, REST observer, metadata catalog, runtime, terminal relay and Redis infrastructure. A failing research comparison cannot be used to restart or replace the operational market runtime.

### 13.3 Exact independently reviewed API and socket routes

The default REST prefix is `/api/v1` (`Settings.api_prefix`). The following Phase 14–15 routes were verified in the checked-in route implementations rather than inferred from UI names:

| Method / path | Implemented in | Behavior |
| --- | --- | --- |
| `GET /api/v1/health` | `api/health.py` | Operational health plus read-only optional Redis status; an HTTP `ok` does not certify all providers or external venue operation. |
| `GET /api/v1/research-markets` | `api/research_markets.py` | Native BTC/ETH/SOL research catalog with exchange or DEMO profile evidence. |
| `GET /api/v1/research-vault/presets` | `api/research_vault.py` | Python-owned immutable research presets. |
| `POST /api/v1/research-vault/preview` | `api/research_vault.py` | Validate/preview proposed hypothetical accounting settings without changing active configuration. |
| `POST /api/v1/research-vault/compare` | `api/research_vault.py` | Bounded, sequential baseline-versus-proposal PAPER comparisons over shared research inputs. |
| `GET /api/v1/simulation/scenarios` | `api/simulation.py` | Deterministic scenario catalog. |
| `POST /api/v1/simulation/run` | `api/simulation.py` | Run isolated PAPER simulation with selected validated research inputs. |
| `POST /api/v1/simulation/optimize` | `api/simulation.py` | Bounded allowlisted offline strategy/grid research; not automatic production tuning. |
| `GET /api/v1/live-markets/overview` | `api/live_markets.py` | Read-only independent native REST overview; component availability can be partial or unavailable. |
| `GET /api/v1/live-markets/{market}/snapshot` | `api/live_markets.py` | Native REST book/perpetual snapshot with explicit status and source/receipt time. |
| `GET /api/v1/live-markets/{market}/stream-status` | `api/live_markets.py` | Independent streaming observer status. |
| `GET /api/v1/live-markets/{market}/stream-snapshot` | `api/live_markets.py` | Last accepted read-only WebSocket observation snapshot. |
| `GET /api/v1/live-markets/{market}/history` | `api/live_markets.py` | Bounded session-local observation history; not permanent exchange history. |
| `GET /api/v1/live-markets/{market}/references` | `api/live_markets.py` | Observational provider/source health without operational quorum or authorization. |
| `POST /api/v1/research-market-comparison/compare` | `api/research_market_comparison.py` | Compare client-presented completed PAPER research evidence with the **already accepted** server streaming snapshot; no SDK refresh or simulation execution. |
| `WS /ws/live-markets/{market}` | `api/live_market_streams.py` | Separate read-only BTC/ETH/SOL browser stream. The socket router is registered **outside** the REST `/api/v1` prefix. |
| `WS /ws/terminal` | `api/websocket.py` | Existing operational terminal publisher; not the Phase 15 multi-market observer. |

The `research-market-comparison` route is a computational POST, **not** an order POST. Its return value is a description of two distinct evidence domains. Research Vault, simulation, and market-comparison POST requests share `ResearchBodyLimit` in `api/research_vault.py` (64 KiB request body) and use sanitized validation errors. Every additional API must preserve the same authority and resource-admission separation.

### 13.4 Native markets, evidence identity, and source limitations

Source files: `market_data/live_models.py`, `market_data/live_stream_models.py`, `market_data/live_streams.py`, `market_data/hyperliquid_metadata.py`, `simulation/market_profiles.py`, and `references/live_provider_integrity.py`.

- The only supported independent native-perpetual selectors are `BTC`, `ETH`, and `SOL`; displayed labels are BTC-PERP, ETH-PERP, and SOL-PERP. Do not infer spot, HIP-3, arbitrary symbols, or simultaneous operational engines.
- Phase 14.6 DEMO research profiles use **hypothetical** reference anchors of BTC `60000`, ETH `3000`, SOL `150`, version `phase146-v1`. These are not current market quotes. `DEMO_PROFILE` is not `EXCHANGE_VERIFIED` and never establishes order eligibility.
- Phase 15.1 REST observations are immutable typed snapshots. They reject float/nonfinite financial wire data, separate exchange L2 source time from local receipt time, and describe stale/missing components explicitly.
- Phase 15.2 stream contracts add observer instance ID, reconnect generation and accepted publication identity. Perpetual context does **not** have verified upstream exchange event time; its health is based on receipt age rather than certified exchange-time freshness.
- Native Hyperliquid mid, mark and oracle rows are all **one Hyperliquid source group**. The native book and context are not independent confirmation of each other. RedStone Live WS/public HTTP remain **one external provider**, not two votes.
- In the Phase 15 observational provider view, external mappings are not automatic live collectors; no independent usable external consensus is claimed. Every observational provider row reports `authority: NONE`, and the comparison/streaming path does not feed `ReferenceService` or `FinalQuoteAuthorization`.

### 13.5 Settings and default capacities relevant to Phase 15

Source: [`backend/app/config.py`](backend/app/config.py). These are **defaults**, not proof that external sources are enabled or reachable.

| Setting | Default | Notes |
| --- | --- | --- |
| `MARKET_DATA_MODE` / `EXECUTION_MODE` | `DEMO` / `PAPER` | Local research default; signed TESTNET has separate explicit guards. |
| `LIVE_OBSERVATIONS_ENABLED` / `LIVE_STREAMS_ENABLED` | `false` / `false` | Both opt-in. Streams cannot be enabled unless REST live observations are enabled. |
| `LIVE_OBSERVATION_HTTP_TIMEOUT_SECONDS` / `LIVE_OBSERVATION_CACHE_TTL_SECONDS` | `5` / `2` | Bounded independent REST acquisition and short cache. |
| `LIVE_OBSERVATION_MAX_CONCURRENT_REQUESTS` / `LIVE_OBSERVATION_BOOK_LEVELS` | `2` / `20` | Limited public REST work and visible depth. |
| `LIVE_STREAM_MAX_SUBSCRIBERS` / `LIVE_STREAM_QUEUE_CAPACITY` | `16` / `64` | Independent browser subscriber/ingress resource limits. |
| `LIVE_STREAM_HISTORY_MAX_POINTS` | `1000` | Per-market bounded observation history, not a database. |
| `LIVE_STREAM_L2_STALE_AFTER_SECONDS` / `LIVE_STREAM_PERP_STALE_AFTER_SECONDS` | `10` / `30` | Separate component freshness budgets. |
| `LIVE_STREAM_CONNECT_TIMEOUT_SECONDS` / `LIVE_STREAM_SHUTDOWN_TIMEOUT_SECONDS` | `10` / `15` | Worker/connect/cleanup timeouts. |
| `REDIS_ENABLED` / `REDIS_RESEARCH_ENABLED` / `REDIS_REQUIRED` | `false` / `false` / `false` | Optional ephemeral coordination only; not persistence or an operational execution cluster. |

The current deployment guard checks loopback client, Host and browser Origin and rejects unsupported multi-worker launch settings. **This is not identity-based authentication**; public hosting, reverse proxies, tunnels, and arbitrary LAN clients remain unsupported. An unrelated localhost origin may still pass the loopback-only Origin check; exact-origin enforcement belongs in security review, not an assumed current guarantee. See `backend/app/deployment.py` and [`README.md`](README.md).

### 13.6 Phase 15.4 comparison: exact semantics and trust boundary

Current code: `backend/app/research_comparison/{models,assumptions,comparison,explainability,provenance}.py`, `backend/app/api/research_market_comparison.py`, `backend/app/simulation/{models,engine}.py`.

1. A completed PAPER scenario carries optional immutable research assumptions extracted from the **last consumed frame in the actual simulation dataset**, not from independently regenerated market data or a possibly truncated chart trace.
2. The browser captures at most **three** completed individual research results in a nonpersistent Zustand store (`frontend/src/stores/marketResearchComparison.ts`); an optimizer candidate summary is not the same as a completed individual simulation.
3. A user explicitly chooses a native observed market and a completed research result, then presses **Compare with observed market**. The endpoint reads `app.state.live_market_streams.snapshot()` without collecting a fresh REST observation, launching an SDK client, executing a simulation, or optimizing a strategy.
4. Calculations use strict Decimal values and report each metric as `COMPARABLE`, `PARTIAL`, `NOT_COMPARABLE` or `UNAVAILABLE`. Observed-minus-hypothetical midpoint, BBO, mark/oracle and spreads are meaningful only when the matching component is eligible.
5. Native funding is a raw hourly rate; the synthetic research rate has its own sample/settlement assumptions. Funding and modeled open interest are therefore **PARTIAL descriptive** comparisons, not settled cash flows or measured trading performance.
6. Depth requires five distinct valid prices per side with matching base units. If modeled tick rounding collapses prices (including known SOL cases), return `NOT_COMPARABLE` rather than inventing like-for-like executable liquidity.
7. Current-vs-old timestamps are displayed independently. These are **cross-context** comparisons, not synchronized historical backtests, actual passive fills or realized PnL.
8. Client-presented run/dataset/profile identifiers and configuration fields can be structurally validated, but **they are not server-attested** without a trusted saved run registry. `STRUCTURALLY_VALIDATED_CLIENT_SUPPLIED_NOT_AUTHENTICATED` and `CROSS_CONTEXT_DESCRIPTIVE_ONLY` are deliberate evidence limits.
9. A completed comparison is frozen. Changing live observer identity, selected market, research inputs or connection lifecycle retires it to historical; a new capture requires a deliberate user action.

The paired-price component (`frontend/src/components/research-comparison/ComparisonPriceChart.tsx`) displays retained observed price evidence even when numerical comparison is unavailable because it was stale. Phase 15.5 should audit whether its **historical/stale eligibility label is prominent enough**, rather than assuming that every displayed number is current.

### 13.7 Frontend owner map and browser state flow

| UI responsibility | Files to inspect |
| --- | --- |
| Default Markets view and modes | `frontend/src/pages/Markets.tsx` switches among `Operational Market`, `Live Market Intelligence`, and `Market vs Research`. Operational mode alone uses the strategy terminal snapshot. |
| Live workspace composition | `frontend/src/components/markets/LiveMarketsView.tsx` plus `LiveMarketSelector`, `LiveMarketOverview`, `LiveMarketConnection`, `LiveMarketChart`, `LiveMarketOrderBook`, `LivePerpMetrics`, `LiveProviderStatus`, `LiveMarketHistory`. |
| Live observation state | `frontend/src/hooks/useLiveMarket.ts`, `useLiveMarketHistory.ts`, `stores/liveMarkets.ts`, `utils/liveMarketSocket.ts`, `liveMarketEvidence.ts`, `liveMarketHistory.ts`. |
| Research market preference | `frontend/src/stores/researchMarkets.ts`, `components/markets/ResearchMarketSelector.tsx`, `ResearchMarketDetails.tsx`, `utils/researchMarkets.ts` (Vault and Simulation). |
| Research Vault settings | `frontend/src/stores/researchVault.ts`, `utils/researchVault.ts`, and `components/vault/Research*.tsx`. Stored draft research settings do not configure operational risk. |
| Compare request and retention | `frontend/src/stores/marketResearchComparison.ts`, `hooks/useMarketResearchComparison.ts`, `utils/marketResearchComparison.ts`. Abort/identity checks reject retired or wrong-market responses. |
| Comparison rendering | `components/research-comparison/MarketResearchWorkspace.tsx`, `ComparisonPriceChart.tsx`, `ComparisonMetricTable.tsx`, `ComparisonPerformanceContext.tsx`, `ComparisonConfidence.tsx`, and `phase154.css`. |
| Shared REST/client contracts | `frontend/src/api/client.ts` and `frontend/src/types/index.ts`. Preserve financial strings, source-time/nullability, report statuses and versioned envelopes. |

Do not tie all three Markets views to an accepted operational WebSocket snapshot. A missing operational terminal must not block the separate read-only Live Market Intelligence or research explanation views. Conversely, a healthy Phase 15 stream must never renew a stale operational market feed or change strategy authority.

### 13.8 Regression tests, browser captures, and what was actually accepted

Current checked-in test locations: `backend/tests/test_phase151_live_markets.py`, the Phase 15.2 tests for streams/provider integrity/runtime isolation, `test_phase153_live_terminal_acceptance.py`, all four `test_phase154_{market_comparison,provenance,research_assumptions,runtime_isolation}.py` suites, and `backend/tests/phase154_helpers.py`. The frontend regression entrypoint is **`frontend/tests/run.cjs`**, which explicitly lists its Node suites.

Recommended standard local commands (run in supported environments; **not executed during this documentation-only update**):

~~~bash
cd backend
python -m pip install -e '.[test,ml,redis,yahoo]'
python -m pip check
python -m compileall -q app
python -m pytest -q

cd ../frontend
npm ci
npm test
npm run typecheck
npm run build
~~~

The Phase 15.4 acceptance document reports **1,649 passing backend** and **602 passing frontend** tests, plus TypeScript/build and **15 Chromium workflows across six viewport sizes**. These are the previous milestone's recorded outcomes, **not independent fresh runs for this guide**. See [`docs/PHASE154_ACCEPTANCE.md`](docs/PHASE154_ACCEPTANCE.md).

Actual tracked browser harnesses and fixture owners include `frontend/tests/browser-phase153.py`, `frontend/tests/phase153_browser_backend.py`, `frontend/tests/browser-phase154.py`, `frontend/tests/phase154_browser_backend.py`, and their `phase153/phase154` fixtures. Browser results and PNG screenshots are under `docs/acceptance/phase153/` and `docs/acceptance/phase154/`. A screenshot of a fixture-fed live UI does **not** certify successful external Hyperliquid market-data delivery.

### 13.9 Accepted local scope versus open verification

| Area | Current documented disposition |
| --- | --- |
| Phase 1–12 core implementation | Present, with historical audit and platform caveats preserved. |
| Phase 13 interface work | Merged; local/browser evidence recorded in Phase 13 acceptance files. |
| Phase 14 Research Vault and Phase 14.6 native research selection | Merged; isolated PAPER functionality and local fixture/browser acceptance documented. |
| Phase 15.1–15.4 | Merged; independent observation/streaming UI and read-only research comparison locally fixture-accepted. |
| Phase 15.5 | **Historical October 14 disposition:** planned then; **15.5A/B have since merged** in PRs #54–#55. Combined external/macOS acceptance is still open. |
| External real market access | Not established by fixture tests; network permissions, actual event-time/reconnect behavior and appropriate venue/data rights require independent evidence. |
| Signed TESTNET lifecycle | Guarded support exists, but no signed exchange-order acceptance is claimed here. |
| Production / remote multi-user | Not supported: missing operator authentication, durability, public deployment hardening, external execution proof and operational acceptance. |
| Phase 16 / 17 | **Updated disposition:** Phase 16.1A–16.4 merged in PRs #56–#60, though 16.4 native/browser acceptance was not reported. Phase 16.5–16.6 and multi-market shared-capital Phase 17 remain planned. |

### 13.10 Navigation for the next developer

- **Add a market-data source?** Choose between authoritative `market_data/` + `references/` operational evidence and `live_*` observation-only paths. Write explicit symbol, source group, time, trust, transport and health rules before wiring consumers.
- **Change AMM curves or executable quote sizing?** Audit `amm/`, `strategy/quote_engine.py`, `risk/authorization.py`, `execution/` and accounting-bound tests together; UI-only evidence must never alter the signed economic request.
- **Add a PAPER research feature?** Start in `simulation/`, retain one-worker admission and document the provenance of every assumption; never reach into `HyperAmmRuntime` to mutate active trading state.
- **Add a market comparison or browser chart?** Inspect the complete Phase 15 request, source-freshness and session-retirement contracts, and reuse existing `components/markets/` and `components/research-comparison/` first.
- **Change Redis or deployment?** Use `infrastructure/redis.py`, `infrastructure/terminal_transport.py`, `infrastructure/research.py`, `deployment.py` and `config.py`; Redis remains optional and non-authoritative.
- **Declare a milestone complete?** Record the actual commands, test counts, source/network conditions, screenshots where useful, known failures and blocked gates in a dedicated acceptance report. Do not infer real venue acceptance from synthetic fixtures or a passing React page.

### 13.11 Documentation and runtime version drift

At the inspected main revision, `backend/pyproject.toml` and `frontend/package.json` still declare package version `0.4.0`; `backend/app/main.py` constructs the FastAPI app with `version="0.12.0"` and its root GET still responds with a `phase` value of `"1-12"`. Those are **existing code labels, not proof that newer Phase 13–15 implementations are absent** or that a production release was certified. The older headings and branch/PR instructions above are preserved as historical context rather than current work instructions.

For change chronology use [`CHANGELOG.md`](CHANGELOG.md); for current implementation and local acceptance see [`docs/ROADMAP.md`](docs/ROADMAP.md), the latest applicable [`PHASE154_ACCEPTANCE.md`](docs/PHASE154_ACCEPTANCE.md), and targeted source modules. Current merged modules through Phase 16.4 are documented in the November 5 source map at the top of this guide. Do not label Phases 16.5–16.6 or 17 as implemented before their code and acceptance exist.



> **Historical review note:** Sections 13.1–13.11 describe the inspected October 14 snapshot; earlier statements about which later phases were *planned* must not be read as current repository status. The November 5 source map at the beginning of this document is the maintained source of truth for Phase 15.5 and 16.1–16.4.

## Phase 15.5A — Local/API integrity and offline acceptance

The local HTTP/WS boundary now enforces strictly parsed loopback Host and exact
configured browser origins (or same origin), rejects forwarding/duplicate security
headers, and runs before request body admission. `Settings.cors_origins` validates
explicit local HTTP(S) origins. `ResearchBodyLimit` retains its existing import but
now bounds all write methods to 64 KiB, coalesces chunks and validates framing.
All API validation errors omit raw input/context and untrusted unknown-field names;
structured credential keys redact their whole values. The strategy API uses an
extra-forbid request subclass and converts back to the unchanged domain model.

Comparison charts identify eligible-at-capture, stale, unavailable and historical
observations; historical deltas remain labeled. Source-value consistency, required
PAPER metrics and completeness partitions are validated in the browser. A shared
request gate owns abort/generation checks; frozen artifacts detach input objects,
capture transit age once and expire using monotonic elapsed time. Evicted research
selections clear rather than retaining an unavailable ID. No wire status or
execution/accounting/AMM/risk authority changes.

See [acceptance](docs/PHASE155A_ACCEPTANCE.md),
[security findings](docs/PHASE155A_SECURITY_FINDINGS.md), and
[macOS fallback](docs/PHASE155A_MACOS_FALLBACK.md). Phase 15.5B streaming/provider
modules remain untouched. Full Phase 15 and genuine venue acceptance remain open.


## Phase 15.5B — October 29, 2026 update

The read-only streaming owner now bounds callback traversal before serialization,
retains accepted evidence through rejected callbacks, isolates paced REST book
recovery per market, rejects retired history generations and verifies bounded
SDK manager/ping joins with cancellation-safe worker drain. Provider health and
cached React native badges reflect degradation immediately. Simulation public
exports load lazily to avoid a standalone observation import cycle; economics
are unchanged. See [acceptance](docs/PHASE155B_ACCEPTANCE.md),
[findings](docs/PHASE155B_SECURITY_FINDINGS.md) and
[external fallback](docs/PHASE155B_EXTERNAL_ACCEPTANCE.md).

## Phase 16.1–16.4 — November 5, 2026 source/acceptance addendum

The accepted code-path boundary is **trusted local evidence → immutable evidence vault → bounded deterministic research worker → hypothetical PAPER results → display**. Backend history is **not** the bounded `/ws/terminal` session history and **not** the Phase 15 live-observation history. Historical source timestamps and user permission attestations are not exchange/license authentication.

### Phase 16.1A/B: bounded historical data

`research_replay/models.py`/`provenance.py` define receipt-ordered native-vs-synthetic contracts, immutable L2/context components, gaps and fingerprints. `validation.py`/`importers.py` validate operator-provided bounded JSON; `storage.py` atomically admits into an owner-only 256-dataset POSIX vault with no-clobber/read-back verification. No automatic licensed-data download, ZIP decompression or browser upload. Tests: [16.1B](docs/PHASE161B_ACCEPTANCE.md) records **146 focused passes**; full backend **2,058 passes / 3 baseline static failures / 1 optional skip**.

### Phase 16.2: chronological replay and isolation

`research_replay/adapter.py`, `contracts.py`, `runner.py` reuse the Phase 10 `SimulationEngine`/single `SimulationExecutor` and same PAPER accounting, authorization, cancel/shutdown behavior. Chronological receipt batches, missing-economics exclusion and explicit generation/gap resets guarantee segments do not secretly carry capital/positions/risk. Frozen response fingerprints and canonical per-segment archives retain model/source identity. Tests: [16.2](docs/PHASE162_ACCEPTANCE.md) records **205 focused passes** and **2,102 full backend passes / 3 baseline static failures / 1 skip**.

### Phase 16.3: optional execution sensitivity

`execution/research.py`, `execution/paper.py`, `simulation/engine.py`, and `research_replay/runner.py` retain unchanged baseline crossing semantics while adding opt-in `phase163-v1` latency, depth/participation, slippage, partial-fill sensitivity and backend-computed per-segment baseline/model delta. No passive queue position or actual fill claim. Tests: [16.3](docs/PHASE163_ACCEPTANCE.md) records **376 focused passes** and **2,244 full backend passes / 3 baseline static failures / 1 skip**. These are historic PR results, not a new suite run.

### Phase 16.4: Historical Replay Studio (merged; acceptance pending)

`research_replay/summary.py` and `api/historical_replay.py` expose bounded metadata/provenance under the same local admission and one-slot worker. The `components/replay/` React subtree mounts inside `pages/Simulation.tsx`, navigates retained frames without live subscriptions, renders typed market/book provenance and shows independent hypothetical PAPER segment metrics/baseline comparisons. New backend/frontend tests are present but **the PR #60 author did not execute native test dependencies, TypeScript/Vite builds or Chromium acceptance**; full integration remains open even though PR #60 merged. See [16.4 acceptance](docs/PHASE164_ACCEPTANCE.md).

### Pending acceptance and roadmap

- **Phase 15:** external permission, genuine official SDK data, long-run and independent macOS acceptance; offline fixtures and 47 Chromium workflows under PR #55 are **not** exchange proof.
- **Phase 16.4:** native end-to-end run, `npm run typecheck`, `npm run build`, `npm test`, full backend tests, Chromium dataset/model/zero-fill/gap/429/503 paths, and unchanged operational strategy/risk/signer state. Three baseline static scans of `docs/PHASE155B_ACCEPTANCE.md` remain historically failing and need documented disposition, not silent suppression.
- **Future only:** 16.5 controlled scenario-versus-replay comparison, 16.6 full adversarial acceptance, Phase 17 multi-market shared-capital research. There is no shared-capital BTC/ETH/SOL portfolio engine in this repository.



### Phase 16.5C.2 comparison integration files

- `backend/app/api/research_scenario_replay_comparison.py`: thin local computational comparison route.
- `backend/app/research_replay/transport.py`: bounded request/response contracts, original trace projection and storage-error translation inside the historical evidence boundary.
- `SimulationService.compare_scenario_historical`: one allowlisted executor operation reusing same-job scenario provenance, existing replay and `compare_quantitative_paper`.
- Existing `frontend/src/components/scenario-replay-comparison/` now submits typed requests through `api/client.ts` and validates captured request, receipt, selected archive and capped trace identities. Existing replay controls and Lightweight Charts remain owners of forms and plots.
- `backend/tests/test_phase165c2_integration.py`, `frontend/tests/phase165c2-comparison.test.cjs`, `frontend/tests/browser-phase165c2.py`: native and real local Chromium integration; [acceptance report](docs/PHASE165C2_ACCEPTANCE.md) and `docs/acceptance/phase165c2/` contain actual results.
