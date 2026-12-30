# Phase 21.0 and 21.1 portfolio and risk model

Phase 21 adds bounded, local preparation for hypothetical portfolios of Core and HIP-3 perpetuals. Each market carries its own assumptions, scope and financial evidence. A preview qualifies a configuration for inspection and future preparation. Its authority is `NONE` and its execution eligibility is false.

## Contracts and ownership

| Contract or behavior | Phase 17 native | Phase 21 generalized |
| --- | --- | --- |
| Configuration and fingerprint | `phase17-portfolio-research-v1`, native scenario and capital capture | `phase21-portfolio-research-v1`, canonical configuration with typed legs, partitions, assumptions and component fingerprints |
| Market identity | BTC, ETH and SOL, one to three markets | One to eight qualified Core or HIP-3 instrument identities on one network |
| Source | Native supported research profiles | Phase 20 retained namespace generation, metadata, scoped PAPER evidence and optional selected collateral resolution |
| Capital | One hypothetical quote-equity budget | Distinct pools, each with a native financial unit and separate reserve, allocations and encumbrances |
| Clock | Native scenario clock and temporal analysis of run observations | Explicit modeled scenario grid, funding boundaries and valuation observation schedule |
| API | `/preview`, `/run`, `/analyze`, `/stress` and `/terminal` under the portfolio prefix | `POST /api/v1/portfolio-research/generalized/preview` |
| Durable review | Existing Phase 19 native result and lifecycle verification | Standalone immutable configuration preview with offline validation. Execution receipt publication belongs to Phase 21.2. |

`generalized.py` owns the validated configuration and directed capital-to-PAPER assumptions. `generalized_preview.py` resolves the selected scopes and binds their existing PAPER compiler inputs. `capital.py` reuses the native exact allocation arithmetic with a canonical instrument cohort. `valuation.py` applies the existing financial-unit model to accounting and monetary exposure. Phase 17's temporal owner supplies the common modeled timestamp calculation. Phase 20's preflight qualifies both Constant Product and Concentrated Liquidity using their existing asset controls and precision normalization. [Phase 17 contracts](PHASE171A_CONTRACTS.md) · [Phase 20 PAPER architecture](PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md)

## Canonical instruments and source validity

A leg identifies `HYPERLIQUID:<network>:<instrument_type>:<dex>:<instrument_name>`. Core uses an empty DEX namespace. The bound source coin and provider-local universe index describe the selected metadata row. Neither position nor ticker serves as an execution identifier. The same ticker in two namespaces yields two independent market keys.

The client submits the identity, expected metadata fingerprint, expected namespace generation and operator assumptions. The server obtains metadata, listing/trading state, compatible linear payoff, lot/price precision and applicable financial evidence from existing owners. A Phase 20 `UNKNOWN` trading state captures the absence of an explicit halt or pause in that source. It establishes neither confirmed trading availability nor venue readiness. Explicit halts, pauses and delistings reject the preview. A partial inventory can support a separately qualified namespace. Aggregate retained-search generations cannot substitute for a selected namespace generation.

Each leg binds its actual metadata receipt time, generation creation and expiry, source digest, observed financial information, PAPER profile and compiled configuration. Provider context receipt and provider event times are absent for this selected evidence flow. A single portfolio evaluation time follows selected evidence acquisition. The first applicable leg deadline expires the entire preview. Preflight also rechecks all retained generation guards after asynchronous work. Retirement or eviction invalidates current preparation even before the timestamp deadline. Historical inspection can still verify the captured configuration. Independently captured market evidence does not establish exchange-atomic synchronization.

## Modeled clock and workload

The configured UTC start and interval produce frame timestamps `start + index × interval` for zero-based indexes. The interval is 1–60 seconds and the shared grid holds 2–120 frames per leg. A valuation stride selects the first, every stride-th and final frame. The initial capital report uses the first frame. Per-leg funding follows existing UTC epoch boundaries, begins after the initial frame, requires a full interval in the window and places each boundary on a modeled frame. These dates are independent of provider receipt, provider event and preview evaluation times.

