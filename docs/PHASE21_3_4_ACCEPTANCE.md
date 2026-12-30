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

### Reproduced financial evidence

Both independent Phase 21.3 and 21.4 captures are 856,451 bytes with SHA-256 `8e583eb3c07d08595f8be832b368cc172df982e085a2a5888f06a4016a501611`. The result fingerprint is `e1cbd03def7ebff67f75e0da679b9edafaa1839decf6ad8f69724172d1632513`. The 870,109-byte journal body verifies at `187fa4a2e76880787633a5d282e77b41beb6d339433c5231930eb14cf4ca776c`.

| Fixed-input metric in reporting USDC unless noted | Baseline | Stressed |
| --- | ---: | ---: |
| Ending equity | 149,994.3702093027 | 140,001.9715612742 |
| Net P&L at closing valuation | −5.6297906973 | +1.9715612742 |
| Realized trading P&L | 0 | 0 |
| Unrealized trading P&L | −8.403927 | −8.403927 |
| Event-time funding received | 2.8943124588 | 10.4956644303 |
| Event-time funding paid | 0 | 0 |
| Event-time maker fees | 0.1201761561 | 0.1201761561 |
| Event-time taker fees | 0 | 0 |
| Gross exposure | 1,210.165488 | 1,210.165488 |
| Arithmetic signed notional | −1,210.165488 | −1,210.165488 |
| Closing collateral valuation effect | 0 | −10,000 |
| Orders / fills | 165 / 1 | 165 / 1 |

The stress altered funding and the reporting rate while the modeled fills stayed equal. The stressed result retains 14 active-frame collateral valuation observations. The final implementation canonicalizes exact comparison decimals independently of trailing zeroes. A pre-fix journal readback rejected mathematically equal totals with different scales; the repaired candidate reproduces the same canonical receipt bytes independently.

| Compatibility check | Reproduced SHA-256 or embedded digest |
| --- | --- |
| Standard Generalized PAPER | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL and portfolio | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Native combined evidence | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |
| Historical Replay | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |
| Phase 20 scoped PAPER | `b3ab2e1a72d72ef4fedb6f397a7976b8e6923e72af6b70800e3504fc33cd4fc6` |
| Phase 21.0 and 21.1 foundation | `d23101d2419b8edfc66b0fea0f71dca7ccaab4b7f6c387e9bd5170f74cc2b968` |
| Original Phase 21.2 from PR #122 | `da745327417134f92b15d2e3c3b0812e805c9f60d7f5765148f29458b8dcc2c0` |
| Hardened Phase 21.2 with original financial comparison | `ebc7700082c375897d2bfd16c59d12e2b6f2517efcb08dd52e59426105ff48e3` |

The final candidate reopened a journal written by the original PR #122 checkout, preserving original result `94f0e3175bf8f759cf694f0e2d66cf6a576e1b5eaa906d5a9e4f3607af5bcde3` and canonical receipt body `c76fee74d18c10d2295026ce526f3709355c024175170105970b5833b0b11215`. The hardened receipt compatibility probe independently compared the original and witnessed financial contents.

### Public Info verification

The bounded Mainnet probe ran from `2026-12-30T07:46:39.913175Z` to `07:47:02.978298Z`. It made one public `perpDexs` and two public `meta` reads for 60 weight, all before scenario execution. It used one research job for 20 frames per arm at two-second spacing, with 20,000 hypothetical PAPER quote allocated from each independent 25,000-unit partition. Core ETH used Constant Product, a 2,500 anchor, and a four-second funding interval. `xyz:AAOI` used Concentrated Liquidity, a 30 anchor, and a six-second interval. Funding started at +0.0003 in both legs. From frame index 6, ETH received a +0.0009 rate shock and `xyz:AAOI` received −0.0009.

| Instrument | Metadata observed UTC | Namespace generation | Metadata SHA-256 |
| --- | --- | --- | --- |
| Core ETH | `07:46:40.812200Z` | `f638f7aa3fc04119b5dd97d1039204e4` | `72548f6df536bcccf6308f4bb1becafa79e1b7285a85534aeb37cd04262f8cc1` |
| `xyz:AAOI` | `07:46:41.771759Z` | `542565a12ab6425491247fa39c221d11` | `40b04fb6f86e5b28a40fe31e4ff9aa414edef898be977a736dbc4b05439a4743` |

| Modeled outcome | Baseline | Stressed |
| --- | ---: | ---: |
| Ending equity | 49,981.991553870999999999 | 49,982.462946713999999999 |
| Net P&L | −18.008446129000000001 | −17.537053286000000001 |
| Fees | 0.344826454 | 0.344234608 |
| Signed funding | −0.107529675 | +0.246011322 |
| Gross exposure | 164.27921 | 158.47801 |
| Orders / fills | 125 / 40 | 125 / 40 |
| Aggregate research risk | REDUCE | WARN |

