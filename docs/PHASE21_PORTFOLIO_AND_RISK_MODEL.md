# Phase 21 portfolio and risk model

Phase 21 prepares and runs bounded hypothetical portfolios of Core and HIP-3 perpetuals. Each market carries its own assumptions, scope and financial evidence. A preview qualifies the configuration for inspection and binds an explicit run request. Its authority is `NONE` and its execution eligibility is false.

## Contracts and ownership

| Contract or behavior | Phase 17 native | Phase 21 generalized |
| --- | --- | --- |
| Configuration and fingerprint | `phase17-portfolio-research-v1`, native scenario and capital capture | `phase21-portfolio-research-v1`, canonical configuration with typed legs, partitions, assumptions and component fingerprints |
| Market identity | BTC, ETH and SOL, one to three markets | One to eight qualified Core or HIP-3 instrument identities on one network |
| Source | Native supported research profiles | Phase 20 retained namespace generation, metadata, scoped PAPER evidence and optional selected collateral resolution |
| Capital | One hypothetical quote-equity budget | Distinct pools, each with a native financial unit and separate reserve, allocations and encumbrances |
| Clock | Native scenario clock and temporal analysis of run observations | Explicit modeled scenario grid, funding boundaries and valuation observation schedule |
| API | `/preview`, `/run`, `/analyze`, `/stress` and `/terminal` under the portfolio prefix | `/generalized/preview` prepares and `/generalized/run` explicitly starts coordinated research |
| Durable review | Existing Phase 19 native result and lifecycle verification | Immutable preview, coordinated evidence and a Phase 19 receipt validated offline |

`generalized.py` owns the validated configuration and directed capital-to-PAPER assumptions. `generalized_preview.py` resolves the selected scopes and binds their existing PAPER compiler inputs. `capital.py` reuses the native exact allocation arithmetic with a canonical instrument cohort. `valuation.py` applies the existing financial-unit model to accounting and monetary exposure. Phase 17's temporal owner supplies the common modeled timestamp calculation. Phase 20's preflight qualifies both Constant Product and Concentrated Liquidity using their existing asset controls and precision normalization. [Phase 17 contracts](PHASE171A_CONTRACTS.md) · [Phase 20 PAPER architecture](PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md)

## Canonical instruments and source validity

A leg identifies `HYPERLIQUID:<network>:<instrument_type>:<dex>:<instrument_name>`. Core uses an empty DEX namespace. The bound source coin and provider-local universe index describe the selected metadata row. Neither position nor ticker serves as an execution identifier. The same ticker in two namespaces yields two independent market keys.

The client submits the identity, expected metadata fingerprint, expected namespace generation and operator assumptions. The server obtains metadata, listing/trading state, compatible linear payoff, lot/price precision and applicable financial evidence from existing owners. A Phase 20 `UNKNOWN` trading state captures the absence of an explicit halt or pause in that source. It establishes neither confirmed trading availability nor venue readiness. Explicit halts, pauses and delistings reject the preview. A partial inventory can support a separately qualified namespace. Aggregate retained-search generations cannot substitute for a selected namespace generation.

Each leg binds its actual metadata receipt time, generation creation and expiry, source digest, observed financial information, PAPER profile and compiled configuration. Provider context receipt and provider event times are absent for this selected evidence flow. A single portfolio evaluation time follows selected evidence acquisition. The first applicable leg deadline expires the entire preview. Preflight also rechecks all retained generation guards after asynchronous work. Retirement or eviction invalidates current preparation even before the timestamp deadline. Historical inspection can still verify the captured configuration. Independently captured market evidence does not establish exchange-atomic synchronization.

## Modeled clock and workload

The configured UTC start and interval produce frame timestamps `start + index × interval` for zero-based indexes. The interval is 1–60 seconds and the shared grid holds 2–120 frames per leg. A valuation stride selects the first, every stride-th and final frame. The initial capital report uses the first frame. Per-leg funding follows existing UTC epoch boundaries, begins after the initial frame, requires a full interval in the window and places each boundary on a modeled frame. These dates are independent of provider receipt, provider event and preview evaluation times.

`MODELED_ALIGNED` describes the declared hypothetical grid. Results bind each market to every timestamp on that grid. Native temporal results retain `FINAL_ONLY`, `INCOMPARABLE` and `UNAVAILABLE` where appropriate. Missing observations have no interpolated substitutes. Synthetic alignment provides no historical correlation evidence.

