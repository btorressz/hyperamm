# Phase 21.3 and 21.4 entry checkpoint

## Scope and disposition

This change addresses Phase 21.2 receipt and modeled execution verification before portfolio stress work begins. GitHub `main` and merged PR #122 both resolve to `85e6c5a742656e8e60e6e78ee6de80a3b9082d88`. Its first parent is PR #121 at `4c6d62b3f240be7411dde037ef12648eaf60f01e`. The first-parent diff introduces bound portfolio admission, coordinated simulation frames, per-leg financial replay, durable portfolio receipts, and generalized execution and receipt inspection in the Portfolio Research workspace. [Merged PR #122](https://github.com/btorressz/hyperamm/pull/122) · [Phase 21.2 acceptance](PHASE21_2_ACCEPTANCE.md)

The merged PR recorded a complete backend run against PR #121 and described its own candidate backend run as in progress. The frozen regression for this checkpoint uses the merged PR #122 worktree. Its compatibility captures establish the historical serialization and modeled financial reference.

## Existing verification boundary

The coordinated PAPER runtime evaluates the full authorized `QuoteLevel` ladder immediately before modeled submission. Its authorization binds the quote, reference, risk, agent and accounting state used by the simulation. The original offline receipt retains quote side, level, price and size. Full quote identity also includes strategy and transformation fields. Checking the original digest requires reconstructing those fields with their exact values and order.

The original offline verifier replays the modeled ledger, checks order and fill evidence, reconciles native balances and reservations, and recalculates portfolio constraints. Reference and accounting facts have separate deterministic sources in the modeled inputs and ledger replay. Qualified final margin can be recomputed from the captured model and the closing position, mark, orders, valuation time and net P&L. The per-frame projected headroom in `PaperRiskFrame` requires the earlier ladder entering the local firewall.

These findings make receipt evidence hardening an independent prerequisite for generalized funding and stress analytics. Phase 21.3 funding attribution, stress execution and durable comparisons, and Phase 21.4 agent presentation and comparison evidence remain open. The subsequent Phase 21.5 interface handoff depends on those result contracts.

## Hardening

| Evidence | Verification |
| --- | --- |
| Authorized quotes | Preserve every transformation field as an ordered metadata column using `QuoteLevel`. Common values and repeat columns share their representation. Reconstruct the full original ladder from the metadata, economics and bound curve, then compare its digest to the authorization. |
| Reference and accounting | Rebuild each modeled reference from the captured input frame. Replay resting fills, funding, marking and quote reservations in their modeled order to verify the authorization accounting identity and version. |
| Local risk and margin | Apply the existing firewall to the retained pre-firewall quote economics and the independently replayed state. Verify the decision and its authorization binding. Recompute qualified projected headroom from the applicable model, position, mark, equity, and existing and candidate orders. Recompute the qualified closing margin snapshot independently, including declared market-risk shocks where present. |
| Supervisory material | Store each distinct recommendation signature once per cohort. Verify its role, binding, material version and quote transformation metadata against the original supervisor policy. The existing SHADOW role stays observational. This check covers the retained recommendation material. Full replay of each underlying supervisory input requires its own evidence. |
| Cancellations and replacement | Derive requests from the existing quote reconciler. Confirm due cancellations before the next frame’s resting matches, retain pending encumbrances across partial fills, and require the exact remaining deadline map. The focused fixture exercises three markets, two independent capital partitions and shared reservation capacity. |

The server binds `phase212-authorization-witness-v1` into new durable receipt inputs and results under the existing execution and journal contracts. Every leg frame in a witnessed result requires its witness. The original format keeps its serialized representation and receives the checks supported by its retained inputs. Historical frames that only carry compact economics provide no independently reconstructed full quote authorization or pre-firewall projected headroom. The digests support local consistency checks. The scope of this evidence is hypothetical PAPER research.

## Frozen financial captures

The published Phase 20 Python pins and CPython 3.12.14 reproduce these captures on merged PR #122. The commands follow the existing compatibility probes and fixed clocks. [Inherited reproduction commands](PHASE21_2_ACCEPTANCE.md#financial-compatibility)

| Capture | SHA-256 |
| --- | --- |
| Standard Generalized PAPER, 38 pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER, 18 pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL and portfolio, 39 datasets | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Native combined evidence digest | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |
| Historical Replay, 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |
| Phase 20 scoped PAPER, 24 runs | `b3ab2e1a72d72ef4fedb6f397a7976b8e6923e72af6b70800e3504fc33cd4fc6` |
| Phase 21 portfolio foundation | `d23101d2419b8edfc66b0fea0f71dca7ccaab4b7f6c387e9bd5170f74cc2b968` |
| Phase 21.2 coordinated execution | `da745327417134f92b15d2e3c3b0812e805c9f60d7f5765148f29458b8dcc2c0` |