Finances are expressed in the declared hypothetical quote unit. Both legs carried the full supervisory witness and discovery adviser evidence. Standalone Funding/Basis and Quote Economics and predictive SHADOW probabilities were unavailable or unsupported. Qualified margin and liquidation headroom were unavailable for both legs. Offline readback verified result `e5356da90e298f45a58b8ee832c02bb6ca638ec761ac71cca146c502d997d58f` and journal body `4a67e92b0e0b53eb7a7169c5a97904b5184d2511b16ebcd9493c25e414c24038`. [Bounded probe](../backend/tests/phase212_official_portfolio.py)

### Resource and recovery acceptance

The maximum combined frame probe ran 4 markets for 60 modeled frames per arm, with one admitted comparison and no further provider calls. It retained 1,016 orders, 4 fills and complete authorization and ledger evidence. The response was 2,310,013 bytes and the receipt was 2,324,047 bytes. The process peaked at 221,252 KiB RSS. Preview took 1.869 s, execution and durable commit took 76.858 s, and independent journal result verification took 9.146 s under concurrent regression work. A focused overflow case rejected a valid preview that required 486 combined leg frames. A separate cap fixture returned HTTP 413 and committed no truncated result. [Resource probe](../backend/tests/phase212_portfolio_resources.py)

```sh
# From backend/
PYTHONPATH=.:tests python tests/phase212_portfolio_resources.py 4 --frames 60 --stress
PYTHONPATH=.:tests python tests/phase212_official_portfolio.py --stress
```

The restart-and-restore test passed in a disposable process and through a verified staged backup. It checks altered arm identity, scenario, collateral rate, ledger funding, margin context, agent material and comparison data, together with the original response and journal bytes after process replacement. Recovery-disabled comparison returned verifiable evidence without a job receipt. Both local and Redis-backed tests confirmed one admission with no nested execution. Cancellation kept the worker occupied until the stressed arm finished.

### Backend regression

Run from `backend/` using the pinned dependencies.

```sh
PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -m pytest -n 4 --dist loadfile -q -rs --tb=short --junitxml=backend.xml
```

The first complete run on the final backend behavior recorded 4,781 passes, one failure, nine warnings, zero errors and zero skips in 909.79 s. The failure came from the existing preflight shutdown test's comparison of recyclable thread IDs after the workers joined. That test passed in isolation on frozen main and on the candidate. The correction tracks the same worker objects through shutdown and asserts that each has exited. All admission, cancellation and drain assertions remain in place. The executor shutdown implementation is unchanged. The warnings cover the existing TestClient and Pydantic notices, one scikit-learn deprecation and an intentional malformed serialization fixture.

The second complete backend run included the corrected test and passed **4,782 tests** in **536.90 s** with zero failures, errors or skips. It emitted the same nine warnings. The corrected shutdown assertion also passed independently in 4.18 s. The behavioral compatibility captures and consumer code remained on the verified revision.

### Frontend regression

The final frontend behavior revision `8cb7befd67ea7cfcb2fc184858f2092718263ca4` passed TypeScript and the production build. All 982 unit tests passed in 29.63 s with zero failures, cancellations or skips, and the existing Zustand storage notice. Vite took 11.25 s and emitted 15 dependency directive notices and one chunk-size notice. An initial sandbox run reported five loopback `listen EPERM` failures. The final run used approved loopback access.

### Browser verification

Chromium 156.0.8078.79 and Playwright 1.62.0 exercised the existing and new research workflows. Axe-core 4.10.3 found zero violations in the reported scans. Completed runs recorded zero page errors. The native harness performed 60 actual engine calls and reproduced the six legacy scenarios, navigation and authority checks. The stress harness verified explicit submission, a common prefix, correct handling of equivalent Decimal inputs, quote rejection alongside favorable discovery advice, agent availability, and receipt inspection without another research submission. [Desktop stress evidence](acceptance/phase2134/generalized-stress-1440.png) · [Mobile stress evidence](acceptance/phase2134/generalized-stress-390.png)

| Workflow | Checks | Viewports | Axe scans |
| --- | ---: | ---: | ---: |
| Native portfolio | 22 | 5 | 0 |
| Scoped PAPER | 15 | 11 | 7 |
| Generalized portfolio | 3 | 2 | 2 |
| Recovery | 11 | 5 | 1 |
| Generalized stress and agent evidence | 4 | 2 | 2 |

Initial browser attempts encountered Vite navigation or short startup and action deadlines under concurrent load. The native retry used isolated Vite state and the existing 360-second response deadline. Scoped and generalized retries used isolated Vite caches, 600-second fixture generation lifetimes, 60-second action waits and 20-second expectations. The stress harness captured the existing HTTP response before navigation and scoped its SHADOW assertion to the expanded evidence. Production timing was unaffected.

### Phase 21.5 handoff

The preview and comparison contracts provide canonical per-market configuration, allocations, every retained leg execution and both AMM choices, financial and risk projections, agent evidence and source provenance. The existing Research History result returns exportable comparison evidence in JSON. Venue margin and liquidation support still depends on the captured research model. Scoped inputs lack qualified standalone funding and quote adviser cohorts, and predictive SHADOW model probabilities are unavailable in this workflow. The next milestone owns the institutional terminal presentation.