| Generalized preparation limit | Bound |
| --- | --- |
| Instruments, allocations and partitions | Up to 8 each, with one allocation per selected instrument and at least one instrument per partition |
| Scenario frames | 120 per leg and 960 combined |
| Modeled quote levels | 24,000 level-frames, counting both sides of modeled depth and the strategy ladder |
| Declared retained observations | 480 frame points across legs |
| Selected scoped source evidence | 128,000 serialized bytes across legs |
| Serialized request and response | 65,536 and 192,000 bytes respectively |

These bounds apply to local configuration and preflight. Phase 21.2 adds separate runtime retention limits. Phase 21.6 owns broader scaling acceptance. Acquisition is limited to selected retained namespaces. The existing owners retain weighted deadlines, 429 backoff, 900 weight per rolling minute, three discovery workers, six admitted acquisitions, 48 waiters, 16 retained scoped generations and 12,288 retained records. Existing discovery pages remain capped at 100 rows. The separate observation owner retains its 13 selected instruments, three active acquisitions and 24 cache entries. Preparation uses the existing bounded preflight slot and does not enter the shared simulation execution slot.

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

A directed assumption gives `reporting amount = native amount × reporting units per source unit`. The target unit and valuation time are exact matches. The valuation API supports fixed hypothetical rates, including explicitly declared stablecoin parity; no qualified directional source-price feed is available in these contracts. Holding collateral and identifying a token are insufficient to infer a reporting rate. The schedule accepts up to eight directed conversion rows across source units and modeled timestamps. Complete mixed-unit evidence requires a rate for every foreign unit at the observation time. Sparse observations can leave the complete equity series and drawdown unavailable and restrict opening activity subject to required comparable exposure limits. Conversion affects reporting, with native balances and available reserve kept in the original partition.

A report returns one of `COMPLETE`, `PARTIAL`, `PARTITION_ONLY`, `INCOMPARABLE` or `UNAVAILABLE` and explicit per-partition reasons. Only a complete report has a complete total. A partial report retains a labeled subtotal and identifies missing valuations. A missing balance or conversion stays unavailable.

Capital declarations allow up to 18 fractional places and capital up to 1 trillion native units per partition. PAPER assumptions retain their existing narrower limits, including quote capital up to 100 million and up to 12 fractional places subject to the existing digit bound. Exact products and sums use the fixed high-precision Decimal context. Reports round the aggregate once, half to even, to the declared 0–18 places. Residual equals the exact total or valued subtotal minus its rounded display amount. Allocation and utilization ratios use the existing portfolio ratio convention. Nonpositive equity yields no gross-to-equity ratio. Signed monetary notionals retain their direction; an arithmetic signed sum across instruments carries no hedge conclusion.

- A Core pool of 100,000 USDC allocated 40,000 and 30,000 retains 30,000. A HIP-3 pool of 50,000 USDC allocated 35,000 retains 15,000. The three same-unit reporting totals are 150,000 initial, 105,000 allocated and 45,000 reserve. Reserve ownership stays with each pool.
- A separate 20 ETH pool valued at an explicit 2,500 USDC per ETH contributes 50,000 USDC to a reporting total of 150,000 alongside a 100,000 USDC pool. At 2,000 USDC per ETH the report is 140,000. Omitting the rate gives a valued subtotal of 100,000 and an unavailable complete total.
- Reserving 20,000 from 70,000 allocated leaves 50,000 free allocated, 20,000 reserved and 30,000 unallocated out of the original 100,000.

Pure accounting accepts additionally typed fixture inputs for cash, equity, P&L, fees, funding and exposure. The preview reports initial capital and allocation state; execution-phase metrics require actual accepted modeled observations.

## API, provenance and recovery

Preview is a bounded, no-store local POST. Shape and validation failures return fixed codes. Expired or mismatched selected scope returns a conflict, capacity returns a retryable status, and oversized evidence is rejected. A canceled request releases its waiting caller. The preflight owner retains its existing cancellation and capacity semantics. The local access boundary and read-only recovery prevent provider acquisition or preview preparation during recovery.

Captured previews contain the canonical declaration, source evidence, compiled PAPER input bindings and the derived accounting report. Offline model validation verifies those relationships and configuration fingerprints against captured inputs, using no provider calls. Verification rebuilds the deterministic binding with the captured compiler version. A future engine upgrade needs a compatible verifier for historical Phase 21 previews. These fingerprints bind consistency and do not authenticate the exchange. The same configuration and sources can be inspected after retirement. Current retained-source checks remain separate. Existing journal storage, backup, historical receipts, venue intent quarantine and Emergency Kill remain under Phase 19 owners. [Recovery runbook](PHASE19_RECOVERY_RUNBOOK.md)

