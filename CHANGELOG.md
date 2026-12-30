# Changelog

## Unreleased · Phase 21.6

- Verify Phase 21 with independent accounting, cross-asset and stress oracles, a deterministic capture, bounded public Info, resource evidence and institutional Chromium workflows. [Acceptance](docs/PHASE21_ACCEPTANCE.md)
- Harden retained-frame risk projection and client validation of imported configuration, workload boundaries and captured evidence.

## Phase 21.5 · merged PR #125

- Add structured institutional Portfolio Research configuration, workload estimates, native and comparable equity charts, and retained-frame risk evidence. [Predecessor acceptance](docs/PHASE21_5_ACCEPTANCE.md)

## Phase 21.3 and 21.4 · merged PR #124

- Add an explicit generalized portfolio stress comparison with shared worker admission, deterministic scenario inputs, full authorization witnesses and offline receipt inspection.
- Attribute modeled fees and funding by market, DEX and partition. Reconcile native equity and distinguish event-time flows from closing reporting valuation and collateral devaluation.
- Present qualified cross-asset risk, existing supervisory recommendations, predictive SHADOW availability and informational adviser limitations in Portfolio Research and Research History.

## Phase 21.2 receipt hardening · merged PR #123

- Reconcile coordinated PAPER cancellation timing, full quote and accounting authorization, qualified margin, and supervisory material during offline verification. Version the added evidence for new receipts and retain the reader for the original format. [Entry checkpoint](docs/PHASE21_3_4_ACCEPTANCE.md)

## Phase 21.2 · merged PR #122

- Run a reviewed generalized portfolio in the existing shared PAPER research worker. Coordinate local AMM ladders using actual resting reservations, current allocated equity and declared portfolio exposure limits.
- Return per-leg and partition financial evidence and retain offline-verifiable receipts in Research History. [Architecture](docs/PHASE21_PORTFOLIO_AND_RISK_MODEL.md) · [Acceptance](docs/PHASE21_2_ACCEPTANCE.md)

## Phase 21.0 and 21.1 · merged PR #121

- Add a local preview for up to eight qualified perpetuals with independently bound namespace evidence, a deterministic hypothetical clock and explicit per-leg AMM settings.
- Reconcile capital within independent partitions and support hypothetical reservations and reporting valuations through exact, unit-aware accounting. [Architecture](docs/PHASE21_PORTFOLIO_AND_RISK_MODEL.md) · [Acceptance](docs/PHASE21_0_1_ACCEPTANCE.md)

## Phase 20.7 · merged PR #120

- Record bounded public Mainnet and Testnet coverage through production adapters and explicit local PAPER scenarios. Add independent scoped numerical, authority and restart checks. [Coverage matrix](docs/PHASE20_PERP_COVERAGE_MATRIX.md) · [Final acceptance](docs/PHASE20_MARKET_ACCEPTANCE.md)

## Phase 20.6 · merged PR #119

- Search retained namespace names and market metadata across pages, and browse results with generation-bound filters, ordering and coverage counts.
- Provide responsive results with explicit page observations, selected book and capability decisions, lifecycle and financial-source inspection, and the existing Generalized PAPER handoff. [Explorer acceptance](docs/PHASE20_6_EXPLORER_ACCEPTANCE.md)

## Phase 20.4 and 20.5 · merged PR #118

- Open Generalized PAPER from a qualified Core or HIP-3 selection and validate the selected scope through preflight and worker start.
- Add editable hypothetical asset-family presets for both existing AMMs and retain accepted scoped evidence in the research journal. [Architecture](docs/PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md) · [Acceptance](docs/PHASE20_4_5_ACCEPTANCE.md)

## Phase 20.2 and 20.3 · merged PR #117

- Show independent capability decisions, field-level public context quality and indicative selected top-of-book in scoped Market Explorer Details. [Capability and observation architecture](docs/PHASE20_CAPABILITY_AND_OBSERVATION_ARCHITECTURE.md)

## Phase 20.0 and 20.1 · merged PR #116

- Add bounded namespace inventory, lazy metadata qualification and immutable generation-bound discovery pages for Core and HIP-3.
- Show scoped coverage, unavailable namespaces and restart requirements in Market Explorer. Research continues to require the authoritative catalog and its existing evidence checks. [Architecture](docs/PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md) · [Acceptance](docs/PHASE20_0_1_ACCEPTANCE.md)

## Phase 19.5 · merged PR #115

- Block writers for overlapping active store roots while preserving verified receipt reads. Allow verified staging and offline review after loss of an original volume.
- Keep recovered market-metadata reads offline and show read-only research, dataset evidence and emergency Kill in the review terminal. [Acceptance](docs/PHASE19_5_ACCEPTANCE.md)

## Phase 19.4 · merged PR #114

- Added coordinated offline backups of the three existing storage domains, strict sealed-inventory verification, staged restore and same-schema upgrade rehearsal.
- Added local read-only recovery diagnostics in Settings. Recovered mode preserves research evidence, historical dataset bytes and unresolved venue intent. Promotion remains a manual offline review. [Runbook](docs/PHASE19_RECOVERY_RUNBOOK.md) · [Acceptance](docs/PHASE19_4_ACCEPTANCE.md)

## Phase 19.3 · merged PR #113

- Added versioned local integrity manifests, explicit legacy validation and an idempotent local metadata upgrade for immutable historical datasets.
- Added bounded, read-only integrity diagnostics to the Replay catalog and provenance. Existing dataset and completed Replay result fingerprints are preserved. [Acceptance](docs/PHASE19_3_ACCEPTANCE.md)

## Phase 19.2 · merged PR #112

- Added optional local venue-intent storage, durable send and cancel fences, and restart quarantine verified with unsigned fixtures.
- Added redacted journal and unresolved-exposure diagnostics to the local risk GET. Signed TESTNET remains blocked. [Acceptance](docs/PHASE19_2_ACCEPTANCE.md)

## Phase 19.1 · merged PR #111

- Added an optional single-owner research journal and immutable accepted results for all ten Phase 19 operations. Existing POST response bodies remain unchanged. Interrupted jobs never rerun automatically.
- Added verified, read-only history to the existing research workspaces. Signed TESTNET remains blocked. See the [acceptance record](docs/PHASE19_1_ACCEPTANCE.md) for Linux storage requirements, fault tests and remaining gates.

## Merged history

All notable merged changes to **HyperAMM** are documented here in reverse chronological order. Entries describe the scope accepted at the time, **not** blanket production, live trading, exchange-data licensing, or cross-platform readiness.

