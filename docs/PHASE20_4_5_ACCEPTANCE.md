# Phase 20.4 and 20.5 acceptance

Frozen remote `main` was `dc421ff3b3733c1968a9da10e44fdb410c3fd83a`. The review covered the actual first-parent changes and acceptance reports of PR #116 and #117, plus the Phase 18 profile, risk and receipt contracts. The predecessor reported 4,539 backend tests, 973 frontend tests and four matched financial captures at its own acceptance cutoff. [PR #116](https://github.com/btorressz/hyperamm/pull/116) · [PR #117](https://github.com/btorressz/hyperamm/pull/117) · [Predecessor acceptance](PHASE20_2_3_ACCEPTANCE.md)

## Controlled financial parity

Each candidate output matched its frozen-main counterpart byte for byte. Both worktrees used the same CPython 3.12.14 dependency environment and the published probes. The native probe captures all 39 datasets and deterministic BTC, ETH and SOL quote, risk, ledger and portfolio evidence. The Replay capture contains the 16 case identities and exact archive and result digests.

| Probe | Coverage | SHA-256 of identical capture |
| --- | --- | --- |
| Standard Generalized PAPER | 38 comparison pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 comparison pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native simulations and portfolio | 39 datasets | `13e56e2bccfb7290a5d919d6d45666c37fa1923bbb63a733af28cb828033f36f` |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

The native artifact includes the combined evidence hash `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad`. [PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Replay probe](../backend/tests/phase166a_parity.py)

## Selected research and numerical checks

| Fixture | Exercised behavior |
| --- | --- |
| Scoped Core and builder DEX | Server-owned identity and generation, both curves, policy preview and normal PAPER API. The 71-namespace and 4,200-record fixture runs each called only inventory and selected DEX metadata. Separate tests verified a legacy catalog capacity rejection and selected scope availability. |
| Explicit admission | Wrong network, namespace, generation, market and fingerprints. Expiry, eviction, changed or contradictory metadata, delisting, halt, pause and unsupported payoff. A submitted preview was invalidated after asynchronous preflight and again at local worker admission. |
| Numerical matrix | Both curves across Core crypto, HIP-3 crypto, equity-like, index, commodity, energy, FX, rates, other and unknown operator labels. Tests checked the actual authorized quotes, price and lot precision, positive size, ordering, accounting consistency, deterministic runs and fees and funding. |
| Infeasible assumptions | Sub-tick prices, coarse or integer lots, high minimum notional, insufficient capital, sparse synthetic depth, exposure limits and disabled or sign-invalid funding schedules. Signed funding fixtures checked the exact Decimal ledger payment for each modeled position and funding event. |
| Financial evidence | Selected collateral acquisition and reuse, source-constrained Core risk, explicitly hypothetical builder risk, unsupported builder-tier denomination and independent reference units. |
| Durable lifecycle | Successful scoped run committed through the existing journal. Receipt validation rejected edited scope evidence. The receipt remained available after the generation expired, provider owner closed, and backup and restore reopened the journal. Recovery review blocked new PAPER submission. |

[Scoped evidence tests](../backend/tests/test_phase204_scoped_evidence.py) · [PAPER API and recovery tests](../backend/tests/test_phase204_scoped_paper.py) · [Numerical tests](../backend/tests/test_phase2045_asset_presets.py)

## Local regression and browser verification

