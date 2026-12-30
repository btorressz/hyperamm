# Phase 21.2 acceptance

## Frozen predecessor

Remote `main` and the frozen worktree resolve to `4c6d62b3f240be7411dde037ef12648eaf60f01e`. GitHub confirms that PRs #116–#121 merged into `main`.

| Predecessor | Merge | Execution integration |
| --- | --- | --- |
| #116 | `22bb51b` | Retained namespace selections and provider-local canonical instrument identity |
| #117 | `dc421ff` | Separate capabilities, observation clocks and qualified financial units |
| #118 | `b3ec445` | Scoped compilation, curves, local admission and offline source evidence |
| #119 | `9aaecc7` | Retained market search and explicit research handoff |
| #120 | `f92a473` | Bounded provider and fixed-input compatibility probes |
| #121 | `4c6d62b` | Canonical portfolio declaration, modeled clock, fixed allocations, directionally qualified native and reporting arithmetic |

The original Phase 17 service admits the native portfolio once and computes each captured market sequentially. Its accounting and exposure modules reconcile completed observations, and its result and terminal projections have their own versioned identities. The scoped Phase 20 path already verifies each selected scope across asynchronous preflight and at the start of local execution. The Phase 19 journal validates every completed result before durable publication and reads it offline from immutable bytes. Those owners provide the execution and recovery boundaries for this milestone.

The frozen backend command runs from `backend/` with CPython 3.12.14 and the published [Phase 20 dependency pins](acceptance/phase207/python-environment.txt).

```sh
PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -m pytest -n 4 --dist loadfile -q -rs --tb=short --junitxml=baseline-backend.xml
```

The full frozen suite passed **4,694 tests** in **761.80 seconds** with no failures, errors or skips. The nine warnings were four Starlette TestClient notices, three Pydantic advisory-test deprecations, one scikit-learn deprecation and one intentional malformed serialization fixture. This is the complete corrected PR #121 baseline.

## Financial compatibility

Frozen main and the integrated candidate reproduced all six inherited captures byte for byte in the same pinned environment.

| Capture | Cases | SHA-256 |
| --- | --- | --- |
| Standard Generalized PAPER | 38 pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL and portfolio | 39 datasets | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |
| Phase 20 scoped PAPER | 24 runs | `b3ab2e1a72d72ef4fedb6f397a7976b8e6923e72af6b70800e3504fc33cd4fc6` |
| Phase 21 portfolio foundation | Mixed Core and HIP-3 | `d23101d2419b8edfc66b0fea0f71dca7ccaab4b7f6c387e9bd5170f74cc2b968` |

