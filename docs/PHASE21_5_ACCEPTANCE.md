# Phase 21.5 — Institutional portfolio terminal (draft implementation)

## Baseline and scope

Frozen main: `38bec3fa7a369447ff7820c16f0a00fae5f7fe24` (merged PR #124). This change is a frontend-led implementation on the existing generalized Portfolio Research and historical receipt surfaces. The original native BTC/ETH/SOL workspace and its routes remain in place.

## Reuse, enhancement and additions

| Capability | Existing owner / change |
| --- | --- |
| Scoped market navigation | Reuse `useScopedMarketPages`, namespace generations and existing bounded discovery APIs. |
| Asset-family presets | Reuse the scoped preset endpoint and existing asset classifications and curve controls; no local preset mathematics. |
| Portfolio builder | Add structured selection, capital pools, allocations, clock, declared unit, explicit valuation and risk-limit controls; retain advanced JSON import. |
| Workload | Present separate normal and two-arm budgets before submission. The server remains authoritative. |
| Risk history | Derive informational end-of-frame deficits and declared exposure ceiling observations from retained frame evidence, distinguish closing server assessment, recovered breaches, unavailable evidence and local HALT counts. |
| Charts | Reuse HistoryChart for native partition equity and explicitly comparable reporting equity, preserving gaps in missing valuation. |
| Comparison and provenance | Present native per-market contributions, captured sources and export of the validated research result. Existing stress, agent and receipt readers are reused. |
| Validation | Check comparison metric coverage, exact decimal differences, reporting units, market partitions, frame cohort and supervisor recommendation indexes. Retire old draft response and preview state. |

The UI projection is not a new risk engine, not a replacement for server authorization, and not a complete historical reconstruction of every intra-frame margin or liquidation condition. Reporting-only devaluation does not change the execution constraint basis. The per-market curve comparison describes the selected models, not a controlled counterfactual comparison of two curves on identical inputs.

## Verification status

This is a draft source implementation. The GitHub connector provided repository reads and branch writes. A direct local Git checkout was blocked by DNS resolution in the execution environment, so the complete TypeScript build, npm tests, browser harnesses, Python regression suite and inherited financial captures have not been executed here. New focused frontend tests and updated historical browser import workflow are registered; independent Codex verification is required before merge or Phase 21.5 acceptance.

No production Python calculation, matching or receipt schema is changed. Historical bytes are not rewritten. Preservation of all inherited compatibility digests must still be demonstrated in the checkout-enabled acceptance environment.

## Open acceptance

- Complete structured-builder and generalized stress browser verification including discovery expiry and re-selection, narrow and wide viewports, keyboard navigation and accessibility.
- Verify mixed collateral and reporting units, stale responses, old and witnessed receipt readback, stress workload boundaries and transient breach scenarios against actual accepted fixtures.
- Verify client projection against independent backend financial oracles in Phase 21.6. Do not interpret observed closing-frame breaches as proof of complete scenario-wide margin risk.
- Confirm comparative curve, agent and model uncertainty presentation and performance under the retained evidence limit. No new signed execution or operational capability.

## Phase 21.6 predecessor checkpoint

The Phase 21.6 review froze GitHub `main` at merged PR #125, `f70d3f24d59f72951f9f199e2bdbca706ed92b88`, and ran its implementation from a clean checkout. The test runner registered `phase215-institutional-portfolio.test.cjs` and executed its four tests within the full frontend suite.

| Predecessor gate | Observed result |
| --- | --- |
| Locked install, TypeScript, production build | PASS. `npm ci` with a workspace cache installed 27 packages. Typecheck and build exited zero. Vite emitted 15 dependency directive notices and one chunk-size warning. |
| Full frontend suite | PASS. 986 passed, zero failed or skipped. The test runner measured 30.461 seconds. The storage-isolation fixture emitted the existing Zustand notice. |
| Generalized portfolio browser | PASS on unchanged application source. Three workflows covered explicit preview and run, both AMM results, and stored receipt readback. The harness rerun used a longer result wait and scoped the HIP-3 ticker locator to the selected-markets table because provenance displays the same ticker. |
| Generalized stress and Research History | PASS on unchanged application source. Four workflows covered explicit stress submission, a common baseline prefix, the agent and local HALT evidence, and verified comparison readback. The accepted comparison was 578,070 bytes. |
| Chromium and axe | Both browser workflows used Chromium 156.0.8078.79, Playwright 1.62.0 and 390/1440 px. Four axe scans reported zero violations. One mobile stress scan retained color-contrast nodes for manual review. No page errors appeared in the completed runs. |
| Full backend suite | PASS. 4,782 passed, eight warnings, zero failures, errors or skips in 1,580.02 seconds. The detached worktree used the published Phase 20 Python pins and three pytest-xdist workers. |

The original draft report above remains part of the predecessor record. Phase 21.6 records the targeted audit findings, the corrected candidate workflow, accessibility and compatibility evidence in the final milestone report. [Phase 21 acceptance](PHASE21_ACCEPTANCE.md)
