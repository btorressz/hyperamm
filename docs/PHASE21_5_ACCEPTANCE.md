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