The native combined evidence digest is `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad`. Reproduction uses the published worktree commands and the original native probe. [PAPER, Replay and scoped commands](PHASE20_MARKET_ACCEPTANCE.md#controlled-financial-compatibility) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Foundation](PHASE21_0_1_ACCEPTANCE.md#financial-compatibility)

The Phase 21.2 capture uses Core BTC, Core ETH and HIP-3 BTC, Constant Product and Concentrated Liquidity, 20 shared frames and separate declared USDC and ETH partitions. The Core allocations are 40,000 and 30,000 with a 30,000 reserve and a shared 5,000 reservation capacity. The HIP-3 leg has 14 ETH allocated plus 6 ETH reserve and a fixed mapping of 2,500 hypothetical PAPER quote per ETH. The exact final comparable totals use the same explicit valuation rate. Canonical reordering, forgery rejection, deadline enforcement, recorded receipt verification and offline journal reopen are checked by the capture. [Capture source](../backend/tests/phase212_portfolio_compatibility.py)

```sh
# From backend/
PYTHONPATH=.:tests python tests/phase212_portfolio_compatibility.py > capture-a.json
PYTHONPATH=.:tests python tests/phase212_portfolio_compatibility.py > capture-b.json
cmp capture-a.json capture-b.json
sha256sum capture-a.json
```

Both independent final captures are 316,766 bytes and have SHA-256 `da745327417134f92b15d2e3c3b0812e805c9f60d7f5765148f29458b8dcc2c0`. The deterministic result fingerprint is `94f0e3175bf8f759cf694f0e2d66cf6a576e1b5eaa906d5a9e4f3607af5bcde3`.

| Fixed market | Curve | Submitted orders | Fills | Net P&L in PAPER quote | Closing status |
| --- | --- | ---: | ---: | ---: | --- |
| Core BTC | Constant Product | 63 | 1 | −5.6297906973 | Completed |
| Core ETH | Concentrated Liquidity | 22 | 0 | 0 | Completed with restrictions |
| `xyz:BTC` | Concentrated Liquidity | 80 | 0 | 0 | Completed |

The Core partition blocked 57 ETH quote levels that had passed local controls. The capture checks those exact prices and sizes against the submitted orders. Final Core reservations were 4,974.569655 against 5,000 capacity. The independent HIP-3 partition held 1.331310752 ETH of remaining quote reservations. Exactly 30,000 USDC and 6 ETH of unallocated reserves stayed in their respective budgets.

The final comparable equity was 149,994.3702093027 USDC and the net P&L was −5.6297906973. Fees were 0.1201761561 and signed funding was +2.8943124588. The rational checks separately sum ledger fees and funding, reconcile remaining balances and compare gross 1,210.165488 with signed −1,210.165488. The modeled partial-fill worker and journal fixture additionally checks cancellation of partially filled orders, remaining reservation and position deltas, and nonzero fees and funding. [Numerical tests](../backend/tests/test_phase212_coordination.py) · [Worker and recovery tests](../backend/tests/test_phase212_execution.py)

## Bounded official-provider verification

The Mainnet public Info probe ran from `2026-12-30T05:10:12.384898Z` through `05:10:30.653748Z`. It selected Core ETH and `xyz:AAOI` from that run’s qualified retained namespace inventory. Qualification and preparation used one `perpDexs` read and two `meta` reads for 60 weight. The run and journal readback used the same captures with zero further Info calls. [Reproduction probe](../backend/tests/phase212_official_portfolio.py)

| Market | Namespace generation | Source fingerprint | Metadata fingerprint |
| --- | --- | --- | --- |
| Core ETH | `c1827d2cda404d5eae90290731ff796f` | `a64eaeb4eca3c144e55068fdfcc63c774cc2a39beb8b46358030279c4eb7cc86` | `48c93f388774a292ce33cab41d74ad7c6b1e54799bdc3454c4558e420f761ec1` |
| `xyz:AAOI` | `9dd7e1303a8a47c3a090853f92e09934` | `2b0b4e49a7ef16e4881b6f38f88f4cfb8d1946a1aec7ba3e8e7217641932b15e` | `c02be52ebcaf7372e2967c366f42516a390a2eac37c56d2562fd26c2a11364cc` |

The 40-frame, two-second scenario used an explicit synthetic ETH anchor of 2,500 and `xyz:AAOI` anchor of 30. Each leg received 20,000 hypothetical PAPER quote units from its own 25,000-unit partition. Each partition’s reservation capacity was 400 and the shared gross exposure ceiling was 350 in the same hypothetical reporting unit. Core ETH completed with Constant Product, 73 fills, net P&L −18.4275111865 and 40 portfolio-level restrictions. The `xyz:AAOI` Concentrated Liquidity leg completed with one fill, net P&L −1.43979622 and 41 portfolio gross restrictions. The Core restrictions came from 27 gross-ceiling decisions and 13 reservation-capacity decisions.

Combined equity and net P&L were 49,980.132692593499999999 and −19.867307406500000001 hypothetical quote units. Fees were 0.565004761, signed funding was +0.0008473545, and gross and signed exposure were both 147.58676 at the final mark. The verified preview, result and canonical receipt fingerprints were `9936e534e61346a25f6762709528c6b1db891f046bbaa2c4fff40a54648fe900`, `2a0466f3bc2e427bf100bd83a00b740d63fcda610f9a0d50efb3117d18763b04`, and `90d78c51b0ef74a8e031fb866fe49bd77d28f324309357ebaf3ae5347a1dfb58`. Market metadata came from official public sources. Prices, fills, capital and performance describe the modeled PAPER scenario.

```sh
# From backend/
PYTHONPATH=.:tests python tests/phase212_official_portfolio.py > official-portfolio.json
```

## Browser and frontend verification

| Chromium workflow | Checks | Coverage | Elapsed |
| --- | ---: | --- | ---: |
| Native portfolio | 22 groups | Five widths and 60 real engine calls | 236 s |
| Scoped PAPER | 15 groups | 11 layouts and seven axe scans | 66.59 s |
| Recovery | 11 checks | Five widths, 200% zoom and one axe scan | 53.03 s |
| Generalized portfolio | 3 groups | Explicit preview, one bound run and stored receipt readback across two widths and two axe scans | 26.36 s |

Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1 reported zero unexpected page errors or axe violations in the completed workflows. The final generalized live response was 238,103 bytes. The native stress check used an increased harness response deadline of 360 seconds and kept its existing scenario and assertions. Cloud test ports were remapped for the native and scoped harnesses. TypeScript, all 982 frontend unit tests and the production build passed. The unit runner reported the existing Zustand storage notice. Vite reported 15 dependency directive notices and one chunk-size warning. [Generalized browser probe](../frontend/tests/browser-phase212.py)


```sh
# From frontend/
npm run typecheck
npm test
npm run build
# From the repository root with the project Python, Chromium and axe-core
python frontend/tests/browser-phase176.py --python "$(command -v python)" --output phase212-native
python frontend/tests/browser-phase2001.py --python "$(command -v python)" --axe "$AXE" --output phase212-scoped
python frontend/tests/browser-phase194.py --axe "$AXE" --output phase212-recovery
python frontend/tests/browser-phase212.py --python "$(command -v python)" --axe "$AXE" --output phase212-generalized
```

## Execution resource measurements

Each row starts a fresh process, qualifies only retained fixture scopes, preflights its cohort and runs 120 shared frames through one worker. Run time includes the durable receipt commit and validation. Peak RSS includes the Python process, API, fixture and single worker. The measurements ran beside regression work on the same Cloud computer. Quiet modeled inputs produced resting orders and zero fills in these resource cases. Fill and funding behavior is covered by the compatibility and partial-fill cases. [Resource probe](../backend/tests/phase212_portfolio_resources.py)

| Markets | Leg frames | Orders | Response bytes | Preview s | Run and commit s | Peak RSS KiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 120 | 364 | 499,832 | 0.888 | 7.796 | 144,768 |
| 2 | 240 | 640 | 960,548 | 0.946 | 12.446 | 157,520 |
| 3 | 360 | 898 | 1,416,632 | 2.125 | 22.920 | 175,320 |
| 4 | 480 | 1,156 | 1,789,050 | 1.551 | 12.473 | 189,088 |
| 8 | 960 | 2,188 | 3,282,287 | 2.165 | 22.849 | 240,384 |

```sh
# From backend/
for markets in 1 2 3 4 8; do
  PYTHONPATH=.:tests python tests/phase212_portfolio_resources.py "$markets"
done
```

The request gate explicitly rejects potential submission counts above the retained order bound. Complete evidence above the response or ledger bound fails as a whole. Larger cohorts can require fewer quote levels or modeled frames. Existing provider weight, discovery admissions, selected observation bounds and preview limits retain their earlier values. One worker owns all market sessions, and Redis only coordinates admission and expiring result mirrors. [Bound tests](../backend/tests/test_phase212_execution.py)

## Scope and handoff

Phase 21.2 reports hypothetical financial outcomes for the selected assets and time grid. Missing, incomparable and sparse valuations remain visible in the result. Where margin sources support a research model, the result carries local modeled margin and liquidation headroom. The static source evidence and captured engine versions remain available for offline revision checks. Phase 21.3 can consume the same grid, per-market ledgers and partition balances for funding and stress. Phase 21.4 can consume local supervisory identities, risk states and recorded portfolio decisions within the existing agent boundaries. [Architecture and handoff](PHASE21_PORTFOLIO_AND_RISK_MODEL.md#phase-213-and-214-handoff)