`MODELED_ALIGNED` describes the declared hypothetical grid. Future observations still need their own completeness and comparability checks. Native temporal results retain `FINAL_ONLY`, `INCOMPARABLE` and `UNAVAILABLE` where appropriate. Missing observations have no interpolated substitutes. Synthetic alignment provides no historical correlation evidence.

| Generalized preparation limit | Bound |
| --- | --- |
| Instruments, allocations and partitions | Up to 8 each, with one allocation per selected instrument and at least one instrument per partition |
| Scenario frames | 120 per leg and 960 combined |
| Modeled quote levels | 24,000 level-frames, counting both sides of modeled depth and the strategy ladder |
| Declared retained observations | 480 frame points across legs |
| Selected scoped source evidence | 128,000 serialized bytes across legs |
| Serialized request and response | 65,536 and 192,000 bytes respectively |

These are local configuration and preflight bounds. Phase 21.2 and Phase 21.6 own multi-market runtime and scaling acceptance. Acquisition is limited to selected retained namespaces. The existing owners retain weighted deadlines, 429 backoff, 900 weight per rolling minute, three discovery workers, six admitted acquisitions, 48 waiters, 16 retained scoped generations and 12,288 retained records. Existing discovery pages remain capped at 100 rows. The separate observation owner retains its 13 selected instruments, three active acquisitions and 24 cache entries. Preparation uses the existing bounded preflight slot and does not enter the shared simulation execution slot.

## Partition capital and reservations

Every partition is a hypothetical budget with one network, DEX, capital-pool identity, declared unit, collateral treatment and margin mode. A resolved collateral declaration must match the token identifier from selected, qualified spot evidence. Matching symbols alone never establish unit compatibility. Separate pools remain separate when the DEX or margin policy differs, including when two DEXs use the same token. Portfolio accounting uses independently owned allocations even when observed metadata permits cross margin. Observed cross eligibility, strict isolation, `NO_CROSS`, unspecified isolation and unknown policy remain distinct. Private account abstraction and real shared capital are unverified.

| Financial unit | Evidence and compatibility |
| --- | --- |
| Instrument base | Bound to the canonical instrument. Quantities across different instruments have no common base total. |
| Provider mark or quote denomination | Only available financial source evidence can identify it. Mark denomination does not establish collateral or settlement. |
| PAPER quote | Existing same-network `HYPOTHETICAL_QUOTE`. Only the leg's allocation can seed it. |
| Collateral | Captured spot token identity for resolved collateral, explicit declared unit for hypothetical capital, or unresolved scope. A resolved token gives no account ownership evidence. |
| Settlement | Remains unavailable unless separately evidenced. Public collateral and the PAPER ledger establish no venue settlement convention. |
| Reporting | Explicit `RiskFinancialUnit`. Distinct units need a directional rate on the applicable modeled valuation timestamp. |

An allocation belongs to exactly one partition, with matching network, DEX and unit. An instrument receives one positive allocation and a capital-pool identifier is unique across the portfolio. Partition initial capital equals the sum of allocations plus unallocated reserve. Declared virtual AMM reserves are strategy inputs. They add no capital to the research ledger.

For PAPER preparation, a same-unit allocation is used directly. Otherwise an explicit hypothetical rate gives PAPER quote units per partition unit. Source-constrained legs bind the existing per-leg collateral valuation by reconciling `PAPER quote capital × collateral per PAPER quote = allocated collateral`. Their partition must resolve the matching collateral and use compatible isolation. A successful source-constrained check applies to one leg only.

Reservations are immutable calculations over an allocation. Pending quote and margin reservations and separately used capital reduce free allocated capital. Reservation capacity is bounded by allocated capital. Available headroom is the lesser of free allocated capital and capacity remaining after pending reservations. A release reduces the matching reservation in its own partition and unit. Each operation preserves:

```text
initial capital = unallocated reserve + allocated capital
allocated capital = free allocated capital + reserved quote + reserved margin + used capital
```

## Reporting and numerical precision

A directed assumption gives `reporting amount = native amount × reporting units per source unit`. The target unit and valuation time are exact matches. The valuation API supports fixed hypothetical rates, including explicitly declared stablecoin parity; no qualified directional source-price feed is available in these contracts. Holding collateral and identifying a token are insufficient to infer a reporting rate. Conversion affects reporting, with native balances and available reserve kept in the original partition.