| Check | Executed result |
| --- | --- |
| Scoped evidence, resource and predecessor-owner suites | 99 passed in 12.30 seconds, with zero failures, errors, warnings or skips. |
| Scoped API and journal suite | 10 passed in 29.10 seconds, with zero failures, errors or skips, and one existing Starlette TestClient deprecation. The suite includes rejection at simulation start and the successful completion of an already-started run after retirement. |
| Scoped preset and numerical suite | 32 passed in 9.22 seconds, with zero failures, errors, warnings or skips. |
| Legacy Generalized and asset-aware PAPER focused regression | 98 passed in 22.57 seconds. |
| Full backend | 4,590 passed in 1,057.49 seconds, with zero failures, errors or skips and eight warnings. The warnings were three worker imports of the Starlette TestClient deprecation, three Pydantic instance-field deprecations, one scikit-learn deprecation and one deliberate malformed serialization fixture. Three scoped API cases added after collection passed in the final 10-case focused suite above. |
| Frontend | Locked dependency install, TypeScript typecheck and production build passed. The final unit suite passed 975 tests in 44.25 seconds, with zero failures, cancellations or skips. The runs reported a Zustand storage notice, 15 Vite React Query directive notices and a bundle-size advisory. |
| Phase 20 Chromium | 10 workflows passed, including scoped handoff by keyboard, both explicit PAPER runs with edited assumptions, invalid precision, missing collateral, stale generation, rapid reselection and restoration without a provider profile. Four viewport checks at 390 and 1,440 CSS pixels and four axe scans passed, with zero page errors, violations or manual findings. |
| Phase 18.7 Chromium | 14 workflows passed across Starter, Pro and Institutional, including all 13 navigation routes in each mode. The harness recorded 71 viewport measurements, 26 axe scans, actual 200% zoom, zero page errors and zero automated violations. Seven contrast entries and two table entries remain for manual accessibility review. |
| Audit H-D Chromium | Seven workflows passed with five viewport measurements, two axe scans, actual 200% zoom and zero page errors or automated violations. The request bound remained 13 selected keys. |
| Phase 19.4 Chromium | 11 recovery workflows passed, including offline receipt inspection, disabled selected-observation acquisition, and emergency Kill, across five widths and actual 200% zoom. One axe scan recorded zero violations, and the browser recorded zero page errors. |

Browser checks use Chromium 156.0.8078.79 and the existing Playwright and axe-core harnesses. The preliminary scoped browser runs exercised fixture repair for a slow startup, a journal under a private temporary path, a strict selector and a clock that had remained fixed after an expiry check. The final scoped workflow uses an advancing clock during admission.

The backend used CPython 3.12.14 and pytest 9.1.1 with `python -m pytest -n 3 --dist loadfile -q -rs --tb=short`. The frontend used Node 24.22.3 and npm 11.19.1.

Across its workflows, the scoped browser recorded 11 inventory GETs, 12 market-page GETs, nine selected observation POSTs, four scoped profiles, three preset requests, three policy previews, three explicit eligibility checks and two explicit simulations. It made zero legacy catalog requests. [Scoped browser harness](../frontend/tests/browser-phase2001.py) · [Recovery browser harness](../frontend/tests/browser-phase194.py)

## Bounded official provider verification

The environment recorded a Mainnet and Testnet public Info window from 01:56:04.484416 through 01:56:17.527966 UTC on December 30, 2026. The production transport and shared budget admitted two inventory calls, four selected namespace metadata calls, two collateral lookups, four selected contexts and four selected L2 calls. It recorded 248 total and peak rolling weight across 16 calls, with six discovery cache reuses and zero active or waiting leases at completion.

| Network and canonical coin | Metadata receipt UTC, local index and size decimals | Hypothetical input and run outcome |
| --- | --- | --- |
| Mainnet Core `ETH` | 01:56:05.664636, index 1, 4 decimals | CRYPTO, reference 2500, high volatility. Both curves completed. |
| Mainnet HIP-3 `xyz:AAOI` | 01:56:09.205320, index 113, 2 decimals | EQUITY, reference 30, flash move. Both curves completed. |
| Testnet Core `ETH` | 01:56:12.161933, index 4, 4 decimals | CRYPTO, reference 2500, high volatility. Both curves completed. |
| Testnet HIP-3 `KNETIQ:kHYPE` | 01:56:16.379513, index 0, 4 decimals | UNKNOWN, reference 1, quiet. Both passed preflight and returned `NO_EXECUTABLE_QUOTES` during simulation. The public book lacked a qualified second side. |