Five inherited candidate captures matched directly. The scoped PAPER probe crossed a retained discovery deadline on two runs under concurrent load and refreshed fixture metadata. Its financial fields still matched. Pinning the discovery module’s `monotonic` function to `lambda: clock.seconds` in the scratch copy of `compatibility_fixture` makes its expiry clock advance with the fixture UTC clock. That controlled run matched the published scoped digest byte for byte. This fixture adjustment was local to the acceptance run.

The coordinated capture includes the new evidence and the resulting changes to receipt and result identities. The `--check-frozen` probe compares every pre-existing modeled field after accounting for those specific serialization changes. Run it from `backend/` with the original capture generated from the frozen tree.

```sh
PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python tests/phase212_portfolio_compatibility.py --check-frozen /path/to/frozen-phase212.json > hardened-phase212.json
sha256sum hardened-phase212.json
```

Two independent captures of the hardened format matched at `ebc7700082c375897d2bfd16c59d12e2b6f2517efcb08dd52e59426105ff48e3` and 379,783 bytes. The reference capture is 316,766 bytes. The added witness fields and their dependent identities account for the difference. All prior quote decisions, orders, fills, ledger rows, margin fields, capital snapshots, and rejections match. The same fixture uses both curves, separate USDC and ETH partitions, and 20 modeled frames. Comparable ending equity was 149,994.3702093027 USDC, net P&L was −5.6297906973 USDC, fees were 0.1201761561 USDC and signed funding was +2.8943124588 USDC. The independent rational checks reconcile fees and funding to the leg ledgers and verify the retained reserves.

## Bounded public metadata check

The existing official-provider probe used Hyperliquid Mainnet public Info from `2026-12-30T05:43:07.323321Z` to `05:43:50.838810Z`. One `perpDexs` and two `meta` calls cost 60 weight. The 40 modeled frames ran under one coordination job with a two-second interval. Core ETH used a 2,500 hypothetical anchor and Constant Product. `xyz:AAOI` used a 30 hypothetical anchor and Concentrated Liquidity. The run and receipt inspection reused the captured sources. [Reproduction probe](../backend/tests/phase212_official_portfolio.py)

| Selection | Namespace generation | Metadata fingerprint |
| --- | --- | --- |
| Core ETH | `39c8f28006dd4860809295b4c16492a9` | `564800806eb4d374cf84c5e4d9ed9db580df6c8cc8e1be76b53bbf6f335d83c7` |
| `xyz:AAOI` | `81fc8fe8097b4491a37c2811ffc86d6e` | `ab70207386c4675dcbff4b10e0d842716cebae2b8ba66ad807ad4957d5bc66d6` |

The run produced 74 PAPER fills and 81 portfolio quote restrictions. The final comparable equity was `49980.132692593499999999`, net P&L was `−19.867307406500000001`, fees were `0.565004761`, and signed funding was `+0.0008473545`, all in the declared hypothetical quote unit. Both legs carried versioned supervisory witnesses. Qualified margin was unavailable. The committed receipt and offline result verification passed. The result fingerprint was `6294612f25d445a637061e631996536d9dc8e65301d8ec4002edb4b8e15f9094` and the canonical receipt body SHA-256 was `f6b8c7b145ea6c0d9dd311fcd8c814ba738367c400555d7aa3ec4d05edb5aaef`.

## Resource and recovery checks

Each measurement starts a fresh process and includes preview, admitted execution and the durable commit. Regression work ran concurrently on the same Cloud computer. The measured workload used quiet modeled inputs and produced zero fills. The fixed financial capture exercises nonzero modeled fees and funding. The worker accepts complete evidence up to 4 MiB and rejects oversize output before publishing a completed receipt. [Resource probe](../backend/tests/phase212_portfolio_resources.py)

| Markets | Shared frames | Leg frames | Orders | Response bytes | Preview s | Run and commit s | Peak RSS KiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 20 | 20 | 46 | 123,473 | 0.157 | 5.119 | 131,280 |
| 3 | 60 | 180 | 426 | 903,266 | 1.225 | 22.153 | 158,584 |
| 8 | 120 | 960 | 2,188 | 4,075,878 | 12.371 | 154.529 | 264,828 |