## Coordinated execution

`POST /api/v1/portfolio-research/generalized/run` accepts `phase21-portfolio-execution-v1` with a generalized configuration, the expected preview binding and the reviewed evaluation time. The server resolves the same retained namespace generations, independently compiles and preflights every selected leg in one existing preflight slot, and compares the complete reconstructed preview binding. The worker checks the cohort after preflight, at admission and immediately before advancing the first modeled frame. Any missing, changed, retired or expired required source closes the run as a whole. After modeled start, the cohort uses captured source inputs and the existing synthetic frames through completion. Execution shares the nonqueued worker and its optional Redis lease with native PAPER, scoped PAPER, native portfolio, replay and optimization. [Admission](../backend/app/portfolio_research/execution.py) · [Worker](../backend/app/simulation/executor.py)

At each timestamp, the simulation engine advances every market through its market update, resting-order fills, funding, marking and local quote pipeline. The coordinator gathers the locally approved ladders and current encumbrances for the whole cohort before accepting a new quote level. It processes markets by canonical instrument key and prioritizes the lowest level index, with ASK preceding BID at a tie. A later market sees the earlier markets’ actual post-matching state and the current resting state of all remaining markets. Priority is deterministic and can affect how much of a shared reservation budget each market receives. [Coordinator](../backend/app/portfolio_research/generalized_execution.py)

The coordinator can remove locally approved levels. The same engine reapplies precision, minimum notional, capital and margin checks to the restricted ladder before issuing a new `FinalQuoteAuthorization`. `OrderManager` confirms cancellation before replacement, reevaluates actual encumbrances before each new submit and defers further submissions if an immediate fill invalidates the authorization. Each closing frame records the remaining orders, market and partition encumbrances, and the decisions that governed matching. Constant Product and Concentrated Liquidity use separate virtual reserves, strategy inputs, supervisors, local risk and accounting. [Simulation engine](../backend/app/simulation/engine.py)

The default matching policy uses existing baseline PAPER assumptions. The versioned run request can explicitly bind `MODELED_CROSSING` assumptions from the existing PAPER adapter. The captured scope and selected scenario continue to bind the independent leg compiler under either matching policy. Synthetic depth, fills and funding carry hypothetical provenance. [PAPER matching assumptions](../backend/app/execution/research.py)

## Runtime capital and limits

A leg’s spendable amount is the smaller of its declared allocation and its current qualified equity, floored at zero for authorization. Economic equity retains negative values. The partition equity is its initial capital plus the sum of the leg P&L in the partition unit. This includes the unallocated reserve once. Fees and funding already reflected in ledger equity are reported independently. Position notional, the remaining quote reservations and incremental modeled margin reduce available headroom as encumbrances.

For a hypothetical PAPER quote–to–partition mapping, a PAPER amount is divided by the declared quote units per partition unit. A source-constrained mapping multiplies by its declared collateral units per PAPER quote. Encumbrances round up to 18 partition decimals and leg net P&L rounds down to that precision. The ledger preserves the original PAPER amounts and the runtime capital evidence preserves the conversion residual numerators. Reporting conversions use the specified rate at the exact valuation timestamp. A missing scheduled rate leaves complete normalized equity, P&L or exposure unavailable according to the existing valuation statuses. [Runtime balances](../backend/app/portfolio_research/generalized_execution.py) · [Reporting valuation](../backend/app/portfolio_research/valuation.py)

| Declared limit | Runtime check |
| --- | --- |
| Allocation fraction | A leg’s declared allocation divided by the initial capital of its owning partition |
| Partition reservation capacity | Sum of remaining quote notional and incremental margin reservations in the partition |
| Capital utilization | Sum of position, quote and incremental margin encumbrances divided by combined spendable allocated capital in the owning partition |
| Leg gross exposure | Greater of absolute position notional and worst-case directional notional if existing and proposed orders on either side fill |
| Portfolio gross exposure | Sum of worst-case leg gross values in the declared comparable unit |
| Market concentration | Worst-case gross exposure of the market divided by the portfolio’s comparable spendable allocated capital |
| DEX concentration | Sum of worst-case leg gross exposures within the DEX divided by the portfolio’s comparable spendable allocated capital |