A report returns one of `COMPLETE`, `PARTIAL`, `PARTITION_ONLY`, `INCOMPARABLE` or `UNAVAILABLE` and explicit per-partition reasons. Only a complete report has a complete total. A partial report retains a labeled subtotal and identifies missing valuations. A missing balance or conversion stays unavailable.

Capital declarations allow up to 18 fractional places and capital up to 1 trillion native units per partition. PAPER assumptions retain their existing narrower limits, including quote capital up to 100 million and up to 12 fractional places subject to the existing digit bound. Exact products and sums use the fixed high-precision Decimal context. Reports round the aggregate once, half to even, to the declared 0–18 places. Residual equals the exact total or valued subtotal minus its rounded display amount. Allocation and utilization ratios use the existing portfolio ratio convention. Nonpositive equity yields no gross-to-equity ratio. Signed monetary notionals retain their direction; an arithmetic signed sum across instruments carries no hedge conclusion.

- A Core pool of 100,000 USDC allocated 40,000 and 30,000 retains 30,000. A HIP-3 pool of 50,000 USDC allocated 35,000 retains 15,000. The three same-unit reporting totals are 150,000 initial, 105,000 allocated and 45,000 reserve. Reserve ownership stays with each pool.
- A separate 20 ETH pool valued at an explicit 2,500 USDC per ETH contributes 50,000 USDC to a reporting total of 150,000 alongside a 100,000 USDC pool. At 2,000 USDC per ETH the report is 140,000. Omitting the rate gives a valued subtotal of 100,000 and an unavailable complete total.
- Reserving 20,000 from 70,000 allocated leaves 50,000 free allocated, 20,000 reserved and 30,000 unallocated out of the original 100,000.

Pure accounting accepts additionally typed fixture inputs for cash, equity, P&L, fees, funding and exposure. The preview reports initial capital and allocation state; execution-phase metrics require actual accepted modeled observations.

## API, provenance and recovery

Preview is a bounded, no-store local POST. Shape and validation failures return fixed codes. Expired or mismatched selected scope returns a conflict, capacity returns a retryable status, and oversized evidence is rejected. A canceled request releases its waiting caller. The preflight owner retains its existing cancellation and capacity semantics. The local access boundary and read-only recovery prevent provider acquisition or preview preparation during recovery.

Captured previews contain the canonical declaration, source evidence, compiled PAPER input bindings and the derived accounting report. Offline model validation verifies those relationships and configuration fingerprints against captured inputs, using no provider calls. Verification rebuilds the deterministic binding with the captured compiler version. A future engine upgrade needs a compatible verifier for historical Phase 21 previews. These fingerprints bind consistency and do not authenticate the exchange. The same configuration and sources can be inspected after retirement. Current retained-source checks remain separate. Existing journal storage, backup, historical receipts, venue intent quarantine and Emergency Kill remain under Phase 19 owners. [Recovery runbook](PHASE19_RECOVERY_RUNBOOK.md)

## Phase 21.2 handoff

Consume the validated portfolio configuration, canonical leg identities and retained evidence, per-leg AMM policy and synthetic scenario, compiled PAPER input bindings, modeled clock, independent partition and allocation snapshots, reservation headroom, directional valuations and exposure ceilings. Revalidate the draft and complete selected cohort, policy and engine versions, source freshness and retained generations, partition source compatibility and current admission before entering the worker. Repeat the existing barrier at actual modeled execution start. Reject the whole request on substitution, retired evidence, incompatible clocks or incomplete capital mapping.

Use one admission to the existing shared simulation executor for the entire future portfolio job. The worker will need to own the common modeled clock, per-leg state and shared partition reservations within that job. Calling public single-market submission entry points from inside the portfolio job would try to acquire the same worker again. Publish a durable portfolio receipt only after execution and validation complete, through the existing research journal. Phase 21.2 owns coordination and dynamic risk. Phase 21.3 owns portfolio funding and stress. The remaining gates include broader Testnet qualification and separate signed venue acceptance. [Phase 20 limitations](PHASE20_MARKET_ACCEPTANCE.md)