A separate process reopened a journal created on frozen PR #122. The candidate returned `COMPLETED` and the archived result in its original format. The result fingerprint was `94f0e3175bf8f759cf694f0e2d66cf6a576e1b5eaa906d5a9e4f3607af5bcde3` and the canonical body SHA-256 was `c76fee74d18c10d2295026ce526f3709355c024175170105970b5833b0b11215`. The candidate fixture covers restart and staged restore for newly witnessed receipts through the existing Phase 19 owner. [Worker and restore tests](../backend/tests/test_phase212_execution.py)

## Regression commands

Run the backend suite from `backend/` in each worktree with the pinned dependencies and the installed HyperAMM package metadata required by the recovery tests. Run the frontend checks from `frontend/` with Node 24.22.3 and the tracked npm lockfile.

```sh
PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -m pytest -n 3 --dist loadfile -q -rs --tb=short --junitxml=backend.xml
npm run typecheck
npm test
npm run build
```

The frozen backend run executed all 4,728 tests at `85e6c5a742656e8e60e6e78ee6de80a3b9082d88`. It finished with 4,723 passes, five failures, eight warnings, zero errors and zero skips in 2,043.97 seconds. A serial rerun of the five failures passed four cases in 13.64 seconds and reproduced the obsolete route assertion. The rerun emitted one TestClient deprecation warning.

| Frozen failure | Serial rerun |
| --- | --- |
| `test_phase192_intent_journal.py` owned worker shutdown | Passed |
| `test_phase172_worker.py` cancellation and shutdown | Passed |
| `test_phase173_isolation.py` cancellation and shutdown | Passed |
| `test_phase187d_authority_acceptance.py` seeded advisory failure | Passed |
| `test_phase210_generalized_preview.py` transport and recovery | Reproduced. The test expected an absent `/generalized/run` route. PR #122 registered the route, which gives HTTP 422 for an unbound draft. |

The corrected transport and recovery test checks the existing 422 validation, the 413 request-size limit for both generalized routes and the 403 recovery guard for a valid bound run. It asserts that rejected requests leave providers and research admission idle. The corrected test passed in 4.42 seconds.

The first candidate run at `2ad5ecaf6b0614485d7c5ee79949a56057a8a750` recorded 4,742 passes, two failures, eight warnings, zero errors and zero skips in 1,964.35 seconds. It reproduced the obsolete route assertion and the intermittent seeded advisory failure from the frozen run. The advisory test passed in isolation in 6.46 seconds.

The final candidate run at `fcf7e99d3ca9f52bbfe88e0206ae58a55fd2cfd8` used four pytest workers and included the corrected recovery test. All 4,744 tests passed with nine warnings, zero failures, zero errors and zero skips in 1,002.64 seconds. The warnings include the existing TestClient and Pydantic notices and the intentional malformed serialization fixture.

The frozen and final candidate frontend suites each passed 982 tests with zero failures, cancellations or skips. The runs took 68.57 and 101.90 seconds respectively. TypeScript and both production builds passed, and the build output directories matched byte for byte. The unit runner emitted the existing Zustand storage notice. Each build emitted 15 dependency directive notices and one chunk-size warning. The focused candidate authorization, margin, receipt, worker and restart tests passed 37 checks in 208.21 seconds with one TestClient deprecation warning.

## Browser acceptance

Candidate checks used Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1. Every completed run reported zero page errors. The generalized portfolio run returned 276,369 bytes and passed offline Research History inspection. [Generalized harness](../frontend/tests/browser-phase212.py)

| Workflow | Checks | Viewport checks | Axe scans and violations |
| --- | ---: | ---: | --- |
| Native portfolio | 22 | 5 | 0 scans |
| Scoped PAPER | 15 | 11 | 7 scans, 0 violations |
| Recovery | 11 | 5 | 1 scan, 0 violations |
| Generalized portfolio | 3 | 2 | 2 scans, 0 violations |

The native harness ran 60 engine invocations and exercised all six existing native stress scenarios. A scratch launcher remapped the loopback ports and used the previously accepted 360-second native response deadline. The scoped harness’s first two attempts encountered fixture-expiry and Playwright action timeouts under concurrent load. The passing run used a 600-second fixture generation lifetime, 60-second actions and 20-second expectation polling, with the original workflow assertions. The recovery run exercised live process restart, staged restore and emergency Kill. [Native harness](../frontend/tests/browser-phase176.py) · [Scoped harness](../frontend/tests/browser-phase2001.py) · [Recovery harness](../frontend/tests/browser-phase194.py)

