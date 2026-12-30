# Phase 21.0 and 21.1 acceptance

## Baseline and scope

Remote `main` and the clean checkout both resolved to `f92a4732f97d1c1c4df5a9e68ac4e64241873bc5`, the merge of PR #120. The predecessor review covered the original Phase 17 capture, accounting, temporal and terminal contracts, Phase 19 receipt and recovery ownership, and the first-parent changes and GitHub records for the five Phase 20 milestones.

| Predecessor | Merge | Relevant ownership |
| --- | --- | --- |
| PR #116 | `22bb51b` | Canonical Core and HIP-3 identity, namespace scope and retention |
| PR #117 | `dc421ff` | Independent capabilities, public observations and financial units |
| PR #118 | `b3ec445` | Scoped PAPER evidence, both AMMs and financial-source readiness |
| PR #119 | `9aaecc7` | Retained-market search and browser handoff |
| PR #120 | `f92a473` | Bounded market acceptance and financial compatibility probes |

PR #120 reported 4,618 backend tests, 979 frontend tests, 24 scoped PAPER runs and 154 reconciled hypothetical fills. Those are predecessor results. Phase 21 adds selected-instrument preparation, partition reconciliation, valuation and immutable preview provenance. [Phase 20 acceptance](PHASE20_MARKET_ACCEPTANCE.md) · [Phase 21 contracts and compatibility matrix](PHASE21_PORTFOLIO_AND_RISK_MODEL.md)

## Financial compatibility

Frozen main and the candidate used the same CPython 3.12.14 and pinned Phase 20 dependency environment. `cmp` found byte equality in each pair. The expected hashes reproduced in both worktrees.

| Capture | Cases | SHA-256 |
| --- | --- | --- |
| Standard Generalized PAPER | 38 comparison pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 comparison pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL and portfolio | 39 datasets | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |
| Scoped PAPER | 24 runs, both AMMs | `b3ab2e1a72d72ef4fedb6f397a7976b8e6923e72af6b70800e3504fc33cd4fc6` |

The native combined evidence digest is `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad`. Reproduction uses the published Phase 20 commands and native probe. [Published commands](PHASE20_MARKET_ACCEPTANCE.md#controlled-financial-compatibility) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility)

The independent Phase 21 foundation capture ran twice with byte-identical output. SHA-256 is `d23101d2419b8edfc66b0fea0f71dca7ccaab4b7f6c387e9bd5170f74cc2b968`. It prepares Core BTC, Core ETH and HIP-3 BTC on distinct namespace clocks and uses both curves. Rational expectations verify 70,000 allocated plus 30,000 reserve in the Core pool, a separate 14 ETH allocated plus 6 ETH reserve, and a 20,000 quote reservation with exact release. The report gives 150,000 at the explicit 2,500 USDC/ETH rate, 140,000 at 2,000 and a 100,000 valued subtotal with unavailable complete total when the rate is removed. It rejects forged accepted results, a wrong metadata fingerprint, excess allocation, missing PAPER quote mapping and expired scope. The same evidence remains consistent in offline validation after expiry. [Capture runner](../backend/tests/phase2101_portfolio_compatibility.py)

```sh
# From backend/
PYTHONPATH=.:tests python tests/phase2101_portfolio_compatibility.py > phase2101.json
sha256sum phase2101.json
```

## Local verification

| Check | Result |
| --- | --- |
| Phase 21 contract, preview and capital tests | 76 checks across modeled clocks and resource caps, independent scope/expiry/retirement, source coalescing, request bounds and cancellation, capital conservation, reservations, signed exposure, reporting status and tampering. |
| Existing focused regressions | 53 scoped PAPER/asset tests and 113 combined native capital, financial and Phase 21 capital checks passed in separate runs. Counts overlap the full suite. |
| Full backend suite | 4,693 passed and one failed in 694.70 s, with eight warnings and zero skips or errors. The sole failure was the Phase 17 static isolation test's fixed module list. The final test-only change adds the four Phase 21 modules to that list and retains the checks for prohibited API, runtime and order calls. The Phase 17 isolation file and all Phase 21 tests then passed together, 78 of 78 in 5.25 s. |
| Full frontend suite | 980 passed, zero failures, cancellations or skips. Includes native portfolio, market, scoped PAPER and recovery-related contract tests. |
| TypeScript and production build | Passed. Vite reported existing TanStack Query module directive and bundle size warnings. |
| Native portfolio Chromium | 22 workflow groups, five viewports, 60 real native engine calls and no unexpected console or page errors. Four deliberate fault responses exercised recovery UX. |
| Scoped PAPER Chromium | 15 workflow groups, 11 layouts, seven axe scans, both real scoped PAPER curves and receipt readback after scope retirement. No page errors. |
| Recovery Chromium | 11 checks, five widths and actual zoom. No page errors or axe violations. |
| Generalized frontend wire check | The compiled client accepted the real three-leg response and exact complete initial-capital value of 150,000. Frontend unit coverage also checked non-authoritative flags, tampered sources and sanitized errors with cancellation forwarding. |

Browser runs used Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1. The first native browser attempt was interrupted by a Vite development reload during a client edit and passed after restarting with file watching disabled. The first scoped browser attempt rejected an asset-policy response after HTTP 200. Both the frozen-main control and candidate diagnostic rerun passed the same workflow. No application workaround was used for either rerun.

The browser drivers were `frontend/tests/browser-phase176.py`, `frontend/tests/browser-phase2001.py` and `frontend/tests/browser-phase194.py`. The Cloud run remapped the native harness's backend port to 9003 and frontend port to 5174, with matching Vite proxy settings, and set the scoped harness's backend port to 9002. Recovery used its dynamically allocated loopback ports. The native harness used the configured public BTC/ETH/SOL metadata. Scoped and recovery checks used bounded unsigned fixtures.

The full backend run used `PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -n 3 -q` from `backend/`. Its warnings were three Starlette TestClient/httpx import notices, one scikit-learn coefficient parameter deprecation, three Pydantic instance-field deprecations and one intentional malformed serialization fixture. The follow-up rerun used `python -m pytest -q tests/test_phase171a_isolation.py tests/test_phase210_generalized_config.py tests/test_phase210_generalized_preview.py tests/test_phase211_capital.py`. Frontend verification used Node 24.22.3 and npm 11.19.1 with `npm ci`, `npm run typecheck`, `npm test` and `npm run build`. Installation reported the esbuild allowScripts advisory. The existing frontend unit runner emitted the Zustand browser-storage notice during its isolated checks.

## Decision and remaining gates

The verified scope is bounded local configuration preparation and pure financial accounting. The portfolio preview checks and binds the entire selected cohort and reports the earliest deadline. The same provider, preflight, simulation and recovery owners retain their existing roles. The preview produces no simulation result or completed execution receipt. Both AMMs, native portfolio workflows, the six operational supervisors, three research advisers, RiskFirewall, FinalQuoteAuthorization and emergency Kill keep their existing authority.

The observed collateral and margin evidence covers each selected market independently. Supported source-constrained risk uses explicit modeled valuation inputs; current public metadata supplies no qualified directional reporting conversion. Wider Testnet qualification, anonymous positional context upstream limitations, unsupported denominations and separately signed venue acceptance remain Phase 20 limits. Runtime portfolio execution, resource acceptance at scale, dynamic reservations, and portfolio stress are later Phase 21 milestones. [Phase 21.2 handoff](PHASE21_PORTFOLIO_AND_RISK_MODEL.md#phase-212-handoff)
