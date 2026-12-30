# Phase 20 market research acceptance

## Baseline and predecessor review

Remote `main` resolved to `9aaecc7bd3e66f6c52ca9232ab34cfcb75016569` before work began. The clean frozen worktree and the Phase 20.7 branch started at that commit. GitHub records all four predecessors as merged into `main`. The inventory below describes each merge relative to its first parent. The combined history touches 78 distinct paths.

| Milestone | Merge on main | First-parent changes | Reviewed ownership and evidence |
| --- | --- | --- | --- |
| 20.0–20.1 | `22bb51be4e51d477b8286ca7e23ef711b2028eda` | 29 files, +2,345 / −122 | Canonical identities, lazy inventory and namespace pages, cursor and retention contracts. [PR #116](https://github.com/btorressz/hyperamm/pull/116) · [Architecture](PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md) · [Acceptance](PHASE20_0_1_ACCEPTANCE.md) |
| 20.2–20.3 | `dc421ff3b3733c1968a9da10e44fdb410c3fd83a` | 31 files, +2,290 / −94 | Five capability decisions, context and selected books, field quality, independent clocks and units. [PR #117](https://github.com/btorressz/hyperamm/pull/117) · [Architecture](PHASE20_CAPABILITY_AND_OBSERVATION_ARCHITECTURE.md) · [Acceptance](PHASE20_2_3_ACCEPTANCE.md) |
| 20.4–20.5 | `b3ec445c75a8ac537d42f21788c8a4616279bd16` | 47 files, +2,490 / −242 | Scoped evidence, admission and worker binding, editable presets, hypothetical and source-constrained risk, recovery readback. [PR #118](https://github.com/btorressz/hyperamm/pull/118) · [Architecture](PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md) · [Acceptance](PHASE20_4_5_ACCEPTANCE.md) |
| 20.6 | `9aaecc7bd3e66f6c52ca9232ab34cfcb75016569` | 37 files, +1,988 / −429 | Retained-scope search, query-bound cursors, stale selection handling, responsive evidence and PAPER handoff. [PR #119](https://github.com/btorressz/hyperamm/pull/119) · [Acceptance](PHASE20_6_EXPLORER_ACCEPTANCE.md) |

For the exact changed-file inventories, run `git diff --name-status <merge>^1 <merge>` using each merge above. The project entry points and inherited acceptance scope are documented in [README](../README.md), [Summary](../Summary.md), [CODEBASE](../CODEBASE.md), [CHANGELOG](../CHANGELOG.md) and the [roadmap](ROADMAP.md). Inherited safety and recovery boundaries come from [Audit 4.0](../AUDIT_REPORT_4.0.md), [H-A](AUDIT4_HA_ACCEPTANCE.md), [H-B](AUDIT4_HB_ACCEPTANCE.md), [H-C](AUDIT4_HC_ACCEPTANCE.md), [H-D](AUDIT4_HD_ACCEPTANCE.md), [Phase 18.7](PHASE18_7_FINAL_ACCEPTANCE.md), [Phase 19](PHASE19_ACCEPTANCE.md) and the [recovery runbook](PHASE19_RECOVERY_RUNBOOK.md).

PR #119 reported 4,610 backend and 979 frontend tests, four byte-identical financial captures, 71 fixture namespaces and 4,615 unique fixture records, 72 initial fixture sends, zero additional sends for retained queries, and 47 workflow groups across four browser harnesses. These are historical results for the baseline.

## Architecture and authority

| Stage | Authority and binding |
| --- | --- |
| Official inventory and metadata | `market_universe_contracts.py`, `market_universe_scopes.py` and `MarketUniverseDiscovery` qualify network, type, exact DEX and source coin. Provider-local position belongs to that namespace. Inventory completeness and namespace/record completeness are independent. Discovery pagination retains current generations and fails closed when a cursor outlives them. [Discovery owner](../backend/app/market_data/market_universe_discovery.py) |
| Capabilities and observations | `market_capabilities.py` derives discovery, observation, PAPER, operational and signed venue decisions independently. `MarketSummaryObservations` uses the shared weighted provider budget and validates public context and book fields separately. Context is bound to fingerprinted namespace metadata and position. Anonymous rows can still be misaligned upstream without independent per-row identity. The selected public book has a separate provider event clock. [Observation owner](../backend/app/market_data/market_summaries.py) · [Field validators](../backend/app/market_data/public_perp_financials.py) |
| Explicit PAPER preparation | Scoped profile, preset and preview resolve an exact namespace generation and metadata fingerprint on the server. The requested AMM, preset controls, synthetic scenario, risk and financial-source assumptions enter the proposal explicitly. Catalog and scope bindings are mutually exclusive. Collateral resolution and margin/denomination support each require separate evidence. [Routes](../backend/app/api/market_universe.py) · [Scope evidence](../backend/app/market_data/scoped_paper_evidence.py) · [Financial metadata](../backend/app/market_data/market_risk_metadata.py) |
| Admission and simulation | The route checks current scope before preflight and revalidates its guard and binding after asynchronous work. The executor checks again before admission to the one shared worker. The service checks at simulation start. After start, the run uses captured immutable inputs. `generalized_market_profiles.py`, `market_profiles.py`, `scoped_scenario.py`, `asset_presets.py`, `scenarios.py`, `asset_policy.py` and `market_risk_engine.py` compose the existing AMMs, compiler, precision, fills, funding and Decimal ledger. [Admission](../backend/app/simulation/generalized_market_profiles.py) · [Executor](../backend/app/simulation/executor.py) · [Risk](../backend/app/risk/market_risk_engine.py) |
| Durable readback | The existing research infrastructure and journal publish validated accepted-result evidence. Receipt validation rederives identities and fingerprints offline and ties result, input and ledger evidence to the accepted run. Backup holds the storage leases and verifies a separate staged copy. Current provider access is independent of historical inspection. [Infrastructure](../backend/app/infrastructure/research.py) · [Receipt validator](../backend/app/recovery/receipts.py) · [Backup](../backend/app/recovery/backup.py) |
| Explorer-to-research handoff | Market Explorer, scoped page/results and Details, Market Summary, Generalized PAPER and Research History reuse the existing client validators. `useScopedMarketPages` owns query/cursor continuation. `useMarketSummaries` binds observations to the actual namespace generation, including a selection from aggregate retained search. Preview and explicit admission precede local submission. [Explorer](../frontend/src/components/markets/MarketExplorer.tsx) · [Retained search architecture](PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md#phase-206-retained-search) |

The six operational supervisory roles retain their bounded inputs to the operational strategy. The three research advisers provide observations. Operational quotes still require the existing RiskFirewall and FinalQuoteAuthorization and can be stopped independently by Kill. Scoped observations, classification, presets, capability decisions and local results carry no operational or signing authority. The acceptance path uses unsigned fixtures and public Info reads. Signed Testnet remains a separate Phase 22 gate. [Operational boundaries](AUDIT4_HB_ACCEPTANCE.md) · [Research advisory boundary](../backend/app/api/market_universe.py)

## Controlled financial compatibility

The published probes ran in the frozen worktree and the candidate worktree with the same CPython and dependency environment. `cmp` returned equality for each pair. The published capture hashes and the native combined evidence digest all reproduced.

| Legacy capture | Controlled cases | SHA-256 in both trees |
| --- | --- | --- |
| Standard Generalized PAPER | 38 comparison pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 comparison pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL and portfolio | 39 dataset fingerprints and three simulated market runs | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

Native combined evidence digest is `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad`. Reproduce in each `backend/` worktree with `PYTHONPATH=.:tests`. Run `python tests/phase187_paper_compatibility.py standard`, the same command with `asset`, the published native probe, and `python tests/phase166a_parity.py --output replay.json`. Compare complete captures with `cmp` and `sha256sum`. [PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Replay probe](../backend/tests/phase166a_parity.py)

The separately versioned `phase207-scoped-v1` capture covers 12 deterministic scenarios across 11 fixture markets, each with both curves. It completed 24 API, worker and journal runs and recorded 154 synthetic fills. The fixtures cover Core crypto, HIP-3 crypto, equity, index, commodity/metal, energy, FX, rates, other and unknown classification. Reference prices range from `0.001` to `1000000` and size precision ranges from zero to six decimals. Both curves completed both the Core and the HIP-3 source-constrained cases, and four runs modeled explicit hypothetical risk. The owner reused its spot capture across fixtures, with five upstream fixture calls total. Two fresh candidate captures and one capture loading frozen production modules matched byte for byte. SHA-256 is `b3ab2e1a72d72ef4fedb6f397a7976b8e6923e72af6b70800e3504fc33cd4fc6`. Reproduce with `PYTHONPATH=.:tests python tests/phase207_scoped_compatibility.py` from `backend/`. [Capture runner](../backend/tests/phase207_scoped_compatibility.py)

| Independent numerical check | Executed evidence |
| --- | --- |
| Constant Product | Reserve and price relationships, swap math and positive reserves, fixed product during the defined swap, recentering and inventory-aware quote changes, directional price and lot quantization. |
| Concentrated Liquidity | Target reserve relationships, concentration range validation, active-range liquidity weights, inventory behavior and price and lot quantization. |
| Both curves and ledger | Positive non-crossing size and price, minimum notional, inventory and cost basis, fee accounting, signed interval funding, realized and unrealized P&L, ending equity and capital reservation against independent rational arithmetic. |
| Risk | Independent initial and maintenance margin, exposure and projected capital comparisons for modeled snapshots. Fixtures preserve operator classifications and the precise PAPER quote assumptions. |
| Captured failures | `CONFIGURATION_INVALID`, `FUNDING_MODEL_UNSUPPORTED`, `MARKET_DELISTED`, `CONFIGURATION_FINGERPRINT_MISMATCH` and `SCOPED_GENERATION_STALE`. Eight altered receipt fields were rejected. |

In the closed-form reserve fixture, `(10, 1000)` has a product of `10000`. A swap of 10 base produced reserves `(20, 500)` and paid 500 quote. A swap of 1000 quote produced `(5, 2000)` and paid 5 base. The independent concentration check uses multipliers `1`, `1/3`, `1/9`, `1/9` at 200, 400, 600 and 800 basis points, then normalizes the resulting reserve deltas. The product check applies to the defined virtual swaps and recentering fixture.

| Source-constrained fixture | Curve | Fills | Ending base | Fees | Funding | Ending equity | Reserved capital |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core `BTC` | Both independently | 2 each | −0.03831 | 0.469729322 | 7.2927050085 | 99977.2408756865 | 5407.66391 |
| HIP-3 `xyz:CRYPTO` | Constant Product | 36 | −16.776 | 3.3271697485 | 0.76612682520 | 99846.5684040767 | 4254.940550 |
| HIP-3 `xyz:CRYPTO` | Concentrated Liquidity | 36 | −18.940 | 3.4184206006 | 0.81536578680 | 99824.4560191862 | 4701.312598 |

Fee, funding, equity and reservation amounts are in each scenario's declared hypothetical quote unit. The tests independently verified initial and maintenance margin at 20% and 5% of modeled source-constrained notional and at 20% and 10% in the explicit hypothetical risk fixtures.

[Independent numerical and receipt assertions](../backend/tests/test_phase207_scoped_compatibility.py)

## Scope retirement, resources and recovery

The focused scoped suite passed 12 cases on the updated test file. The retained-search aggregate ID was rejected at both the observation and PAPER routes, while the actual namespace generation worked. The same executor slot remained busy for a scoped request after a legacy request stopped waiting. Both the live busy slot and a closed preflight returned `PAPER_WORKER_BUSY`. Existing cases exercised post-preflight and pre-start retirement, and allowed an already-started run to complete. [Scoped authority checks](../backend/tests/test_phase204_scoped_paper.py)

A completed scoped result was accepted into the real journal, then evolved through generation expiry, newly qualified delisted metadata and an unavailable provider fixture. The ordinary restarted backend returned the exact same historical result. Verified backup and staged restore reopened it in a separate read-only backend process, with one retained job, disabled provider acquisition, rejected run submission and equal backup and staged bytes. A separate Phase 19 and scoped focused run passed 94 tests in 106.71 s, with one Starlette warning. That run exercised local process failures, interrupted-job handling, three-store backup, rollback and upgrade rehearsal, venue quarantine, recovery restrictions, and independent Kill. [Scoped restart test](../backend/tests/test_phase204_scoped_paper.py) · [Phase 19 process tests](../backend/tests/test_phase195_final_acceptance.py)

The 45-case discovery, search and observation resource run passed. The traversal verified 71 fixture namespaces, 4,615 distinct canonical IDs, 72 provider sends and zero additional sends for retained search. It ended with 16 retained scoped generations and 1,040 retained records. A separate stress case hit the 12,288-record ceiling. Focused fixtures exercised coalescing, six admitted scoped acquisitions, three simultaneous discovery sends, three concurrent observation acquisitions, 24 observation starts and cache entries, shared weight, 429 backoff, deadline, cancellation and shutdown draining. [Traversal](../backend/tests/test_phase20_scoped_discovery.py) · [Search](../backend/tests/test_phase206_market_search.py) · [Observations](../backend/tests/test_phase203_scoped_observations.py) · [Resource fixtures](../backend/tests/test_phase203_scoped_resources.py)

The production defaults inspected for this run were 900 provider weight per rolling minute, three discovery workers, six admitted acquisitions and 48 scoped waiters, 16 retained generations and 12,288 records, 100 discovery rows per page, 13 observation selections, three concurrent observation acquisitions, 24 observation cache entries and starts per minute, and a six-second observation deadline. The observation cache and explicit refresh cooldown are 15 and five seconds respectively. HTTP transport has a five-second timeout within the owner deadline and weighted 429 backoff. Preflight uses two threads and four admitted calls. One simulation slot, 120 frames and a 2 MB result transport bound apply. [Provider budget](../backend/app/market_data/provider_budget.py) · [Discovery](../backend/app/market_data/market_universe_discovery.py) · [Observation bounds](../backend/app/market_data/market_summaries.py) · [Executor](../backend/app/simulation/executor.py)

## Browser and accessibility acceptance

Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1 executed the local harnesses. The runs covered 320, 390, 768, 1,024, 1,440 and 1,920 CSS pixels and actual browser 200% zoom. At zoom, the 1,440-pixel viewport measured 720 CSS pixels and device pixel ratio 2.

| Harness | Workflows | Layouts | Axe scans | Page errors or automated violations | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Phase 20.6 Explorer | 15 | 11 | 7 | 0 | 42.846 s |
| Phase 18.7 terminal | 14 | 71 | 26 | 0 | 108.379 s |
| Audit 4.0H-D | 7 | 5 | 2 | 0 | 42.621 s |
| Phase 19.4 recovery | 11 | 5 | 1 | 0 | 23.369 s |

The Phase 18.7 harness completed all 39 route/mode combinations. Explorer fixtures verified paging beyond page one, bounded query-cache cleanup, stale and late evidence retirement, selected Details, independent context and book clocks, hidden-document refresh suppression, keyboard handoff, separate explicit preflight for both curves, expected rejection and historical inspection. It made 16 fixture provider sends, including six books and four contexts, with none added by cached search, filtering, sorting or pagination. Recovery checked provider and submission restrictions, genuine restart and independent emergency Kill. [Explorer harness](../frontend/tests/browser-phase2001.py) · [Terminal and Audit H-D harness](../frontend/tests/browser-phase187.py) · [Recovery harness](../frontend/tests/browser-phase194.py)

The seven inherited contrast entries were reproduced. The six occurrences of the same decorative icon measured 13.58:1 at 390 pixels. The shared title measured 15.04:1 at 1,440 pixels. The two inherited Replay table review entries were reproduced. Additional checks at both widths verified the table's three accessible headers, bid/ask row groups, keyboard traversal, a visible 2 px focus outline, tabular unwrapped numerals and no document overflow. The axe manual review entries remain recorded. Firefox and WebKit were blocked by HTTP 403 from the Playwright download hosts. Native Safari, native OS and physical mobile coverage and manual assistive technology remain `NOT RUN`.

The locked frontend install, TypeScript typecheck, 979 tests and production build passed with Node 24.22.3 and npm 11.19.1. The final rerun recorded 1.295 s for `npm ci`, 9.087 s for `npm run typecheck`, 20.942 s for `npm test` and 13.401 s for `npm run build`. The test runner recorded zero failures, cancellations, skips or todos. Installation reported the esbuild `allowScripts` advisory, the test suite reported its Zustand storage notice, and Vite reported 15 React Query directive notices and one chunk-size advisory. Reproduce from `frontend/` with those four commands. Run the three linked browser drivers from the repository root with the project Python, browser and axe-core paths. Pass `--audit4-hd` to `browser-phase187.py` for the fourth harness.

## Regression environment and commands

The clean worktree at `a3361ba1d5bdaf71ec51d9566fd0467c72e096d1` passed **4,618 backend tests** in 581.33 s with zero failures, errors or skips. The nine warnings were four Starlette TestClient/httpx import notices, three Pydantic instance-field deprecations, one scikit-learn parameter deprecation and one intentional malformed-serialization fixture warning. The delivery commit adds reports and captured evidence to that exact acceptance-code revision. The optional browser-engine and platform limits are recorded above.

The backend uses CPython 3.12.14, pip 25.0.1, pytest 9.1.1, pytest-xdist 3.9.0, pytest-asyncio 1.5.0, FastAPI 0.170.4, Starlette 1.11.2, HTTPX 0.29.0, Pydantic 2.14.4, NumPy 2.6.0 and Hyperliquid Python SDK 0.24.1 in this verification. An editable install included the documented `test`, `redis`, `ml` and `yahoo` extras and `pytest-xdist`. `pip check` reported no broken requirements. [Resolved packages](acceptance/phase207/python-environment.txt)

```sh
# From backend/ with the project interpreter and installed extras
python -m pip check
PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest \
  -n 4 --dist loadfile -q -rs --tb=short --junitxml=phase207-backend.xml

# From the repository root with Playwright installed and AXE pointing to axe.min.js
python frontend/tests/browser-phase2001.py --python "$(command -v python)" --axe "$AXE" --output phase207-explorer
python frontend/tests/browser-phase187.py --python "$(command -v python)" --axe "$AXE" --output phase207-terminal
python frontend/tests/browser-phase187.py --audit4-hd --python "$(command -v python)" --axe "$AXE" --output phase207-audit-hd
python frontend/tests/browser-phase194.py --axe "$AXE" --output phase207-recovery
```

## Final milestone matrix

| Milestone | Decision | Executed evidence and scope |
| --- | --- | --- |
| 20.0 · Inventory and catalog contracts | PASS | The official Mainnet inventory qualified all 11 returned identities. Testnet reported one malformed entry and preserved an unknown inventory total. The two attempted namespaces qualified independently. [Official matrix](PHASE20_PERP_COVERAGE_MATRIX.md#official-inventory-and-coverage-denominators) |
| 20.1 · Discovery, search and pagination | PASS | The 71-namespace traversal, authenticated cursor compatibility, query binding, partial inventory, capacity and expiry fixtures passed. Retained filtering and metadata sorting reused upstream evidence. [Resource and race evidence](#scope-retirement-resources-and-recovery) |
| 20.2 · Capability registry | PASS | Scoped route and authority tests observed independent decisions. The observation and PAPER routes rejected aggregate retained-search generation IDs. A selected scenario promoted only its admitted curve. [Scoped authority checks](../backend/tests/test_phase204_scoped_paper.py) |
| 20.3 · Public observations | PASS | Four selected contexts qualified. Three current two-sided books independently qualified. The selected one-sided/unavailable case, invalid fields, context position, clocks, units, expiry and metadata change were exercised through live and deterministic evidence. Anonymous positional context remains a provider-wire limitation. [Observed sample](PHASE20_PERP_COVERAGE_MATRIX.md#observed-sample-and-scenario-outcomes) |
| 20.4 · Scoped AMM/PAPER | PASS | Both curves completed for the eligible fixed-input fixture matrix and three selected official instruments. The fourth official instrument admitted both curves and produced two explicit worker rejections under its published assumptions. [Numerical evidence](#controlled-financial-compatibility) · [Official outcomes](PHASE20_PERP_COVERAGE_MATRIX.md#observed-sample-and-scenario-outcomes) |
| 20.5 · Asset-family research | PASS | Both curves executed the eight named families and unknown, including editable assumptions, coarse and fine lots, funding, exposure and unit constraints. Optional taxonomy was checked separately. [Numerical evidence](#controlled-financial-compatibility) · [Public taxonomy](PHASE20_PERP_COVERAGE_MATRIX.md#provider-contracts) |
| 20.6 · Market Explorer | PASS | Chromium passed all 39 route/mode combinations and the scoped workflows, including responsive Details, cache/expiry, handoff, both curves and recovery restrictions. Independent browser-engine and assistive technology gates remain separate. [Browser evidence](#browser-and-accessibility-acceptance) |
| 20.7 · Final acceptance | CONDITIONAL | Bounded local research, 4,618 backend and 979 frontend tests, official probes, historical parity and durable recovery passed their recorded gates. Wider Testnet qualification, continuing provider behavior, additional browser engines, platforms and signed venue acceptance remain open. [Coverage matrix](PHASE20_PERP_COVERAGE_MATRIX.md) |

**Exit decision · CONDITIONAL.** The bounded local research architecture passed its executed gates. Official coverage is limited to the recorded windows and scenario cohort. Complete Testnet qualification, anonymous context identity, source-constrained risk on additional markets and sustained provider behavior remain open. Firefox and WebKit are `BLOCKED` in the current environment. Native platform, physical device and manual assistive-technology acceptance are `NOT RUN`. Phase 22 owns separately authorized signed venue acceptance.

The confirmed defect was Low severity and affected the new probe's report. It interrupted preliminary runs when a result omitted optional research-risk data. The corrected reporter accepts the omitted field and was rerun successfully on both networks. Additional report checks distinguish observed registry state, source-risk preparation and per-curve outcomes. The Replay harness expansion verifies the inherited review items and preserves their manual-review status. [Coverage probe](../backend/tests/phase207_market_coverage.py) · [Replay assertions](../frontend/tests/browser-phase187.py)

## Phase 21 handoff

Reuse canonical identities, scope generations, capability and PAPER evidence, the deterministic scenario compiler, existing AMMs and quote compiler, Phase 17 portfolio contracts, Decimal accounting and risk calculations, financial-source contracts, the Phase 19 journal, the single research executor, and the existing Starter, Pro and Institutional flows.

Define multi-instrument scenarios with immutable per-leg provenance and independently qualified snapshots. Specify unit-aware accounting, per-DEX collateral partitions, independent exposure controls, authorized valuation assumptions, aggregation rules, portfolio funding and stress. Reconcile each leg to the aggregate with independent numerical checks and retain the complete portfolio provenance in the existing durable lifecycle.