## Handoff

`GeneralizedPortfolioPreview` and `GeneralizedPortfolioExecutionResult` carry the reviewed cohort, capital ownership, AMM settings, modeled grid, fills, ledger, per-market P&L, partition equity, exposures, reservations and receipt provenance. The witnessed execution adds independently checkable quote, margin and authority-driving recommendation material for future comparisons. Generalized event-time funding attribution, cross-asset stress execution, portfolio-level supervisory and advisory presentation, and durable comparison contracts remain Phase 21.3 and 21.4 work. Phase 21.5 can use those contracts once the comparison evidence is accepted.

## Phase 21.3 and 21.4 implementation acceptance

The implementation starts from GitHub `main` at `12db9a276a8cda320b939dabf956a3de81a7976c`, the merge of PR #123. PR #121 is `4c6d62b3f240be7411dde037ef12648eaf60f01e` and PR #122 is `85e6c5a742656e8e60e6e78ee6de80a3b9082d88`. The preceding sections describe the historical entry checkpoint. The scoped compatibility fixture now advances discovery expiry with its modeled UTC clock. The focused predecessor run passed 42 checks with two TestClient deprecation warnings. [Architecture](PHASE21_PORTFOLIO_AND_RISK_MODEL.md#generalized-portfolio-stress)

### Implementation verification

- Both arms use the coordinated PAPER owner, both AMMs and the hardened Phase 21.2 authorization and order-state witnesses. The comparison regenerates the stressed datasets using the retained configuration and source evidence, and checks pre-onset frame and ledger parity.
- The scenario tests exercised ten transformations through coordinated PAPER and offline verification. Downtime tests verify blocked matching, quote admission and cancellation confirmation, including release at actual recovery after a pending deadline.
- Ten focused numerical tests passed. Funding received 120, paid 100 and net 20. Mixed funding of 100 USDC and 0.04 ETH totaled 200 USDC with an explicit 2,500 quote per ETH valuation. Removing the valuation made the complete reporting total unavailable. Collateral revaluation of 100,000 USDC and 20 ETH changed reporting value from 150,000 to 140,000 while native ETH stayed 20. Independent fee and P&L arithmetic gives ending equity 101,200. Signed exposure of +60,000 and −40,000 gives gross 100,000 and arithmetic signed 20,000. Additional cases cover ledger tampering, positive and negative funding, pre-authorization settlement ordering, fees by role, deficits and negative equity. [Numerical tests](../backend/tests/test_phase213_financial_attribution.py)
- A single local or Redis-coordinated admission owns both arms. A valid baseline does not publish on an interrupted stressed arm. Retained records include both complete arm results and their replayable financial, risk, quote and recommendation evidence. [Worker and receipt tests](../backend/tests/test_phase2134_stress_execution.py)

### Compatibility reproduction

Use CPython 3.12.14, the existing Phase 20 dependency pins, and the following commands from `backend/`. For the original Phase 21.2 output, first run the original probe on PR #122. Its separate format and dependent digests are intentional. The hardened probe's `--check-frozen` comparison checks the earlier financial and execution fields.

```sh
export PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python tests/phase212_portfolio_compatibility.py --check-frozen /path/to/original-phase212.json > hardened-phase212.json
python tests/phase2134_portfolio_compatibility.py > phase2134-a.json
python tests/phase2134_portfolio_compatibility.py > phase2134-b.json
cmp phase2134-a.json phase2134-b.json
sha256sum phase2134-a.json
```

The two-arm fixture uses Core BTC, Core ETH and HIP-3 `xyz:BTC`, both AMMs, a 20-frame shared clock, 4-, 6- and 8-second funding intervals and isolated USDC and ETH partitions. It records positive and negative modeled rate changes, explicit ETH reporting devaluation, authorization witnesses, agent evidence and durable readback. Forked configuration or evidence submissions fail closed. [Fixture](../backend/tests/phase2134_portfolio_compatibility.py)

### Phase 21.5 handoff

The preview and comparison contracts provide canonical per-market configuration, allocations, every retained leg execution and both AMM choices, financial and risk projections, agent evidence and source provenance. The existing Research History result returns exportable comparison evidence in JSON. Venue margin and liquidation support still depends on the captured research model. Scoped inputs lack qualified standalone funding and quote adviser cohorts, and predictive SHADOW model probabilities are unavailable in this workflow. The next milestone owns the institutional terminal presentation.