These samples used operator-declared classification, 20,000 hypothetical quote capital, 40,000 hypothetical quote units of initial top depth, and maker and taker fees of 1 and 3 bps. The ETH runs used a hypothetical funding rate of 0.00015 every four simulation seconds. Funding was disabled for the other two examples. Four spot token resolutions returned USDC. Mainnet Core ETH retained the documented USDT price-denomination and USDC P&L labels. Mainnet HIP-3 AAOI qualified the selected margin-source checks. The other three returned `RISK_MARGIN_MODE_UNSUPPORTED`. The runs used the declared hypothetical economics and no source-constrained risk setting.

| Sample | Metadata fingerprint | Scoped PAPER evidence fingerprint |
| --- | --- | --- |
| Mainnet ETH | `c93ef067d60025bb411bc3da6c32f44763050e441dd04bb479cd538f067bdf74` | `ce1e29d94d38c8f792b7bdb39fcdc2359961e1a78f7f5fae10714cb2a9fbdbd0` |
| Mainnet xyz:AAOI | `57ca29be5b860d7690bbd129852d53036cc01e5977efe2ef123c36259d843f01` | `f975d5128193dcc3a341fa8f34248b0e7e934d531ede8062e76835c524f1889b` |
| Testnet ETH | `e669cdbcfe5982ef891d4a9529c50853b0a53cf782db25cfa6b417dc43fd78c1` | `86e357ed922d9ce12bae7ecfb4bcfc2c43588712c2906fc4592f53c269fdd9f3` |
| Testnet KNETIQ:kHYPE | `4001f94760d72855f11fcf19b19c81f86fbb7fb0746032a4597be12f71fb5479` | `a81c7ddfd06bbbf3a7de5f7586e46264a1657fffa5c0e3546b8b0bc3bd9835e3` |

Two separate public `perpCategories` calls at 01:56:52 UTC returned 280 qualified Mainnet pairs, including `stocks` for `xyz:AAOI`, and an unsupported Testnet shape. Those calls carry an additional 40 documented default weight outside the runtime sample. Preset selection uses operator classification and does not request provider taxonomy. [Official perpetual Info](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) · [Official limits](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits)

A supplementary Mainnet `xyz:AAOI` run used the selected source-constrained margin model from 02:00:11.892128 to 02:00:21.858719 UTC. Three calls charged 60 weight for inventory, namespace metadata and spot metadata. Both curves completed using the reported single-tier `NO_CROSS` policy, 2× assumed leverage, synthetic reference 30 and an explicit hypothetical valuation of 1 resolved USDC per PAPER quote unit. Constant Product produced `85f6fbb1bbe27cccee0901cac43502e5bf83cd75503b6965058ff09b8967e0ff` and Concentrated Liquidity produced `f796bfdb589d339e500f835006ba5a48a4a6cc665b704ef450aec046dbe1f8a4`. An earlier setup check spent the same three calls and stopped at preset validation.

## Resource and authority boundaries

Defaults remain 900 provider weight per minute, three discovery workers, six pending acquisitions, 48 scoped waiters, and 16 generations containing up to 12,288 rows. Observations retain the 13-instrument batch limit, three parallel acquisitions, 24 cache entries and 24 starts per minute, with a six-second acquisition deadline. Explicit financial resolution shares discovery admission, spot response bounds and the existing rolling budget. PAPER still uses two preflight threads with capacity four, one simulation slot, at most 120 frames and trace points, and a 2 MB result transport bound. [Architecture](PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md) · [Scoped resource tests](../backend/tests/test_phase203_scoped_resources.py)

Results use single-market hypothetical accounting and unsigned local simulation. The public sample establishes behavior for four selected instruments at those receipts. One-sided public evidence remains inspectable, and synthetic scenarios support sparse two-sided liquidity. One-sided synthetic-quote execution, unsupported payoff or financial-unit semantics, and external calendars or conversions stay outside this phase. Phase 20.6 owns Explorer modernization. Phase 20.7 owns the wider coverage matrix.
