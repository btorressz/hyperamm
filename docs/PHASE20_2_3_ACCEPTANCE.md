# Phase 20.2 and 20.3 acceptance

Frozen remote `main` is `22bb51be4e51d477b8286ca7e23ef711b2028eda`, the merge of PR #116. The first-parent diff and final acceptance were reviewed before implementation. The predecessor's 4,473 backend tests, 972 frontend tests and four matched captures are historical results. [PR #116](https://github.com/btorressz/hyperamm/pull/116) · [Predecessor acceptance](PHASE20_0_1_ACCEPTANCE.md) · [Capability and observation contracts](PHASE20_CAPABILITY_AND_OBSERVATION_ARCHITECTURE.md)

## Controlled financial comparison

All four candidate files matched the frozen worktree byte for byte. The final backend candidate repeated the comparison with identical results. Both trees used the same CPython 3.12.14 environment and the published probes. The PAPER runs compared complete admission and result captures with fixed clocks. The native file includes the captured evidence and the published combined digest. The Replay captures retain the archive and result hashes for all 16 cases.

| Capture | Scope | Reproduced digest |
| --- | --- | --- |
| Standard Generalized PAPER | 38 comparison pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware Generalized PAPER | 18 comparison pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native PAPER and portfolio | 39 datasets and BTC, ETH and SOL evidence | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` (combined evidence) |
| Historical Replay | 16 cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

The initial sandboxed Replay processes stalled and were stopped. The same unchanged probe completed in both trees with the environment's approved local worker access. Its only warning was Starlette's TestClient/httpx deprecation. [PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Replay probe](../backend/tests/phase166a_parity.py)

## Deterministic resource measurements

| Workload | Measured outcome |
| --- | --- |
| Five concurrent scoped requests across four namespaces, including a duplicate Core selection | Three context sends, two requests shared one Core capture, and the fourth namespace received `CAPACITY`. Peak concurrent sends reached three. Including four metadata sends and one inventory send, the shared coordinator charged 160 weight across eight sends. Three captures were retained. A subsequent read reused one capture. |
| Twenty-four explicitly selected books in one namespace across a controlled owner-clock transition | Two context sends and 24 L2 sends. Including inventory and metadata, the coordinator charged 128 weight across 28 sends. The owner recorded 23 cache reuses, peak retention of 24, one eviction and zero retained captures or tasks after shutdown. At the 24-start boundary a new book was rate limited before another send. |

The deterministic probe reused the actual scoped discovery, summary owner and rolling budget with injected public responses. Context and L2 contend for the same summary worker, starts and cache limits. The production ceiling stays at 900 weight per rolling minute. The official provider charges 20 for `metaAndAssetCtxs` and 2 for `l2Book`. The measurement did not refresh the authoritative catalog or add subscriptions. [Summary owner](../backend/app/market_data/market_summaries.py) · [Shared coordinator](../backend/app/market_data/provider_budget.py) · [Official weights](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits)

The bounded transport fixture measured 24 summary starts across 12 context and 12 book operations, with 264 charged summary weight and 24 retained captures. The resource suite also exercised shared exhaustion, an HTTP 429 fixture response and cooldown, timeout, concurrent requests, a canceled coalesced waiter, disconnect, shutdown and recovery-disabled transport. The scoped discovery traversal exercised 71 namespaces and 4,615 distinct instruments with 72 scoped provider calls. It retained 16 namespace generations and 1,040 rows at completion. The separate retention fixture reached 12,288 rows, and the concurrency fixture recorded three simultaneous sends and six admitted acquisitions. [Scoped resource tests](../backend/tests/test_phase203_scoped_resources.py) · [Large discovery fixture](../backend/tests/test_phase20_scoped_discovery.py)

## Bounded official public observations

The candidate route exercised the retained scope and selected-market code with real official read-only Info responses. The first window ran on December 30, 2026 from 01:04:56 to 01:05:03 UTC. A second Mainnet window ran from 01:06:25 to 01:06:28 UTC. Mainnet used 14 sends and 244 weight across the two windows. Testnet used 10 sends and 164 weight in the first window. The cohort produced 24 HTTP 200 responses across 408 total charged weight and measured rolling peaks of 286 and 122. This includes inventory, per-DEX metadata, contexts, selected L2 and optional taxonomy and DEX metadata probes. The preliminary predecessor-wire probe was separate and used 16 sends and 266 weight.

| Network and instrument | Context receipt UTC | Qualified context | L2 |
| --- | --- | --- | --- |
| Mainnet Core `0G`, local index 210 | 01:04:57.450350 | Mark 0.067492, oracle 0.06755, hourly funding 0.0000125, day notional 254017.909156, OI 4053860.0 | Event 01:04:56.955 UTC. Current bid 0.067482 and ask 0.067624, midpoint 0.067553 and spread 0.000142. |
| Mainnet HIP-3 `xyz:AAOI`, local index 113 | 01:06:27.043722 | Mark 30.805, oracle 30.805, hourly funding -0.0001347251, day notional 1391270.2275999996, OI 61168.66 | Event 01:06:26.914 UTC. Current bid 30.822 and ask 30.834, midpoint 30.828 and spread 0.012. |
| Testnet Core `0G`, local index 189 | 01:05:00.927010 | Mark 0.067455, oracle 0.06755, hourly funding 0.0000125, day notional 1135.591941, OI 25458.0 | Event 01:04:59.600 UTC. Current bid 0.067433 and ask 0.067656, midpoint 0.0675445 and spread 0.000223. |
| Testnet HIP-3 `KNETIQ:kHYPE`, local index 0 | 01:05:02.082691 | Mark 0.97, oracle 1.0, genuine zero hourly funding, day notional and OI | Event 01:05:01.710 UTC. `BOOK_SIDE_MISSING`, with unavailable prices, sizes, midpoint and spread. |

Previous-day reference, relative movement and the 3,600-second funding interval also qualified on all four context receipts. The context operation supplied no event timestamp. L2 supplied separately validated provider-event and receipt clocks. Day notional and prices use provider quote units. OI and depth sizes use base units. Each market showed an unresolved collateral index. The sampled margins were `SOURCE_OBSERVED` on Testnet Core and Mainnet HIP-3, and `UNAVAILABLE` on the other two markets. Each selected instrument required an authoritative catalog and a scenario for PAPER admission. All four remained operationally restricted and lacked signed venue acceptance.

| Instrument | Namespace generation | Metadata fingerprint | Namespace source fingerprint |
| --- | --- | --- | --- |
| Mainnet Core `0G` | `2f4e72697e6248ff83cea6bdf4eb0d13` | `2750050eba0e2fcc2339462a0f0f55f9bbeebab4a5d548f6764a0b11202b1f9b` | `a64eaeb4eca3c144e55068fdfcc63c774cc2a39beb8b46358030279c4eb7cc86` |
| Mainnet `xyz:AAOI` | `b6ed9bfd84184a0eaad661d00660079d` | `2c523da666d4ac119b5f8b3b694f46a0db37fffc1e3acbce15a6ca41af4da1dd` | `2b0b4e49a7ef16e4881b6f38f88f4cfb8d1946a1aec7ba3e8e7217641932b15e` |
| Testnet Core `0G` | `27facbce81264eec8beed8e415e5f092` | `88b7203ab1bfcb974d16943ebe2444c1795a938bafa2aefb06716747029d8927` | `e5c2fd362178342353f8f87a025b4404ef7adea629235719bfb7d9a4428e7947` |
| Testnet `KNETIQ:kHYPE` | `1e46d7afe19247d2acb2ade9d7344120` | `3c4afe400e405e054e9a9fffa671cc8db62f207f59be5d0d004aaabfea0c1780` | `26cbbd6daef07c8184a9efbb2b260d339a9cc7b740de81e20813a22c94ecdeda` |

The candidate selected each instrument from a current metadata page. The first sampled Mainnet pages for `cash` and `flx` supplied no eligible selected row. The supplement queried one additional inventoried DEX. Testnet inventory was partial. These reads establish individual market availability at their receipts.

Mainnet `perpCategories` returned 280 shape-qualified entries and reported `stocks` for the selected `xyz:AAOI`. Testnet returned HTTP 200 with evidence rejected by the probe's taxonomy validator. `perpDexStatus` reported aggregate deposits and `perpDexLimits` reported open-interest caps in each sampled builder DEX. Neither endpoint establishes trading state. Optional provider reads remain outside the application observation request. The live check used public Info only. [Perpetual Info contracts](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) · [L2 contract](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint#l2-book-snapshot)

The collateral review confirmed that `spotMeta` supplies token index, token identity and canonical flags, while perpetual metadata supplies the collateral reference and margin tables. The official Core specification distinguishes oracle denomination from collateral and settlement. The sample kept scoped collateral unresolved and used no conversion. [Spot metadata](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/spot) · [Core contract specifications](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/contract-specifications)

## Local regression and browser verification

| Check | Executed result |
| --- | --- |
| Scoped API, legacy summary, lifecycle, resource and large-universe suites | 127 passed in 17.62 seconds in the final focused run, with zero failures, warnings or skips. An earlier targeted run passed 79 in 15.43 seconds. |
| Scoped resources, top-of-book, legacy advisory and native live regression | 182 passed in 35.36 seconds, including 46 focused book and scoped resource tests. Zero failures or skips, one existing Starlette TestClient/httpx warning. |
| Audit 4.0H-C provider and cancellation suite | 21 passed in 5.31 seconds with zero failures or skips and one existing Starlette TestClient/httpx warning. |
| Initial full backend | 4,523 passed, two failed, 16 teardown errors, seven warnings and zero skips in 853.74 seconds. The run collected the original scoped fixture before it called `SimulationExecutor.shutdown()` and the Audit H-C cancellation fixture before its acquisition call was updated. Those two fixture calls account for all failures and teardown errors. |
| Final full backend | 4,539 passed in 621.94 seconds on `f3ad68a63d29fcac26e9875d11f43a7a54af90bf`, with zero failures, errors or skips. Seven existing warnings covered three workers importing Starlette TestClient, three Pydantic instance-field deprecations and one deliberate malformed serialization fixture. The two failed cases from the initial run also passed a focused repeat in 3.11 seconds. |
| Frontend | Locked dependency install, typecheck and Vite production build passed. A restricted run hit five `EPERM` failures on loopback fixture binds. With approved loopback access, the final full suite passed 973 tests in 21.97 seconds with zero failures or skips. The runs reported the npm esbuild install-policy notice, Zustand storage unavailable in the test environment, 15 Vite `use client` notices and the chunk-size advisory. |
| Scoped discovery and observation Chromium | Five workflow groups, two viewports at 390 and 1,440 CSS pixels, two automated accessibility scans and zero page errors or violations. The harness recorded ten inventory GETs, ten market-page GETs and seven selected observation POSTs. The selected flow made no legacy catalog request. |
| Phase 18.7 Chromium | 14 workflow groups, 39 route/mode checks, 71 viewport measurements, 26 automated accessibility scans, actual 200% zoom and zero page errors or accessibility violations. The scans flagged seven contrast entries and two table entries for manual review. |
| Audit 4.0H-D Chromium | Seven workflows, five layouts, two automated accessibility scans, actual 200% zoom and zero page errors or accessibility violations. Legacy summaries stayed at or below 13 selected keys. |
| Phase 19.4 recovery Chromium | 11 workflows, five viewports, actual 200% zoom and one automated accessibility scan with zero violations or page errors. The recovered HTTP boundary rejected the selected observation POST with 403 while preserving the historical receipt and emergency Kill. |

The full backend used CPython 3.12.14, pytest 9.1.1 and `pytest -n 3 --dist loadfile -q -rs --tb=short` with a JUnit report. Frontend verification used Node 24.22.3 and npm 11.19.1.

Browser verification used Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1. The scoped workflow exercised independent unavailable fields, the selected book, preservation across pages, late response rejection, freshness and restart in Starter, Pro and Institutional modes. Preliminary runs identified a fixture-origin configuration issue, the scoped book's fingerprint binding and a restart assertion for pagination. The final run used the corrected configuration, parser and assertion. The three existing Chromium harnesses also passed a repeat on the final code. The fixture environment supplied public responses independently of the official reads. [Scoped Chromium harness](../frontend/tests/browser-phase2001.py) · [Phase 18.7 and H-D harness](../frontend/tests/browser-phase187.py) · [Recovery harness](../frontend/tests/browser-phase194.py) · [Phase 19 acceptance](PHASE19_ACCEPTANCE.md)

Phase 20.4 owns full PAPER profile expansion. Phase 20.5 owns asset-family presets. Phase 20.7 owns wider, repeatable provider coverage. [Roadmap](ROADMAP.md)