Pending replacements remain exposed until confirmation. For a matched slot, the projection uses the greater of the remaining and desired quantity, and the greater of their notionals. A partial fill updates the position and only releases the filled quantity’s pending reservation. A risk-increasing quote subject to a leg gross ceiling requires that leg’s scheduled valuation. A portfolio gross ceiling or a concentration limit requires comparable valuations for the whole cohort. An independently verified reducing quote can pass those tests when its entire side, including resting orders, stays within the current position. The quote must still satisfy the native capital and local risk checks. Signed notional and gross notional remain distinct reporting measures.

## Durable evidence and bounds

The result records every shared frame, per-leg statuses, scoped PAPER bindings, market results, final orders and fills, ledger, accounting snapshots, portfolio decisions and result fingerprint. Existing Phase 19 storage commits a completed receipt only after validation of the entire cohort. The receipt inspector rebuilds the captured inputs and reconciles orders, decisions, fills, fees, funding, and final balances without current metadata. Historical lookup and verified staged restore provide read-only evidence. [Receipt verification](../backend/app/recovery/receipts.py)

Execution permits up to 100 active orders, 1,000 retained submissions and 1,000 retained fills per leg, and up to 500 ledger entries per leg. Before preflight, twice the declared levels per side times frames per leg must fit the retained submission bound. The complete result has a 4 MiB response limit. The existing requests, cohort, clock and source limits still apply. The acceptance report gives measured execution at each supported cohort size. [Acceptance](PHASE21_2_ACCEPTANCE.md)

New executions include `phase212-authorization-witness-v1`. It retains exact authorized quote metadata in ordered columns, the pre-firewall quote economics, and references to a shared table of supervisory recommendations. The journal binds the witness version as a server-owned capture input. The verifier rebuilds references from captured scenario frames, replays accounting and quote reconciliation, and checks the quote, risk and supervisor digests against the retained material. It recalculates qualified final margin and, where the witness is present, the pre-firewall projected headroom. The earlier format retains its archived bytes and the verification scope supported by its available inputs. [Checkpoint](PHASE21_3_4_ACCEPTANCE.md)

## Phase 21.3 and 21.4 handoff

Phase 21.3 can consume the common timestamps, per-leg ledger and funding events, mark and position evidence and reconciled partition equity for controlled portfolio stress. Phase 21.4 can consume local supervisory fingerprints, existing engine metrics and bounded traces, local risk states, and the recorded portfolio coordination decisions. Where the selected research margin model supports them, per-leg market-risk results retain modeled margin and liquidation-headroom evidence. Source generation, compiler and engine bindings accompany each completed result and distinguish hypothetical evidence from source-qualified observations. [Acceptance](PHASE21_2_ACCEPTANCE.md)

## Generalized portfolio stress

`POST /api/v1/portfolio-research/generalized/stress` accepts `phase2134-portfolio-stress-v1`. Submit the reviewed generalized run configuration and preview binding together with a versioned shock. The Phase 17 baseline-and-stress orchestration pattern runs both arms sequentially on one shared research admission. The existing coordinated engine starts both with the same clock, independent allocations, AMMs, matching assumptions and retained source cohort. Source checks finish before the first modeled frame. Both executions retain the captured inputs for the whole job. The offline verifier regenerates both arm datasets, verifies the existing authorization, risk, cancellation and accounting evidence, compares their pre-shock frame and financial history, and recomputes the comparison. Each arm binds its datasets, execution and financial projection. The receipt binds both arms, the scenario, the result fingerprint and agent evidence. The Phase 19 journal handles atomic publication, restart and staged restore. [Implementation](../backend/app/portfolio_research/generalized_stress.py)

| Scenario | Hypothetical input and recovery |
| --- | --- |
| Correlated selloff, leader transmission and price gap | Explicit canonical instrument targets shift price levels, mark, oracle and synthetic references together. Leader transmission applies a signed coefficient and optional lag to each selected follower. The relationships are declared deterministic assumptions. |
| Funding stress | A signed rate adjustment applies during the declared window. Existing per-leg funding intervals and positions determine which modeled ledger events occur. |
| Oracle degradation and reference-session mismatch | Change the synthetic oracle or external synthetic reference prices while retaining the separate venue book and mark. The existing reference and risk pipeline evaluates the divergence. The session window is a declared research interval. |
| Liquidity shock | Reduce size, widen spreads or remove deeper book levels. Keep two-sided depth at the supported precision. Adjust colliding deeper prices away from the touch to valid ticks and reject an invalid transformed book. |
| DEX downtime | With `MODELED_CROSSING`, freeze transmission, matching and pending cancellation confirmation during the declared outage. Retain exposed orders and reserves. Synthetic valuation, reference observations and modeled funding continue. At the first available frame, due cancellations settle before resting matching. |
| Concentration stress | Choose the largest absolute comparable position notional just before onset, breaking ties by canonical instrument key. Require complete reporting valuations and a nonzero position. |
| Collateral devaluation | Multiply a partition's explicit reporting conversion within the window. The native balance, PAPER mapping, local margin model and quote coordination use their original financial assumptions. |