**Latest verified merged milestone** — Phase 19.3 Historical Replay vault integrity. [PR #113](https://github.com/btorressz/hyperamm/pull/113) · [Acceptance](docs/PHASE19_3_ACCEPTANCE.md)

Dates below use **GitHub merge dates (UTC)**, which can differ from U.S. Pacific local dates. Test numbers refer to the linked PR's reported execution, not to checks rerun by this changelog update. Older headings historically used “Unreleased” despite merged PRs; dates and links are now supplied where the corresponding merged PR could be verified. Retained historical snapshots and their then-current rollout claims may be superseded by later entries.

## 2026-12-21 — Phase 19.0 durable-state architecture and contracts ([PR #110](https://github.com/btorressz/hyperamm/pull/110))

- **Architecture and threat model:** Add [Phase 19 architecture](docs/PHASE19_ARCHITECTURE.md) describing authoritative order intent versus immutable research evidence versus ephemeral caches, legal job/venue transitions, cancellation and crash windows, recovery invariants, retention, privilege/secret boundaries, and the Phase 19.1–19.5 implementation handoff.
- **Storage decision (provisional):** Document the proposed local SQLite WAL journal and reuse of the existing owner-only POSIX historical vault in [Phase 19 storage decision](docs/PHASE19_STORAGE_DECISION.md). Selection depends on future disk/locking/fsync, migration, backup and fault-injection verification; no database or writer is enabled.
- **Passive contracts:** Add strict, frozen, versioned Pydantic research job, accepted receipt, venue intent and journal manifest models in `backend/app/recovery/contracts.py` without registering them in running services. Add deterministic legal/illegal transition and malicious-evidence tests in `backend/tests/test_phase190_contracts.py` and a roadmap handoff.
- **Reported checks:** 50 targeted contract tests passed; Python compilation passed. **Full backend/frontend/browser suites were not run for this architecture-only PR.** No routes, runtime persistence, frontend behavior, trading permissions or SDK operations change.
- **Next gates:** Phase 19.1 persistent research receipts; 19.2 durable operational intent and unsigned venue recovery fixtures; 19.3 vault integrity; 19.4 deployment/backup/recovery presentation; 19.5 fault injection. Signed TESTNET, actual venue settlement/reconciliation and external deployment acceptance remain blocked.

## 2026-11-24 — Audit 4.0H-D — validated public funding and selected Market Details ([PR #109](https://github.com/btorressz/hyperamm/pull/109))

- Apply the Explorer's inclusive ±0.005 hourly public funding bound to Funding/Basis and require qualified relative price units before calculating basis.
- Show current mark and hourly funding in selected Market Explorer Details, including when the card is filtered or paginated away. [H-D acceptance](docs/AUDIT4_HD_ACCEPTANCE.md)

## 2026-11-24 — Audit 4.0H-C — provider-budget and stream reliability hardening ([PR #108](https://github.com/btorressz/hyperamm/pull/108))

- Repair stale native BTC, ETH and SOL components within their owned SDK generation while independently healthy siblings stay available.
- Share a rolling Hyperliquid REST weight budget across public application owners, including SDK initialization, with coordinated HTTP 429 cooldown.
- Bound operational LIVE callback storage and wakeups. Require a fresh snapshot after a gap. [H-C acceptance](docs/AUDIT4_HC_ACCEPTANCE.md)

## 2026-11-24 — Audit 4.0H-B — TESTNET provenance, account reconciliation and SDK teardown ([PR #107](https://github.com/btorressz/hyperamm/pull/107))

- Reject all current operational TESTNET configurations and concrete submissions pending a qualified Testnet Core source.
- Reconcile account-wide open orders even with empty local history. Quarantine unknown exposure and limit cancellation to retained strategy identities.
- Retain private SDK ownership across partial initialization, cancellation and shutdown. [Unsigned acceptance](docs/AUDIT4_HB_ACCEPTANCE.md)

## 2026-11-23 — Audit 4.0H-A — PAPER and terminal safety hardening ([PR #106](https://github.com/btorressz/hyperamm/pull/106))

- Bound Generalized PAPER preflight off the server loop and recheck the source before using the prepared scenario.
- Retain completed PAPER output with its captured provenance after admission expires.
- Mark historical operational evidence during terminal loss, gate Start and Resume on fresh evidence and retain the emergency Kill path. [Local acceptance](docs/AUDIT4_HA_ACCEPTANCE.md)

## 2026-11-23 — Independent Audit 4.0 baseline ([PR #105](https://github.com/btorressz/hyperamm/pull/105))

- Publish [AUDIT_REPORT_4.0.md](AUDIT_REPORT_4.0.md), reviewing Phase 18.7F frozen main `ea1a87321bfd5f22dd375bbc6ca203cc9b41948e` across market discovery, official public observations, AMM/PAPER economics, risk/authority, agents, transport, lifecycle and browser accessibility.
- Record **11 findings**: A4-001/002 HIGH; A4-003/004/005/006/007/008/010/011 MEDIUM; A4-009 LOW. The decision was **hold scoped local release for focused hardening**, while loopback DEMO/PAPER remained usable for controlled research. Audit findings are historical evidence, not a declaration that fixes had already landed.
- Report actual point-in-time public Mainnet observations for Core BTC/ETH/SOL/DOGE and HIP-3 examples, with explicit local receipt-time and quote-denomination limits. Signed TESTNET and production execution were not exercised. Subsequent merged remediation is recorded in H-A–H-D above; a passed local fixture does not certify signed venue safety.

## 2026-11-23 — Phase 18.7F — bounded local release-candidate acceptance ([PR #104](https://github.com/btorressz/hyperamm/pull/104))

- Reproduce the 56 controlled PAPER pairs and the published native financial digest. Preserve the exact PR #100 aggregate hash attestation gap.
- Verify the loopback release candidate, official Mainnet observations, native read-only reconnect, physical Redis and the Linux Chromium workflow with individual external rollout gates.
- Add one opt-in sustained read-only acceptance probe, a release runbook and compact evidence. Move the test extra to a patched compatible pytest/pytest-asyncio range. [Final acceptance](docs/PHASE18_7_FINAL_ACCEPTANCE.md) · [Release runbook](docs/PHASE18_RELEASE_RUNBOOK.md)

## 2026-11-21 — Phase 18.7D–E acceptance

Merged in [PR #103](https://github.com/btorressz/hyperamm/pull/103) at `dd9e1488e027061a42cffd77e0761f8461de7226`.

- Reconcile qualified PAPER execution through quotes, fills, fees, funding, ledger and marked equity across both AMMs and all three risk paths. Cover every native BTC/ETH/SOL portfolio selection and mixed results across advisory and operational authority.
- Extend the fixture browser suite for the 13 routes in all three modes, results across navigation, responsive layouts, keyboard access, provider and worker failures, Replay and portfolio provenance.
- Associate the historical L2 book's ask and bid levels with explicit row-group headers. Record the independent browser and signed TESTNET gates, and the open PR #100 aggregate hashes. [D–E acceptance](docs/PHASE18_7DE_ACCEPTANCE.md)

## 2026-11-21 — Phase 18.7A–C verification

Merged in [PR #102](https://github.com/btorressz/hyperamm/pull/102) at `4d444b6080e65f2154c5099645b3b90bfaac1dd4`.

- Retire an in-flight market-summary observation when its provider owner begins shutting down. Drain the shared acquisition and return the existing closed state.
- Exercise Core/HIP-3 source binding, native and Generalized PAPER compatibility, acquisition bounds, and provider failure and lifecycle behavior.
- Record official Mainnet and Testnet provider results, the retained 64-namespace Testnet policy and the outstanding exact PR #100 digest reproduction gate. [Phase 18.7A–C evidence](docs/PHASE18_7ABC_ACCEPTANCE.md)

## 2026-11-21 — Backend and architecture guide refresh ([PR #101](https://github.com/btorressz/hyperamm/pull/101))

- Update [CODEBASE.md](CODEBASE.md) for merged Phase 18.6H, including Core/HIP-3 public observations, agent and risk authority, simulation/portfolio ownership, read-only versus operational market boundaries and file-navigation/acceptance references. Documentation only; no new market, worker, authorization or trading capability.

## 2026-11-20 — Phase 18.6H — official public market summaries and research UX ([PR #100](https://github.com/btorressz/hyperamm/pull/100))

- Show public Core and HIP-3 mark price, hourly funding, previous-day comparison, notional volume, open interest and source freshness in Market Explorer. Cache scoped context requests by catalog generation and DEX.
- Add page-scoped sorting, observed context beside Starter’s synthetic PAPER inputs, a segmented workspace mode selector, and Pro and Institutional overviews.
- Document public provider checks, market-summary authority and regression evidence. [Phase 18.6H hardening acceptance](docs/PHASE18_6_HARDENING_ACCEPTANCE.md)

## 2026-11-20 — Phase 18.6A–E research experience

Merged in [PR #99](https://github.com/btorressz/hyperamm/pull/99) at `1b9804146a8de82e7432e18493591385b0f4bb0c`.

- Add Market Explorer for validated Core and HIP-3 listing metadata, searchable and paginated with a fingerprint-bound handoff into Generalized PAPER.
- Add Starter guidance, Pro navigation and Institutional portfolio and evidence links. Preserve the existing routes, nine agents, shared PAPER workflow and operational authority.
- Record Chromium workflows, responsive screenshots and frontend regressions in the [Phase 18.6 implementation acceptance](docs/PHASE18_6_IMPLEMENTATION_ACCEPTANCE.md).

## 2026-11-20 — Phase 18.5E–F — asset-aware AMM UI and acceptance ([PR #98](https://github.com/btorressz/hyperamm/pull/98))

- Add opt-in asset-aware controls and result evidence to Simulation → Generalized PAPER. Standard PAPER remains the default.
- Build versioned policy drafts from the active catalog and the existing Python strategy, and bind the same draft through eligibility and the local worker. Display declared family, market precision, strategy and policy fingerprints, and simulated financial outcomes.
- Verify numerical and ledger reconciliation, authority boundaries, browser accessibility, public metadata and historical compatibility. [Phase 18.5 final acceptance](docs/PHASE18_5_FINAL_ACCEPTANCE.md)

## 2026-11-20 — Phase 18.5B–D — asset-aware AMM policy and PAPER integration ([PR #97](https://github.com/btorressz/hyperamm/pull/97))

- Map explicit research controls into the existing constant-product and concentrated strategies using qualified market precision and the existing inventory, volatility, book imbalance and perpetual-context policies.
- Add opt-in Generalized PAPER admission with policy and catalog fingerprints, conservative lot and notional checks, and the existing capital and Risk Firewall controls. Independently resolved advisory snapshots supply provenance for research declarations.
- Verify the Phase 18.5A foundation and compare disabled-path results and final quote authorization with PR #95. [Phase 18.5B–D acceptance](docs/PHASE18_5BCD_ASSET_AMM_ACCEPTANCE.md)

## 2026-11-20 — Phase 18.5A — asset-aware research contract foundation ([PR #96](https://github.com/btorressz/hyperamm/pull/96))

- Introduce immutable `phase185a-v1` contracts for operator-declared research asset families, bounded existing-AMM parameter proposals, market-qualified policy fingerprints and fail-closed research-only assessment.
- Reuse current constant-product and concentrated AMM models, StrategyConfig parameter semantics, Core/HIP-3 discovery, hypothetical PAPER quote unit and Phase 18.3/18.4 source bindings without changing quote engines, existing six-agent supervision, accounting or trading authorization.
- Add focused numerical, provenance and authority tests. [Phase 18.5 architecture](docs/PHASE18_5_ASSET_AMM_ARCHITECTURE.md)

## 2026-11-19 — Phase 18.4E–F — advisory research UI and acceptance ([PR #95](https://github.com/btorressz/hyperamm/pull/95))

- Integrate Market Eligibility, Funding/Basis and Quote Economics with the existing Simulation workspace and the selected Core or HIP-3 market.
- Add a bounded research snapshot endpoint and transient receipts for completed PAPER quote and synthetic funding evidence. Separate public acquisition, event and scenario clocks and retain the existing financial results and quote-authority boundaries.
- Reconcile quote economics independently, test lifecycle and provenance failures, and compare native and Generalized PAPER evidence against PRs #92 and #94. [Phase 18.4 final acceptance](docs/PHASE18_4_FINAL_ACCEPTANCE.md)

## 2026-11-19 — Phase 18.4B–D — three advisory research agents ([PR #94](https://github.com/btorressz/hyperamm/pull/94))

- Add independently callable Market Eligibility, Funding/Basis and Quote Economics evaluators with deterministic source binding and research-only recommendations.
- Capture public Core and HIP-3 hourly funding, mark, oracle, open interest, timestamped book midpoints and bounded historical funding through the official SDK transport. Keep current, historical and PAPER funding conventions explicit.
- Reconcile modeled quote edge with attributed PAPER fills, fees, scheduled funding, inventory expansion, matured markouts and assumed slippage. Add snapshot expiry validation, focused adversarial coverage and the integration handoff. [Phase 18.4B–D acceptance](docs/PHASE18_4BCD_AGENTS_ACCEPTANCE.md)

## 2026-11-19 — Phase 18.4A — advisory source/evidence contracts ([PR #93](https://github.com/btorressz/hyperamm/pull/93))

- Add versioned, immutable, source-bound contracts for Market Eligibility, Funding/Basis and Quote Economics advisories; preserve Core/HIP-3 canonical identity and explicit observed versus synthetic provenance.
- Keep all new agent outputs separate from the existing six-agent supervisor, quote multipliers, Risk Firewall and final authorization. Reject forged authority, ambiguous evidence, unsupported READY states and claimed guaranteed quote profitability.
- Add focused adversarial contract tests and [Phase 18.4 advisory architecture and Codex handoff](docs/PHASE18_4_ADVISORY_ARCHITECTURE.md). Native execution of tests remains an independent draft-PR acceptance gate.

## 2026-11-19 — Phase 18.3E–F — collateral and margin research UI ([PR #92](https://github.com/btorressz/hyperamm/pull/92))

- Add a versioned read-only lookup for one selected market's collateral, margin tiers, source freshness and supported PAPER configurations.
- Extend Generalized PAPER in Simulation with optional hypothetical and source-constrained settings, stress scenarios, modeled exposure and headroom, and per-frame Risk Firewall decisions.
- Reject stale or mismatched evidence, bound browser financial responses and keep the PAPER accounting unit distinct from observed collateral. [Phase 18.3 final acceptance](docs/PHASE18_3_FINAL_ACCEPTANCE.md)

## 2026-11-19 — Phase 18.3B–D — market-specific risk and collateral evidence ([PR #91](https://github.com/btorressz/hyperamm/pull/91))

- Resolve Core and HIP-3 collateral through public, network-qualified token metadata and capture market restrictions, margin tiers, source times, and fingerprints.
- Add exact Decimal exposure, initial and maintenance margin, headroom, and stress calculations for explicit hypothetical or source-constrained scenarios.
- Bind optional modeled margin to the existing local PAPER admission and Risk Firewall. Preserve full-notional ledger reservation, legacy fingerprints, and existing trading authority.

## 2026-11-19 — Phase 18.3A — risk/collateral contracts ([PR #90](https://github.com/btorressz/hyperamm/pull/90))

- Add versioned, immutable collateral/price-quote/settlement/PAPER financial-unit and margin-policy declarations, with explicit network, provenance, and strict Decimal constraints.
- Add fail-closed market risk-readiness evidence; hypothetical margins cannot grant verified collateral, shared-capital netting, leverage or trading permissions. Preserve Phase 18.2G single-market PAPER boundaries and native BTC/ETH/SOL behavior.
- Add focused adversarial contract tests and [Phase 18.3 architecture / Codex handoff](docs/PHASE18_3_MARKET_RISK_ARCHITECTURE.md). Full native test execution remains an independent acceptance gate.

## 2026-11-19 — Phase 18.2G — PAPER provenance and authority hardening ([PR #89](https://github.com/btorressz/hyperamm/pull/89))

- Tag generalized reference inputs, consensus and agent evidence as synthetic, with scenario time separate from provider acquisition time.
- Bind local PAPER admission to the complete discovery generation and verify expiry and generation ownership at worker start.
- Publish typed hypothetical accounting and single-market research scope. Show fees, funding, full-notional reservation and financial limitations beside results.
- Extend adversarial reference, accounting, refresh and concurrency tests and verify native BTC/ETH/SOL compatibility. [Phase 18.2G acceptance](docs/PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md)

## 2026-11-19 — Phase 18.2 — Core/HIP-3 Generalized PAPER ([PR #88](https://github.com/btorressz/hyperamm/pull/88))

- Add versioned Core and HIP-3 research profiles and independent PAPER admission from current, canonical discovery evidence.
- Adapt the existing scenario and local PAPER worker for user-supplied synthetic prices, asset-specific price and lot precision, bounded feasibility checks and hypothetical fee and funding assumptions.
- Add generalized PAPER eligibility and execution routes and a Simulation workspace tab for validated results and structured rejections. [Phase 18.2 acceptance](docs/PHASE18_2_PAPER_ACCEPTANCE.md)

## 2026-11-18 — Phase 18.1 — Core/HIP-3 discovery ([PR #87](https://github.com/btorressz/hyperamm/pull/87))

- Add opt-in public Core and HIP-3 perpetual metadata discovery using the existing network-qualified, read-only market-universe contracts.
- Publish complete catalog generations through `GET /api/v1/market-universe` with per-namespace diagnostics, current eligibility and stale evidence on refresh failure.
- Add a bounded TypeScript client and runtime validation. Discovery grants no PAPER or execution authority. [Phase 18.1 acceptance](docs/PHASE18_1_DISCOVERY_ACCEPTANCE.md)

## 2026-11-18 — Phase 18.0B — read-only market contract hardening ([PR #86](https://github.com/btorressz/hyperamm/pull/86))

- Require explicit Mainnet/Testnet identity, bind official Core/HIP-3 coin names to their namespace, and distinguish bounded metadata universe ordinals from exchange action IDs.
- Revalidate nested evidence, isolate fixtures, preserve stale/delisted index assignments, and canonicalize catalog ordering. Discovery decisions remain read-only with PAPER and execution eligibility disabled.
- Document the [versioned contract](docs/PHASE18_0_MARKET_UNIVERSE_ARCHITECTURE.md), frontend compatibility and [independent acceptance evidence](docs/PHASE18_0B_ACCEPTANCE.md).

## 2026-11-18 — Phase 18.0A — market universe architecture ([PR #85](https://github.com/btorressz/hyperamm/pull/85))

- Add isolated versioned read-only Hyperliquid Core/HIP-3 instrument identities, namespace-aware metadata, canonical catalog fingerprints and discovery eligibility decisions.
- Preserve BTC/ETH/SOL research profiles, SDK metadata/streams, PAPER portfolio, native-only guarded TESTNET execution, AMM, agents and Risk Firewall without adding dynamic markets or trading authority.
- Add focused adversarial contract tests and [Phase 18 architecture/crosswalk](docs/PHASE18_0_MARKET_UNIVERSE_ARCHITECTURE.md). Tests require independent execution before acceptance.

## 2026-11-18 — Audit 3.0 — final remediation and acceptance ([PR #84](https://github.com/btorressz/hyperamm/pull/84))

- Reject unrepresentable native liquidity-shock quantities during preview and before either PAPER engine leg. Stale perpetual configuration preflight returns a bounded 422 before the runtime transition.
- Restore the Historical Replay Chromium workflow and keyboard access to financial evidence. Keep table values intact at narrow widths and maintain retained agent list semantics.
- [Final acceptance](docs/AUDIT3_FINAL_REMEDIATION_ACCEPTANCE.md) records 3,373 backend tests, 789 frontend tests, 67 Chromium research workflows and seven physical Redis checks. Axe reported zero violations in the measured states. The new picomatch development dependency advisory stays open, and Phase 18 readiness is limited to read-only design and discovery.

## 2026-11-14 — Audit 3.0 targeted runtime, reference and accessibility hardening ([PR #83](https://github.com/btorressz/hyperamm/pull/83))

- **A3-002 (patched):** Treat stale perpetual-context quote preflight as a configuration-feasibility failure, returning HTTP 422 before lifecycle invalidation, cancellation or strategy mutation instead of an unexpected HTTP 500.
- **A3-004 (fail-closed mitigation):** Reject unsupported non-native-perpetual asset indices in the guarded Hyperliquid TESTNET order normalizer rather than accidentally applying spot precision to builder-perp IDs. Native perp precision rules are unchanged; **HIP-3 trading is not enabled or certified**.
- **A3-007 (patched):** Treat strict Kraken v2 heartbeat frames as transport control rather than malformed ticker evidence. Heartbeats must not refresh price/source timestamps or degrade an otherwise healthy ticker; other unknown messages remain rejected.
- **A3-006 (partial):** Add an HTML document language, keyboard-focusable named reference/agent evidence scroll regions, more legible small status text, and nonbreaking financial-table values. Full contrast, mobile, keyboard, zoom and axe/Chromium acceptance is still outstanding.
- **Tests/docs:** Add focused source-level regressions in `backend/tests/test_audit3_chatgpt_hardening.py` and the [validation handoff](docs/AUDIT3_CHATGPT_PATCH_REVIEW.md). **Python, npm, and browser suites were not run for PR #83**; do not claim independently accepted remediation.
- **Still open:** A3-005 stress-preview precision feasibility; full A3-006 visual/accessibility acceptance; historical A2-005 platform-dependent WebSocket teardown acceptance. No signing, new trading markets, infrastructure, or live authority added.

## 2026-11-13 — Audit 3.0 security and data-evidence hardening ([PR #82](https://github.com/btorressz/hyperamm/pull/82))

- Patch Vite from locked 7.3.6 to 7.3.8 and raise the compatible 7.x manifest floor; preserve all other dependencies and development configuration.
- Classify ordinary and modeled PAPER fill telemetry from typed execution mode, rejecting contradictory provenance while preserving legacy PAPER serialization and financial fingerprints.
- Validate required predictive book, perpetual and reference source freshness with shared offline/inference as-of rules; return explicit unavailable diagnostics and allow fresh recovery. Predictive Adverse Selection remains SHADOW only, without quote authority.
- Add corrected Audit 3.0 counterexamples, focused regression coverage, generated terminal contract updates and [security/evidence acceptance](docs/AUDIT3_SECURITY_EVIDENCE_ACCEPTANCE.md). Preserve the original audit report.
- **Recorded acceptance:** 3,351 backend tests, 788 frontend tests and optional ML coefficient-export test passed; Vite 7.3.8 resolved with zero vulnerabilities in the executed `npm audit`. The legacy Phase 14 browser harness's literal 422-message assertion remains a separately recorded harness failure.

## 2026-11-13 — Audit Report 3.0 ([PR #81](https://github.com/btorressz/hyperamm/pull/81))

- Add [`AUDIT_REPORT_3.0.md`](AUDIT_REPORT_3.0.md), covering prior-audit finding dispositions, AMM and quote precision, Hyperliquid/market-data integrations, agent evidence, execution/risk, simulation/portfolio research, frontend screenshots/accessibility, and infrastructure/market-universe readiness.
- Report eight new findings (one conditional HIGH dependency advisory, six MEDIUM defects, one LOW accessibility issue). The report is a historical audit baseline; remediation dispositions belong to subsequent changes and acceptance records.

## 2026-11-13 — Phase 17.6 (final portfolio research acceptance; [PR #80](https://github.com/btorressz/hyperamm/pull/80))

- Harden compact terminal source/configuration bindings, native chart clocks/drawdown extrema and baseline/stress comparison consistency with existing authoritative calculations.
- Reject inconsistent browser chart endpoints/retention metadata, duplicate market sources and substituted risk policies before accepting presentation evidence.
- Add all-route adversarial, independent Decimal/native economic, catalog failure and shared-worker cancellation/shutdown acceptance; extend actual configured-catalog Chromium and cold-process workload measurements.
- Reconcile Phase 17.5 browser claims with committed evidence (14 workflow entries/four measured viewports); record fresh final counts and all five viewport sizes in [Phase 17.6 final acceptance](docs/PHASE176_FINAL_ACCEPTANCE.md).
- Preserve original APIs/fingerprints, accounting/risk formulas, workload/transport limits and research-only authority. Physical Redis and Phase 16.6B recovery remain separate gates.

## 2026-11-12 — Phase 17.5 — Portfolio Research Terminal and frontend integration ([PR #79](https://github.com/btorressz/hyperamm/pull/79))

- Reuse the existing React terminal, responsive navigation, Query/Zustand lifecycle, native research profiles/Vault constructors, accounting/risk/stress services, shared worker and Lightweight Charts.
- Add `#/portfolio-research` with exact BTC/ETH/SOL USDC allocation/reserve controls, native strategy/AMM/PAPER assumptions, risk limits, six scenario-specific stress forms, native analytics/exposure/risk, eligible comparisons and expandable provenance.
- Add server-authoritative `/portfolio-research/preview` and compact versioned `/terminal` RUN/ANALYZE/STRESS projections. Keep existing `/run`, `/analyze`, `/stress` contracts and fingerprints unchanged.
- Project bounded equity/PnL/drawdown charts from complete validated native observations in the same admission. Preserve original source/result/accounting fingerprints, sequence/timestamps, extrema and shock/risk context; expose FINAL_ONLY/BLOCKED and unavailable evidence honestly.
- Preserve 64 KiB request / 200 KB response limits and combined baseline/stress workload ceilings. Retire stale browser evidence on edits/session transitions; aborting fetch never claims worker cancellation. No live execution authority, persistent job store, chart dependency, worker pool or GitHub Actions is added.
- Add focused native/frontend and actual Chromium/HTTP acceptance, resource measurements and [Phase 17.5 acceptance documentation](docs/PHASE175_ACCEPTANCE.md).

## 2026-11-12 — Phase 17.4 — portfolio stress and scenarios ([PR #78](https://github.com/btorressz/hyperamm/pull/78))

- Add strict `phase174-stress-v1` contracts and `/api/v1/portfolio-research/stress` for six explicit hypothetical joint scenarios: selloff, BTC-led transmission, liquidity, signed funding, reference degradation and concentration.
- Transform validated deterministic datasets before the existing PAPER engine; replay baseline then stress under one existing admission. Bind actual datasets, native results, unchanged capital/settings, eligibility and post-execution research risk transitions.
- Apply existing frame, quote work, retained-observation, ledger/event and transport caps across **both** legs. Preserve `/run`, `/analyze`, native accounting, operational firewall and frontend behavior.
- Add native scenario/economics/provenance/temporal/security/isolation tests and fresh-process resource measurements. Document [acceptance and Phase 17.5 handoff](docs/PHASE174_ACCEPTANCE.md); empirical correlations, stale reference timestamps, live execution and a new dashboard remain deferred.

## 2026-11-12 — Phase 17.3H — portfolio risk hardening ([PR #77](https://github.com/btorressz/hyperamm/pull/77))

- Revalidate native observation financial/endpoint identity and clock retention/completeness; retain the existing 1,500-observation cap and all workload/HTTP bounds.
- Bind research risk inputs across configuration, accounting, exposure and temporal reports; block missing critical equity/PnL and preserve known HALT breaches. Use exact absolute net exposure independently of ambient Decimal precision.
- Expose cross-market correlation as unavailable and reject empirical correlation/source-authentication/synchronization claims. Document post-execution hypothetical assessments and the explicit synthetic assumptions required before Phase 17.4.
- Add focused boundary/adversarial and HALT/REDUCE operational-isolation tests, strengthen the existing resource harness, and record [native hardening acceptance](docs/PHASE173H_ACCEPTANCE.md). No engine, worker, operational firewall, signing or frontend changes.

## 2026-11-12 — Phase 17.3 — shared capital and portfolio risk ([PR #76](https://github.com/btorressz/hyperamm/pull/76))

- Add versioned, read-only accounting, exposure, temporal and risk receipts through `/api/v1/portfolio-research/analyze`; preserve 17.1A configuration and 17.2 `/run` identities.
- Capture at most the existing 1,500 native retained observations inside one shared admission, with one sequential execution per market. Reconcile hypothetical USDC capital/reserve and native equity/PnL without duplicating fees/funding or the accounting engine.
- Define the common synthetic observation clock, complete-history portfolio drawdown, terminal-only accounting, incomparable/unavailable evidence, explicit utilization/leverage denominators and deterministic NORMAL/WARN/REDUCE/HALT thresholds. Missing critical evidence blocks compliance.
- Preserve original native hashes and local security/resource controls. Research decisions cannot mutate operational risk, cancel orders or authorize trading. Add focused/adversarial tests, resource harness and [native acceptance](docs/PHASE173_ACCEPTANCE.md).

## 2026-11-12 — Phase 17.2 — isolated portfolio PAPER ([PR #75](https://github.com/btorressz/hyperamm/pull/75))

- Compose the existing deterministic engine and scenario service for one to three captured BTC/ETH/SOL simulations in canonical order under one shared-worker admission.
- Preserve exact independent capital, AMM/agent/risk/accounting settings, source identities and original full-result fingerprints; validate native evidence before producing bounded receipts.
- Add a local read-only portfolio research route, workload/transport limits, fail-closed handling, lifecycle/security/isolation tests and [native acceptance evidence](docs/PHASE172_ACCEPTANCE.md).
- Keep the 17.1A `NOT_EXECUTED` placeholder unchanged. Portfolio economics/shared-capital risk, correlated stress and the React terminal remain deferred.

## 2026-11-12 — Phase 17.1A / 17.1A.5 — portfolio contracts and native acceptance ([PR #74](https://github.com/btorressz/hyperamm/pull/74))

- Add immutable `phase17-portfolio-research-v1` BTC/ETH/SOL configuration, USDC PAPER budget, exact per-market allocations, reserve reconciliation and static portfolio risk-ceiling types.
- Reuse Phase 16.5 canonical strategy/agent/risk/simulation/accounting/market-profile snapshots and deterministic SHA-256 fingerprints for per-market capture and portfolio provenance.
- Add strict input validation and focused contract/allocation/provenance/isolation tests; result and exposure contracts explicitly do **not** claim synchronized portfolio PnL or authorize execution.
- Harden portfolio-only nested model validation and receipt verification; normalize equivalent captured Decimal values using existing accounting/comparison contracts; validate direct reconciliation inputs.
- Execute the original 48 native portfolio tests and add 67 adversarial/integration cases. See [contract design](docs/PHASE171A_CONTRACTS.md) and [17.1A.5 acceptance](docs/PHASE171A_ACCEPTANCE.md) for full backend/frontend results and independent economic parity. No backend route, worker or UI is added.

## 2026-11-12 — Phase 16.6D — final local acceptance ([PR #72](https://github.com/btorressz/hyperamm/pull/72))

- Keep Scenario/optimizer/Research Vault worker validation failures private; show bounded HTTP-status guidance instead of untrusted error bodies, and classify unavailable coordination correctly.
- Reuse the accepted engines, archive validation, PAPER accounting, retention and single worker for independent parity, resource, lifecycle, storage, Redis-configuration and operational-isolation acceptance.
- Add 21 focused backend and four frontend regressions, two Chromium workflow groups, six inspected screenshots and [compact final acceptance evidence](docs/PHASE166D_ACCEPTANCE.md).
- Final native regression: 2,520 backend passed with one optional ML skip; 717 frontend passed; 29 Chromium groups passed. Implemented 16.6A/C local research is accepted; overall Phase 16.6 remains conditional on deferred 16.6B. Physical Redis and external gates remain separate.

## 2026-11-11 — Phase 16.6C.2 — research UX integration and lifecycle ([PR #71](https://github.com/btorressz/hyperamm/pull/71))

- Correct Historical Replay connection/session retirement and hide stale financial evidence; preserve retired status for invalidated pending research in both Studios.
- Restore reused desktop replay-control spacing in Comparison Studio.
- Describe pending requests as awaiting responses; improve backend-startup guidance and distinguish interrupted HTTP streams, malformed evidence and byte limits.
- Reuse existing FastAPI, PAPER engines, worker lifecycle, Redis/storage contracts and Chromium framework for native/local integration and responsive acceptance.
- Add focused real-HTTP configuration tests, accessible shared-component/API tests, six actual Chromium screenshots and [compact acceptance findings](docs/PHASE166C2_ACCEPTANCE.md). Physical Redis remains blocked; external source/platform/trading acceptance is separate.

### Related Phase 16 foundations and handoffs (merged)

- [PR #70](https://github.com/btorressz/hyperamm/pull/70) (2026-11-11): Phase 16.6C.1 research UX/documentation foundation; followed by the integration/acceptance PR #71 above.
- [PR #68](https://github.com/btorressz/hyperamm/pull/68) (2026-11-11): Phase 16.6A research-performance and resource-efficiency foundation; strengthened by the measured native profiling PR #69 above.
- [PR #65](https://github.com/btorressz/hyperamm/pull/65) (2026-11-11): Phase 16.5C.1 comparison/explainability and React Studio; followed by integration and UI hardening PR #66.
- [PR #64](https://github.com/btorressz/hyperamm/pull/64) (2026-11-11): Phase 16.5B provenance-gated quantitative comparison engine, research-only and unable to authorize trading.
- [PR #62](https://github.com/btorressz/hyperamm/pull/62) (2026-11-07): Phase 16.5A.1 comparison contracts and provenance foundation; followed by native integration/acceptance PR #63.
- [PR #73](https://github.com/btorressz/hyperamm/pull/73) (2026-11-12): Phase 17.1A initial portfolio-research contract foundation, subsequently strengthened by Phase 17.1A.5 / PR #74 above.

## Project status and release boundaries (historical note; superseded by latest entry)

- The repository began this recorded PR history at **Phase 4.1**; earlier Phase 1–4 foundation is not reconstructed from PR titles.
- **Phases 15.1–15.5B are merged**, with substantial offline/fixture acceptance. **Final combined Phase 15 acceptance remains open**, particularly permitted genuine Hyperliquid delivery and independent macOS validation.
- **Historical status as of Phase 17:** Phases 16.1A–16.6D and 17.1A–17.6 merged with local research/fixture acceptance, including [Phase 17.6](docs/PHASE176_FINAL_ACCEPTANCE.md). **As of 2026-12-21:** Phases 18.0–18.7F, Audit 4.0H-A–D and **Phase 19.0 architecture contracts** are additionally merged. Phase 16.6B/19.1–19.5 durable runtime behavior, signed TESTNET and broad production/cross-platform acceptance are still separate, unaccepted gates.
- Phase 16 historical source, permission and timing labels are user assertions, not independently authenticated data rights or a complete historical market record. Replay and its hypothetical fills do not confer live trading authority.
- HyperAMM defaults to **DEMO/PAPER**, with live public observation opt-in. Phase 15 market intelligence and research comparisons do not authorize execution.
- Local fixture and Chromium acceptance **do not establish real Hyperliquid connectivity, U.S. access permission, market-data licensing, commercial deployment readiness, or real-trading performance**. Historical audit findings and environment-dependent gates are detailed in the phase acceptance and audit documents.
- **Historical native scope:** Live/native portfolio research observes **Core BTC/ETH/SOL**. Phase 18 later added read-only Core/HIP-3 catalog and eligible single-market Generalized/asset-aware PAPER research; it did **not** expand the native BTC/ETH/SOL portfolio or enable signed HIP-3 execution. Existing operational strategy authority remains separate.

## 2026-11-07–2026-11-11 — Historical merged Phase 16 acceptance work

### 2026-11-11 — Phase 16.6A.2 — Native Profiling, Performance Optimization & Acceptance ([PR #69](https://github.com/btorressz/hyperamm/pull/69))

- **Reused:** Existing single-slot research worker, engines, archive/fingerprint validators, PAPER accounting, risk authorization, comparison contracts and Lightweight Charts. Exact BTC/ETH/SOL baseline/modeled outputs, including independent gaps and nonzero fills, match the clean Phase 16.5D baseline.
- **Fixed:** Dependency-sensitive terminal schema generation reproduces the unchanged committed contract. Chart hover is bound to the current points/lines/axis/run revision, preventing a stale value in the first React commit after data replacement.
- **Measured optimization:** Profile-guided closed-order pruning skips scans only when the entire closed set is within its existing allowance, where no eligible row could be evicted. Legacy-algorithm transition tests preserve pins, active orders, observer callbacks and eviction order. Worker results remain identical.
- **Observed medians:** Matched 1,000-frame jobs fell from 12.400s to 11.118s (10.3%); 4,999 historical / 5,000 scenario jobs fell from 68.603s to 59.373s (13.5%). The maximum-gap stress case was 5.3% slower by median; distributions, chronological run limitations and that tradeoff are explicit. No peak-memory saving is established.
- **Executed acceptance:** 240 focused / 2,490 full backend tests passed (one optional ML skip); frontend typecheck/build and 704 tests passed; 23 Chromium workflow groups passed at five widths.
- **Evidence:** Hardened call-site instrumentation, real worker-thread cProfile, repeated clean-checkout measurements, stage/response/RSS evidence and native regression/Chromium results are recorded in [Phase 16.6A acceptance](docs/PHASE166A_ACCEPTANCE.md). Final measured distributions distinguish the original foundation from the additional retention optimization; no universal latency or memory guarantee is claimed.
- **Review footprint:** The acceptance report is authoritative; six compact manifests retain all benchmark wall-time samples, 16-case exact digest parity, stage/top-bottleneck observations, environment and validation/browser summaries. Four original screenshots remain. Full generated logs/function listings/result dumps are locally regenerable; the maximum-gap slowdown remains explicit. Implementation and test scripts are unchanged by this cleanup.

### 2026-11-11 — Phase 16.5D — Final Acceptance, Security Hardening & Regression ([PR #67](https://github.com/btorressz/hyperamm/pull/67))

- **Security:** Bound exact accounting/simulation Decimal inputs before canonical expansion; reject binary financial floats and exponent bombs. Bind metric frame counts, selected segment coverage and original receipt clocks to their existing evidence.
- **Correctness:** A synchronous PAPER fill retires the remaining frame's order submissions until fresh authorization on the next frame. Deferred CREATE actions are not reported as executed. Existing authority exceptions still fail closed.
- **Frontend:** Validate source timestamps and segment windows; permanently retire results after connection transitions. Preserve separate metrics/traces and all comparability restrictions.
- **Regression:** Resolve the three historical static failures by clarifying excluded-scope documentation; preserve historical counts and unchanged security checks. Record native, frontend, Chromium, responsive screenshots and measured bounded-dataset runs in [Phase 16.5D acceptance](docs/PHASE165D_ACCEPTANCE.md).
- **Executed results:** Full backend **2,469 passed, 0 failed, 1 optional ML skip**; focused Phase 16.5 **148 passed** plus **71 new hardening cases**; frontend typecheck/build and **699 tests**; **21 Chromium workflow groups** at five widths. Local research acceptance passes; external gates below remain separate.
- **Limits:** Local deterministic PAPER acceptance grants no trading authority; genuine exchange authenticity, source licensing and independent macOS acceptance remain separate gates.

### 2026-11-11 — Phase 16.5C.2 — Scenario/Historical Comparison Integration & UI Hardening ([PR #66](https://github.com/btorressz/hyperamm/pull/66))

- **Added:** Local computational `POST /api/v1/research-comparison/scenario-historical`; bounded typed requests, unchanged `phase165b-v1` receipt, independent segment identities and capped original trace projections. No replay archives or client financial evidence on this route.
- **Reused/enhanced:** Existing one-slot executor, scenario provenance capture, secure replay service and quantitative engine; React market/dataset/provenance/execution controls, backend receipt validation, stale-result retirement, independent Lightweight Charts and mobile metrics.
- **Fixed:** C.1 TypeScript syntax, canonical Decimal exponent compatibility and whole-second/microsecond timestamp ordering. No financial deltas, aggregation, strategy ranking or operational trading authority.
- **Acceptance:** Native tests and actual local Chromium evidence are recorded in [Phase 16.5C.2 acceptance](docs/PHASE165C2_ACCEPTANCE.md). Historical source authenticity and licensing remain unverified.

### 2026-11-11 — Phase 16.5A.2 — Comparison Provenance Integration & Native Acceptance ([PR #63](https://github.com/btorressz/hyperamm/pull/63))

- **Enhanced:** Existing scenario service and single research executor atomically capture effective DEMO/PAPER configuration, including Research Vault accounting, and bind it to the actual result with an opt-in immutable provenance receipt on the existing scenario route.
- **Fixed:** Strict canonical capture/profile validation, serialized classification integrity, historical request/configuration checks and retained-evidence segment dataset identity. Existing comparison contracts, Decimal fingerprints, engine and secure historical admission are reused.
- **Tests/limits:** Native BTC/ETH/SOL scenario/replay, configuration differences, archive corruption, worker cancellation and operational isolation coverage. No direct financial deltas, cross-segment aggregation, new worker or frontend. Independent engine attestation remains unavailable. Actual regression counts and baseline failures are recorded in [acceptance](docs/PHASE165A2_ACCEPTANCE.md).

### 2026-11-07 — Phase 16.4.1 — Historical Replay Studio Acceptance & Hardening ([PR #61](https://github.com/btorressz/hyperamm/pull/61))

- **Fixed:** Segment/archive identity and trace validation, exact microsecond receipt ordering, captured request/provenance lifecycle, bounded response parsing and chart/trace rendering.
- **Tests:** Native importer/storage/HTTP/PAPER/isolation fixtures, active Phase 15 subscription preservation and actual Chromium workflows at five screen widths. TypeScript/build and 685 frontend tests pass; focused backend 348 pass. Full backend remains **NOT GREEN** with three reproduced pre-existing documentation failures. See [acceptance report](docs/PHASE1641_ACCEPTANCE.md).

## 2026-11-05

### [#60 — Phase 16.4: Historical Replay Studio & Dataset Summary](https://github.com/btorressz/hyperamm/pull/60)
- **Added:** Read-only, bounded historical dataset summaries with market, source kind, receipt-time coverage, gaps, counts and dataset fingerprints, using the existing private storage and single research-worker admission.
- **Added:** React Historical Replay Studio within Simulation & Optimization: dataset/provenance selection, frame timeline, retained price and L2 views, execution-assumption controls, per-segment PAPER metrics and backend-computed baseline-versus-modeled comparisons.
- **Enhanced:** Existing chart, simulation-trace, metrics, React Query and request-client infrastructure reused without a second simulator, market-stream path or execution authority.
- **Security:** Segments remain independent; no fabricated continuous returns, passive fills, exchange times, source authentication or licensed-data claims. The UI does not upload, modify or expose raw datasets.
- **Tests/Status:** Focused Python and frontend tests were **added but not executed** in the implementation environment; TypeScript/build, full regression, Chromium/browser integration and operational isolation acceptance were **not run before this PR was merged**. Merge does **not** imply Phase 16.4 acceptance. See [16.4 acceptance plan](docs/PHASE164_ACCEPTANCE.md).

### [#59 — Phase 16.3: PAPER Execution Realism](https://github.com/btorressz/hyperamm/pull/59)
- **Added:** Frozen `phase163-v1` modeled-crossing execution assumptions for order/cancel latency, adverse slippage, observed-depth traversal, participation and partial fills, with exact Decimal bounds and fingerprints.
- **Enhanced:** Existing PAPER execution, simulation, risk, accounting and replay components; per-level fills use observed retained book evidence and shared depth budgets, with deterministic cancellation precedence and no inferred hidden liquidity or queue priority.
- **Added:** Per-segment baseline-versus-modeled research archives and checked fill/PnL deltas under otherwise identical inputs, without continuous returns across historical gaps.
- **Tests:** **376 focused tests passed**; full backend **2,244 passed, 3 failed, 1 skipped**. Three static documentation failures were also present on the untouched baseline; the full suite was **not green**. No new backend regressions were reported. See [16.3 acceptance](docs/PHASE163_ACCEPTANCE.md).
- **Limitations:** Hypothetical sensitivities are not calibrated venue execution or proof of real fills, latency, funding settlement or performance.

### [#58 — Phase 16.2: Deterministic Historical Market Replay](https://github.com/btorressz/hyperamm/pull/58)
- **Added:** Deterministic BTC/ETH/SOL receipt-ordered replay of securely admitted historical datasets via the existing `SimulationEngine`, `SimulationService`, PAPER accounting and single-slot executor; local read-only catalog/provenance and computational replay APIs.
- **Security:** Missing book, mark, oracle, funding or open-interest evidence triggers structured exclusion/rejection; gaps, observer changes and excessive intervals reset independent segments instead of silently carrying state across discontinuities.
- **Added:** Frozen request/result receipts binding dataset identity, source labels, captured configurations, original component observations, modeling assumptions and canonical engine-result archives.
- **Tests:** **205 focused tests passed**; full backend **2,102 passed, 3 failed, 1 skipped**. The three previously present static documentation failures were reproduced on the untouched baseline; full suite **not green**. See [16.2 acceptance](docs/PHASE162_ACCEPTANCE.md).
- **Limitations:** No authenticated licensed native history, continuous coverage, passive-fill proof, real venue soak or frontend acceptance established at this stage.

### [#57 — Phase 16.1B: Historical Import Validation, Storage & Adversarial Acceptance](https://github.com/btorressz/hyperamm/pull/57)
- **Added:** Bounded local JSON admission, strict chronology/identity/time validation, user-permission assertion checks and a private owner-only POSIX historical evidence vault.
- **Security:** Descriptor-relative file reads, traversal/link and concurrent-mutation rejection, atomic no-clobber publication, rollback, read-back integrity, corruption detection and storage budgets; preserves operational strategy, risk, signing and PAPER worker isolation.
- **Tests:** **146 focused 16.1A/B tests passed**; full backend **2,058 passed, 3 failed, 1 skipped**. Three baseline-only static documentation failures persisted; full suite **not green**. See [16.1B acceptance](docs/PHASE161B_ACCEPTANCE.md).
- **Limitations:** Source authenticity and permitted use are asserted, not independently verified; local storage trust/crash-recovery and native delivery have separate acceptance requirements.

## 2026-10-29

### [#56 — Phase 16.1A: Historical Data Contracts & Provenance](https://github.com/btorressz/hyperamm/pull/56)
- **Added:** Immutable versioned `phase16-replay-v1` BTC/ETH/SOL recorded-native and synthetic research contracts with strict Decimal/book values, source receipt clocks, observer generations, declared gaps and bounded coverage.
- **Added:** Canonical SHA-256 component/dataset provenance and explicit distinction between user-asserted permitted recording and local synthetic fixtures.
- **Tests/Status:** Syntax compilation passed and **12 focused tests** passed in an isolated stand-in harness; full native repository regression **was not run at this PR**. Later 16.1B acceptance ran its tests natively. See [16.1A contracts](docs/PHASE161A_CONTRACTS.md).
- **Scope:** Contracts only at this stage; no importer, historical executor, new API or live-trading authority.

### [#55 — Phase 15.5B: Live Stream Reliability, Provider Integrity & Integration Acceptance](https://github.com/btorressz/hyperamm/pull/55)
- **Fixed:** Official SDK observer lifecycle, subscriber cleanup, wrong-channel/malformed callback rejection, REST bootstrap recovery, source-generation/history integrity and degraded provider-health presentation.
- **Enhanced:** Bounded ingress, per-market recovery, lazy research exports and retained last-known-good evidence. Maintained six BTC/ETH/SOL public observation subscriptions and separation from order/risk/signing authority.
- **Tests:** **1,916 backend / 652 frontend tests passed**, TypeScript/build passed and **47 Chromium workflows** completed with deterministic offline/fixture evidence. A short offline reconnect soak completed; it is not a genuine venue soak.
- **Limitations:** Genuine official SDK access was proxy-blocked; independent macOS, actual venue delivery and final combined Phase 15 acceptance were **not completed**. See [15.5B acceptance](docs/PHASE155B_ACCEPTANCE.md).

## 2026-10-25

### [#54 — Phase 15.5A: Integrity & Offline Acceptance](https://github.com/btorressz/hyperamm/pull/54)
- **Security:** Tightened same-origin/loopback HTTP and WebSocket handling, request framing and size limits, credential redaction, strict strategy-update admission and sanitized API errors.
- **Enhanced:** Frontend source freshness, historical/retired evidence labels, request cancellation and generation guards, and preserved operational PAPER execution authority.
- **Tests:** **1,822 backend / 641 frontend tests passed**, TypeScript/build passed, **28 Chromium workflows** completed and seven actual Redis checks passed. A fresh optional-dependency environment had one expected optional ML skip.
- **Limitations:** Independent macOS, genuine venue delivery and full cross-platform/system acceptance remained outstanding. See [15.5A acceptance](docs/PHASE155A_ACCEPTANCE.md).

## 2026-10-13

### Documentation — Contributors section (direct commit, outside a PR)
- **Docs:** Added the HyperAMM contributors section to the root README, identifying project creator/lead developer and contributor links.
- **Scope:** Documentation only; no runtime or API change. [Commit `7f0595a`](https://github.com/btorressz/hyperamm/commit/7f0595ae5f199834c0c531f38cb1f7994a115270).

## 2026-10-11

### [#53 — Phase 15.4: Market vs Research Comparison & Explainability](https://github.com/btorressz/hyperamm/pull/53)
- **Added:** Strict, versioned research assumptions captured from the **actual last consumed simulated dataset frame**: midpoint, BBO, spread, mark/oracle, funding, modeled OI and bounded synthetic depth.
- **Added:** Read-only `POST /api/v1/research-market-comparison/compare`; Decimal observed-minus-hypothetical calculations, partial/unavailable metric eligibility, deterministic completeness and independent provenance.
- **Added:** An explicit Markets comparison workspace showing native observed evidence beside completed Phase 14 PAPER research and **hypothetical** PnL; frozen comparisons, refresh controls and market/research selection retirement.
- **Security:** Bounded request, sanitized errors, no network refresh, no automatic optimization or execution. Client-supplied research fingerprints remain **structurally validated, not authenticated proof of execution**.
- **Tests:** Reported **1,649 backend / 602 frontend tests passing**, TypeScript/build passing, and 15 Chromium workflows across six viewports using fixtures. Genuine venue acceptance remains open.

### [#52 — Phase 15.3: BTC/ETH/SOL Live Markets Terminal UX](https://github.com/btorressz/hyperamm/pull/52)
- **Added:** Independent Live Market Intelligence view with BTC/ETH/SOL selector, L2 book, source-time price history, mark/oracle/funding/OI, spread, provider status and connection diagnostics.
- **Changed:** Markets remains accessible without an operational terminal snapshot; the original Operational Market view and trading/research selection are preserved.
- **Fixed:** Browser-side observer/generation/sequence retirement, stale-data presentation, reconnect and resynchronization controls.
- **Tests:** Reported **1,554 backend / 539 frontend tests passing** and 13 Chromium workflows across six viewport sizes with normalized offline fixtures.

### [#51 — Phase 15.2: Live Streams, Integrity & Provider Health](https://github.com/btorressz/hyperamm/pull/51)
- **Added:** Independent read-only official Hyperliquid SDK WebSocket observer with six BTC/ETH/SOL L2 and perpetual-context subscriptions, bounded history and browser-stream endpoints.
- **Added:** Provider mapping/health contracts, observer identity, connection generations, source freshness, REST book bootstrap, and rejected/replayed-event diagnostics.
- **Security:** Queue/subscriber capacity, bounded reconnect/shutdown, and isolation from operational orders, risk, authorization and accounting; external RedStone/Kraken/CoinGecko/Yahoo collectors remain disabled for this observational path.
- **Tests:** Reported **1,548 backend / 458 frontend tests passing**; real venue delivery not verified.

## 2026-10-10

### [#50 — Phase 15.1: Read-Only Hyperliquid Market Observation & APIs](https://github.com/btorressz/hyperamm/pull/50)
- **Added:** Opt-in, independent official SDK REST observations for BTC/ETH/SOL native L2 and perpetual contexts; typed overview/snapshot GET APIs and strict Decimal/source-time normalization.
- **Security:** Bounded concurrency, cache, timeouts, native symbol/metadata validation and explicit disabled/partial/stale states; no wallet signature or strategy-market mutation.
- **Tests:** Fixture acceptance recorded, with full regression and externally permitted live acceptance not yet fully closed at this PR.

### [#49 — Phase 14.6: Validated BTC/ETH/SOL PAPER Research Selection](https://github.com/btorressz/hyperamm/pull/49)
- **Added:** Market-specific native-perpetual research catalog, metadata provenance and shared Vault/Simulation selector for BTC, ETH and SOL.
- **Fixed:** BTC/SOL no longer inherit ETH price scale or accidentally borrow the operational market; market/profile fingerprints bind isolated PAPER requests.
- **Security:** Research selection does not switch active trading, execution, risk or accounting state.

### [#48 — Phase 14: Customizable Research Vault & PAPER Integration](https://github.com/btorressz/hyperamm/pull/48)
- **Added:** Research Vault accounting presets, validated custom drafts, configuration preview/fingerprints and isolated PAPER run/optimizer integration.
- **Added:** Controlled baseline-vs-customized comparison over shared deterministic datasets; separate fees, funding, capital, drawdown and result provenance.
- **Changed:** Existing Vault's authoritative accounting views remain intact; user-selected research assumptions never automatically promote to trading settings.

### [#47 — Phase 13.3.3: Logs, Settings & UX Acceptance](https://github.com/btorressz/hyperamm/pull/47)
- **Enhanced:** Bounded, filterable session-aware operational Logs with event identity and preserved backend history semantics.
- **Enhanced:** Settings separates local browser preferences from read-only runtime configuration/diagnostics.
- **Tests:** Browser and regression acceptance for the research/operations pages, without changing execution authority.

### [#46 — Phase 13.3.2: Analytics & Simulation Studio](https://github.com/btorressz/hyperamm/pull/46)
- **Enhanced:** Session Analytics with retention/range controls, unit-aware charts, source/sequence inspection and truthful gaps.
- **Enhanced:** Simulation and bounded grid optimization UX with captured-request identity, trace exploration, candidate comparison and explicit PAPER labels.
- **Fixed:** Older async responses and refreshes are prevented from replacing newer research evidence or gratuitously resetting chart inspection.

### [#45 — Phase 13.3.1: Agent Intelligence & Vault UX](https://github.com/btorressz/hyperamm/pull/45)
- **Enhanced:** Agent intelligence dashboard with supervisor/agent states, observations, recommendations, reasons, sample support and missing-evidence handling.
- **Enhanced:** Vault evidence and ledger inspection with terminal process/session, ledger version and fingerprint consistency checks.
- **Security:** Read-only display cannot confer agent, risk, order or accounting authority.

### [#44 — Root CODEBASE.md Architecture Guide](https://github.com/btorressz/hyperamm/pull/44)
- **Docs:** Added file-by-file backend/frontend inventory, data flow and authority boundaries; mapped API/WebSocket wiring, optional dependencies, tests and deployment limits.
- **Scope:** Documentation only.

### [#43 — Phase 13.2.1: Execution Lifecycle UX & Acceptance](https://github.com/btorressz/hyperamm/pull/43)
- **Enhanced:** Execution lifecycle filtering, exact-Decimal sorting, expandable order details and bounded reconciliation/execution timeline.
- **Fixed:** Retired, duplicated and superseded slot/quote evidence is labeled historical or uncertain instead of implying a current authorized resting order.
- **Tests:** Expanded React workspace and quote-lifecycle acceptance while leaving backend order logic unchanged.

### [#42 — Phase 13.2 Partial: Quote-Ladder Execution Integrity](https://github.com/btorressz/hyperamm/pull/42)
- **Fixed:** Removed misleading blanket `FILLED ? PAPER_FILLED : RESTING` display mapping; now distinguishes proposed, authorized, retained, uncertain and historical quote/order evidence using executable price/size matching.
- **Tests:** Added targeted regression cases; this PR was explicitly a **partial** Phase 13.2 implementation.

## 2026-10-09

### [#41 — Phase 13.1: Institutional Design & Navigation](https://github.com/btorressz/hyperamm/pull/41)
- **Added:** Consistent dark institutional terminal styling, persistent hash-based navigation across twelve pages, collapsible sidebar and accessible mobile navigation.
- **Fixed:** Refresh, deep-link and browser back/forward routing while preserving existing financial and trading behavior.

### [#40 — Phase 12.3: Frontend Freshness & Session Replay Protection](https://github.com/btorressz/hyperamm/pull/40)
- **Security:** Rejects out-of-window timestamps, old-session A→B→A replays and invalid terminal frames before they renew connection status or replace current evidence.
- **Fixed:** Accepted-frame ordering, backend restart recovery and historical/disconnected diagnostics; preserves the existing terminal wire schema.

### [#39 — Phase 12.2: AMM Quote & Liquidity Hardening](https://github.com/btorressz/hyperamm/pull/39)
- **Fixed:** Quote distance checks now use normalized executable prices rather than raw curve distance; rejects coarse-tick excursions and configurations that cannot fund executable quote floors.
- **Enhanced:** Tick-grouped effective-liquidity diagnostics with cumulative depth and explicit virtual-versus-executable liquidity semantics.
- **Tests:** Numerical/tick and quote-authority regressions; existing risk/final authorization remains authoritative.

### [#38 — Phase 12.1: WebSocket & Runtime Reliability](https://github.com/btorressz/hyperamm/pull/38)
- **Fixed:** Terminal WebSocket structured cancellation, TestClient teardown errors, owned send/disconnect tasks and bounded subscriber cleanup.
- **Enhanced:** Runtime lifecycle/shutdown regression coverage; macOS-specific and real-infrastructure acceptance remained separate gates.

### [#37 — Phase 8.3.1: Provider Post-Merge Regression Closure](https://github.com/btorressz/hyperamm/pull/37)
- **Fixed:** Six regressions after optional Yahoo reference work, including timestamp/deadband identity, provider enumeration, generated-schema exposure and documentation static-scan behavior.
- **Security:** Yahoo remains observational only, outside reference quorum, material authority and execution.

### [#36 — Phase 8: CoinGecko Security & Optional Yahoo Observations](https://github.com/btorressz/hyperamm/pull/36)
- **Security:** CoinGecko Demo/Pro requires configured keys and verified HTTPS hosts; correct authenticated headers, sanitized errors and bounded retry behavior.
- **Added:** Optional Yahoo WebSocket research observations, separately surfaced through read-only diagnostics, without becoming risk/authorization/reference-consensus input.
- **Tests:** Provider configuration, transport, source timestamp and non-authority regressions; genuine external provider acceptance remained pending.

## 2026-10-08

### [#35 — Audit 2.0: Full-System Readiness Review](https://github.com/btorressz/hyperamm/pull/35)
- **Docs/Audit:** Added `AUDIT_REPORT_2.0.md` with a fresh review of authority, agents/ML shadow research, runtime, browser/API behavior, Audit 1.0 dispositions and outstanding MVP gates.
- **Scope:** **Audit only; no findings fixed by this PR.** Recorded environment-sensitive TestClient/Redis shutdown issues and unresolved acceptance requirements.

### [#34 — Advanced Agents & Predictive Shadow Intelligence](https://github.com/btorressz/hyperamm/pull/34)
- **Enhanced:** Regime, Toxic Flow and Execution Quality agents with expanded bounded market context, markout horizons and PAPER lifecycle evidence.
- **Added:** Liquidity Quality and Perpetual Crowding agents; optional offline logistic-model training and typed feature/model provenance.
- **Security:** ML output remains **SHADOW/observational**, never active trading authority; final quote/risk/firewall gates remain downstream.

### [#33 — Audit 1.0 Post-Remediation Status](https://github.com/btorressz/hyperamm/pull/33)
- **Docs/Audit:** Updated the historical audit with verified finding dispositions, PR lineage and remaining external/system acceptance needs without erasing original findings.
- **Clarified:** Partial closure of transport, signed TESTNET, local-only security, empirical calibration and dependency-review matters is not full production acceptance.

### [#32 — Redis Observational Operational Health](https://github.com/btorressz/hyperamm/pull/32)
- **Added:** Read-only operational visibility into optional Redis connection/admission/health state.
- **Security:** Redis diagnostics remain observational and do not grant execution or account authority.

### [#31 — Optional Redis Distribution & Coordination](https://github.com/btorressz/hyperamm/pull/31)
- **Added:** Optional ephemeral Redis Pub/Sub terminal relay, TTL latest-snapshot cache, shared bounded WebSocket/research admission and worker heartbeat.
- **Enhanced:** Lease renewal/expiry, fail-closed infrastructure behavior and detached PAPER research status mirroring, while retaining one authoritative runtime and one local research worker.
- **Docs:** Added Redis design/configuration guidance. No durable database or distributed trading authority.

### [#30 — Audit 1.0 Informational Closeout](https://github.com/btorressz/hyperamm/pull/30)
- **Docs:** Explained virtual-reserve/liquidity-budget semantics, offline scientific-computing boundary, non-custodial in-memory accounting limits and different provenance fingerprint scopes.
- **Scope:** Documentation/acknowledgment of A1-024–A1-027, not new runtime features.

### [#29 — A1-023: Public Diagnostic Sanitization](https://github.com/btorressz/hyperamm/pull/29)
- **Security:** Centralized redaction of Bearer/Basic credentials, labeled secrets and provider URLs before public-text truncation.
- **Enhanced:** Sanitize outward diagnostic copies across terminal, risk, reference, agent, accounting and related APIs without changing canonical domain hashes.

### [#28 — A1-022: Freshness & Provenance](https://github.com/btorressz/hyperamm/pull/28)
- **Fixed:** Terminal publication now ages retained market, perpetual and reference observations at emission time; stale evidence cannot regain freshness simply because a new terminal frame was published.
- **Enhanced:** Transport-specific freshness budgets and transparent stale/source-time UI labels without recomputing economic consensus.

### [#27 — A1-020/021: Chart Ordering & Authorization Lineage](https://github.com/btorressz/hyperamm/pull/27)
- **Fixed:** Merge delayed history responses with newer live observations using sequence watermarks, preserving history identity, chart range and inspection viewport.
- **Enhanced:** Quote-ladder/authorization UI binds executable slots to authorized ladder and final-envelope lineage; missing/inconsistent proofs remain explicit.

## 2026-10-07

### [#26 — A1-019/018: Serialized Runtime Lifecycle & Documentation](https://github.com/btorressz/hyperamm/pull/26)
- **Fixed:** Lifecycle/config transitions use dedicated lock ordering, captured transport identities and atomic authority publication; old callbacks cannot revive retired economic state.
- **Security:** Partial startup, cancellation and cleanup uncertainty fail closed; kill/cancel functions remain available.
- **Docs:** Refreshed lifecycle/architecture records.

### [#25 — A1-017: NumPy Retention & Compatibility Review](https://github.com/btorressz/hyperamm/pull/25)
- **Docs:** Recorded the deliberate decision to **retain** direct `numpy>=2.1,<3` for potential future quant research and a compatibility-surface review.
- **Clarified:** Unused dependency removal was **deferred**, not completed; the final PR did not remove NumPy or change runtime functionality.

### [#24 — A1-016: Quantitative Sampling Hardening](https://github.com/btorressz/hyperamm/pull/24)
- **Fixed:** Safe Decimal-to-float boundaries and overflow/underflow checks for Phase 6 RMS log-return volatility calculations.
- **Enhanced:** Explicit `PER_ACCEPTED_OBSERVATION` sampling units shared by adaptation, agents and simulation; no false calendar-time/annualized interpretation.
- **Tests:** Numerical extreme, boundary, warmup and cadence regression cases.

### [#23 — A1-015: Optimizer Validation Provenance](https://github.com/btorressz/hyperamm/pull/23)
- **Added:** Training/validation dataset identities, overlap/independent-holdout classification and candidate provenance.
- **Fixed:** Unexpected runtime errors propagate rather than being mislabeled as ordinary invalid candidates.

### [#22 — A1-014/013: Execution Quality Economics & Agent Failure Policy](https://github.com/btorressz/hyperamm/pull/22)
- **Fixed:** Runtime and simulation PAPER fills bind the available accepted consensus/reference at fill time; markout evidence includes source provenance.
- **Changed:** Churn denominator uses order-changing cycles, and GOOD execution quality requires mature markout evidence.
- **Clarified:** Optional agent failures produce neutral/ERROR evidence; risk/firewall/final authorization remain authoritative.

### [#21 — A1-011/012: Read-Only Observations & Terminal Recovery](https://github.com/btorressz/hyperamm/pull/21)
- **Fixed:** Read-side AMM/market/perpetual APIs no longer trigger hidden runtime refreshes or mutate authoritative state.
- **Enhanced:** Terminal invalid-frame handling retains last valid evidence and supports stale/reconnect recovery.

### [#20 — A1-009/010: Local Deployment & Terminal Publisher](https://github.com/btorressz/hyperamm/pull/20)
- **Security:** Added local single-operator/worker boundary, loopback Host/peer/Origin checks and rejection of unsupported remote/public binding; CORS is explicitly not authentication.
- **Added:** Single versioned terminal publisher, latest-only bounded fanout and controlled WebSocket subscribers.

### [#19 — A1-008/007: Source Timestamps & Immutable Markouts](https://github.com/btorressz/hyperamm/pull/19)
- **Fixed:** Provider deadband handling preserves the actual retained-price source timestamp and rejects replay; receipt time cannot masquerade as exchange time.
- **Fixed:** Mature fill markouts freeze observation identity, reference and timestamp instead of changing when bounded history rolls forward.

### [#18 — A1-005/006: Execution History & Duplicate Reconciliation](https://github.com/btorressz/hyperamm/pull/18)
- **Fixed:** Bounded closed-order/fill history and incremental accounting/agent consumption replace growing lifetime rescans.
- **Fixed:** Detect duplicate resting order slots and prevent ambiguous order overwrite in reconciliation and risk.

### [#17 — A1-002/003/004: Market Identity & SDK Lifecycle](https://github.com/btorressz/hyperamm/pull/17)
- **Fixed:** Market material identity advances for same-time changed depth/BBO, preventing authorization against obsolete books.
- **Enhanced:** Hyperliquid WebSocket reconnect supervision, resubscription/freshness recovery and explicit SDK cleanup/thread ownership; live-network verification remains separate.

### [#16 — A1-001: Venue-Normalized Final Authorization](https://github.com/btorressz/hyperamm/pull/16)
- **Security:** Quote price/size normalization moves inside trusted final authorization so risk/capital checks bind the economics actually sent to the SDK.
- **Fixed:** Side-aware Decimal rounding, concrete request membership, serialization/idempotence and guarded TESTNET order authority.

### [#15 — Audit 1.0: Review of Phases 1–12](https://github.com/btorressz/hyperamm/pull/15)
- **Docs/Audit:** Added `AUDIT_REPORT_1.0.md` assessing AMM math, risk, agents, exchange integration, simulation, accounting, terminal, security and readiness.
- **Scope:** Original findings and recommendations only; individual fixes followed in later PRs.

### [#14 — Phase 12: React Trading & Liquidity Terminal](https://github.com/btorressz/hyperamm/pull/14)
- **Added:** Twelve-page React operator terminal with `phase12-v1` snapshots, market/AMM visualizations, strategy, execution, risk, agents, Vault, analytics, simulation, logs and settings.
- **Added:** Session history/events, health and quote-stage lineage over typed REST/WebSocket contracts.
- **Security:** Preserved upstream quote/risk/execution and accounting authority.

### [#13 — Phase 11.1: Accounting High-Water & Fill Reconciliation](https://github.com/btorressz/hyperamm/pull/13)
- **Fixed:** Equity peaks update after committed PAPER fill/fee/funding changes, not only mark updates.
- **Security:** Reconcile executed fills against immutable ledger identities and expose divergence; inconsistent accounting blocks CREATE/REPLACE while cancellation remains allowed.

### [#12 — Phase 11: Deterministic Vault & Accounting](https://github.com/btorressz/hyperamm/pull/12)
- **Added:** Average-cost PAPER accounting, immutable idempotent ledger, fees/funding, equity, drawdown, capital reservations and Vault APIs/UI.
- **Security:** Bind accounting version/fingerprint to final quote authorization; TESTNET unsupported cash/economic fields remain explicit PARTIAL/UNAVAILABLE.

### [#11 — Phase 10.1: Isolated Simulation Worker & Provenance](https://github.com/btorressz/hyperamm/pull/11)
- **Fixed:** Move deterministic scenario and optimizer work from FastAPI's operational event loop to one lifespan-owned worker/private event loop.
- **Security:** Bounded research admission (429 on concurrent work), cancellation-safe slot retention and worker shutdown; code-owned simulation version/fingerprints.

## 2026-10-06

### [#10 — Phase 10: Deterministic Simulation & Optimization](https://github.com/btorressz/hyperamm/pull/10)
- **Added:** Offline deterministic market scenarios, isolated PAPER strategy/risk/agent/AMM runs, simulated execution/fills and performance trace.
- **Added:** Bounded strategy/agent grid optimization with training/validation scoring and dataset/run provenance.
- **Status:** Original PR flagged incomplete environment-specific acceptance; subsequent PRs hardened provenance and worker isolation.

### [#9 — Phase 9: Supervisory Agents](https://github.com/btorressz/hyperamm/pull/9)
- **Added:** Deterministic Regime, Toxic Flow/Adverse Selection and Execution Quality agents plus conservative supervisor.
- **Enhanced:** Bounded agent quote adaptation, fill/markout telemetry, agent event APIs and frontend observability.
- **Security:** Agent fingerprints bind into final authorization; agents cannot bypass the risk firewall or invent unsupported TESTNET fill quality.

## 2026-10-05

### [#8 — Phase 8.2: RedStone Public HTTP Fallback](https://github.com/btorressz/hyperamm/pull/8)
- **Added:** No-key public HTTP fallback under the **same RedStone provider identity**, with separate freshness budget and bounded polling/backoff.
- **Fixed:** One consensus vote across RedStone Live WS and HTTP fallback; fresh Live transport takes precedence.

### [#7 — Acceptance Fixture Fixes](https://github.com/btorressz/hyperamm/pull/7)
- **Tests:** Updated legacy generation/adaptation failure injection and perpetual-timestamp fixtures to match the current quote pipeline.
- **Scope:** No production-code change; restored intended failure/recovery regression coverage.

### [#6 — Phase 8.1: RedStone Live Protocol Fix](https://github.com/btorressz/hyperamm/pull/6)
- **Fixed:** RedStone subscription payload, enabled configuration checks and live price-protocol handling.
- **Security:** Kept consensus, provider trust roles and final authorization unchanged.

### [#5 — Phase 8: Reference Integrity & Institutional Risk Firewall](https://github.com/btorressz/hyperamm/pull/5)
- **Added:** RedStone primary, native Hyperliquid oracle/mark/L2, Kraken and CoinGecko reference evidence with source health, freshness and provenance.
- **Added:** Reference integrity, deterministic consensus/risk firewall and final quote authorization binding to market, agent/risk and reference evidence.
- **Status:** Initial PR noted incomplete environment-specific acceptance; later work expanded and hardened providers.

### [#4 — Phase 7: Perpetual Context & vAMM Reference Pricing](https://github.com/btorressz/hyperamm/pull/4)
- **Added:** Native mark/oracle/funding/OI, signed basis metrics and perpetual position/margin context from official SDK normalization.
- **Enhanced:** Perpetual-aware fair-value/reference pricing and versioned freshness checks without changing earlier AMM or execution authority.

### [#3 — Phase 6: Volatility & Book-Imbalance Adaptation](https://github.com/btorressz/hyperamm/pull/3)
- **Added:** Bounded unique price history, realized volatility, L2 depth imbalance, warmup and deterministic spread/size adaptation.
- **Security:** Replay/out-of-order filtering and bounded multipliers preserve risk/execution limits.

### [#2 — Phase 5: Inventory-Aware Quotes](https://github.com/btorressz/hyperamm/pull/2)
- **Added:** Signed inventory state/policy, reservation-price and size skews, soft/hard inventory protections.
- **Security:** PAPER position derives from fills; TESTNET must use authoritative account state and fail closed if uncertain.

## 2026-10-04

### [#1 — Phase 4.1: AMM Sizing & Fail-Closed Execution](https://github.com/btorressz/hyperamm/pull/1)
- **Fixed:** Incremental constant-product reserve movement determines CLOB sizing; concentrated-liquidity curves preserve per-side quote budgets/minimums.
- **Security:** Unsafe generation/market/risk conditions cancel resting strategy orders; serialized reconciliation, kill-state handling and guarded TESTNET partial-fill/unknown-state reconciliation.
- **Foundation:** Establishes the first merged PR in this changelog; earlier project development is outside the reviewed PR range.

---

## Historical audits and acceptance

For deeper investigation, consult [Audit 1.0](AUDIT_REPORT_1.0.md), [Audit 2.0](AUDIT_REPORT_2.0.md), [architecture](docs/ARCHITECTURE.md), [development roadmap](docs/ROADMAP.md), Phase 15 reports ([15.1](docs/PHASE151_ACCEPTANCE.md), [15.2](docs/PHASE152_ACCEPTANCE.md), [15.3](docs/PHASE153_ACCEPTANCE.md), [15.4](docs/PHASE154_ACCEPTANCE.md), [15.5A](docs/PHASE155A_ACCEPTANCE.md), [15.5B](docs/PHASE155B_ACCEPTANCE.md)), and Phase 16 documentation ([16.1A](docs/PHASE161A_CONTRACTS.md), [16.1B](docs/PHASE161B_ACCEPTANCE.md), [16.2](docs/PHASE162_ACCEPTANCE.md), [16.3](docs/PHASE163_ACCEPTANCE.md), [16.4](docs/PHASE164_ACCEPTANCE.md)). PR bodies contain their contemporaneous tests, limitations and implementation detail. **A merged PR is not by itself proof of production, signed execution, market-data licensing, genuine venue delivery or completed independent acceptance.**