The shock window starts at a zero-based modeled frame after the first frame. Continuous shocks can step or decay linearly to baseline. Any matching and financial effects from the window carry through subsequent frames. Each comparison allows at most 480 combined modeled leg frames, 8,000 combined quote-level frame units and 480 combined declared trace points. The established per-leg order, fill and ledger bounds apply to each arm. A complete response is capped at 4 MiB. An oversized comparison fails before durable completion. [Scenario validation](../backend/app/portfolio_research/generalized_stress_scenarios.py)

### Financial and risk measurements

At funding settlement, the signed PAPER flow is `−signed base position × modeled mark × signed funding rate`. The event position includes resting fills already applied at the boundary. Ledger order distinguishes these from subsequent immediate fills. Funding received is the sum of positive flows, funding paid is the magnitude of negative flows, and net funding is received minus paid. Fee entries link to accepted fills and retain the fill's maker or taker role. A fill with unspecified liquidity inherits the existing taker fee classification.

The directed PAPER-to-partition mapping converts each event. Per-leg native equity reconciles to allocated capital plus realized and unrealized P&L minus fees plus signed funding, with the explicit accounting and partition conversion residuals. Unallocated reserves enter partition initial equity once. Reserved quotes and margin reduce available headroom. Event-time flow totals use explicit reporting valuations at each event timestamp. Closing values convert accumulated native amounts at the closing timestamp. Collateral valuation effects separately measure the effect of the shocked versus original conversion on the same native balance. The opening-to-closing valuation of initial capital is a second view of revaluation, so the two measures should be read independently. The active-window series retains these same-balance comparisons at each shocked frame, including frames with unavailable valuation. The per-event and individual closing components use half-even rounding at 18 partition decimals. The authoritative net partition P&L rounds toward negative infinity. The native reconciliation residual bridges those paths. A conversion residual numerator is expressed relative to the bound PAPER quote per partition unit, or 1 for an equivalent unit. Complete portfolio comparisons require compatible reporting evidence in both arms. [Financial projection](../backend/app/portfolio_research/generalized_stress_finance.py)

Gross exposure sums absolute comparable monetary notionals. Signed notional is their arithmetic net. Market, DEX and collateral concentration, deficits, negative equity and margin availability retain their evidence qualification. Modeled margin or liquidation headroom rely on the existing qualified market-risk result. Research assessments summarize the resulting evidence while the local firewall, portfolio constraints and final authorization govern quote eligibility.

### Agent evidence and Phase 21.5

The existing five authority-driving roles provide deduplicated recommendation material linked to each leg frame and final authorization. Verification checks the retained recommendation material and transformation. Independent reconstruction of underlying supervisory observations is outside this evidence boundary. Predictive adverse selection is the sixth supervisory role. Its retained SHADOW trace and evaluation are observational and appear only where available.

Market Eligibility, Funding/Basis and Quote Economics are informational advisers. The comparison uses the existing evidence contracts with the captured scope. Missing or unsupported advisor inputs appear alongside the underlying research. No current provider observations substitute for modeled frame evidence. [Agent projection](../backend/app/portfolio_research/generalized_stress_agents.py)

Phase 21.5 can consume the generalized preview, per-market AMM results, native and reporting capital, financial and cross-asset comparisons, margin and headroom, agent evidence and independently verifiable receipt JSON. The current Portfolio Research and Research History workflows expose compact views of these contracts.

## Phase 21.6 acceptance

Acceptance follows the real coordinated PAPER, stress and durable receipt paths. The independent tests reconcile booked P&L, fees and funding against fills and marks, and recompute native allocation, reservation, exposure and reporting measures from retained evidence. Institutional risk history uses recorded end-of-frame conditions. It shows unknown recovery when closing inputs are unavailable and preserves the separate closing server assessment. The final report records the tested configuration, compatibility digests and the Phase 22 handoff. [Acceptance](PHASE21_ACCEPTANCE.md)
