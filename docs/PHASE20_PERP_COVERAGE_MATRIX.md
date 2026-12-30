# Phase 20 perpetual market coverage

The public Info probe uses the production discovery, observation, capability and scoped PAPER owners. It reports Mainnet and Testnet independently and records the timestamp and source fingerprints of each qualification. The walkthrough on Mainnet covered every returned namespace. Testnet covered Core and the exact `KNETIQ` namespace to exercise the historical single-market rejection. Scope receipts are collected independently and may describe different upstream instants.

## Provider contracts

| Public Info operation | Documented shape and weight | Use in this verification |
| --- | --- | --- |
| `perpDexs` | Ordered array with Core `null` at position zero and builder DEX objects, 20 weight | Retain the position, qualify names and count conflicts and malformed entries. |
| `meta` | DEX-scoped `universe` with positional instruments and `marginTables`, 20 | Preserve qualified identities, exact size decimals, listing evidence, local positions and financial metadata. Missing `isDelisted` follows the provider's listing convention. Listed rows keep trading state `UNKNOWN` absent an explicit halt or pause. |
| `allPerpMetas` | The official example shows an outer array of per-DEX metadata/context pairs, 20 | Contract reviewed. Lazy scoped `meta` supplies the qualification and deadlines. |
| `metaAndAssetCtxs` | Namespace metadata followed by a positional context array, 20 | Check metadata and scope identity before resolving position. Anonymous rows under unchanged metadata lack independent identity evidence. Context records local receipt time. |
| `l2Book` | Coin, event time and bid/ask levels, 2 | Validate identity, decimals, side ordering, depth and event time. Current context and current book have independent clocks. |
| `spotMeta` | Spot pair universe and token index records, 20 | Resolve a selected collateral token independently of the margin policy and quote denomination. |
| `perpCategories` | Array of coin/category pairs, 20 | Two independent optional public reads. Taxonomy stays outside scenario classification and eligibility. |
| `perpDexStatus` and `perpDexLimits` | `totalNetDeposit` for the selected DEX, and `totalOiCap`, `oiSzCapPerPerp`, `maxTransferNtl` and `coinToOiCap` for a builder DEX, 20 each | Contracts reviewed. Capacity and deposits describe the DEX and its limits. Trading state, financial units and PAPER admission each use separate evidence. |

The public REST limit is 1,200 aggregate weight per IP per minute. HIP-3 identifiers use `100000 + perp_dex_index * 10000 + index_in_meta`. The report preserves both source indexes without producing venue order IDs. Perpetual prices have up to five significant figures, an integer exception and decimal limits tied to size precision. Size follows `szDecimals`. Margin table IDs below 50 identify single tiers at the corresponding leverage. Multi-tier maintenance deductions preserve continuity at thresholds. [Perpetual Info](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) · [General Info](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint) · [Spot Info](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/spot) · [Weights](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits) · [Asset IDs](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/asset-ids) · [Precision](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/tick-and-lot-size) · [Margin tiers](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/margin-tiers)

The separate taxonomy requests at 03:16:22–03:16:23 UTC on 2026-12-30 returned HTTP 200 on both networks. Mainnet returned 280 non-empty coin/category pairs out of 280. Testnet returned 83 such pairs out of 85, with two entries failing the non-empty string-pair check. That concrete Testnet response can be partially read as taxonomy. The previously reported unsupported response describes the earlier window. The two calls cost a documented 40 total weight outside the scoped probe runs.

## Official inventory and coverage denominators

| Network | Probe window on 2026-12-30 UTC | Inventory generation | Scope and completeness |
| --- | --- | --- | --- |
| Mainnet | 03:22:16.866319–03:22:32.766095 | `7b4f0a4d407f4bc588abec8e584458f9` | 11 returned and valid, 0 conflicting or malformed. All 11 independently attempted and qualified. Returned inventory and every namespace capture complete. |
| Testnet | 03:22:18.213722–03:22:29.734923 | `f8f553d2a0f147c6923d98017bf1d34b` | 301 returned, 300 valid, 0 conflicting, 1 malformed. Inventory total unknown. Core and `KNETIQ` both qualified with complete namespace metadata. The other 298 valid identities were outside the selected cohort. |

No attempted namespace was rejected or unavailable in either window. The matrix uses exact network-qualified canonical identities and keeps the provider-local index even for delisted rows. All 608 Mainnet records and all 214 selected Testnet records had qualified metadata. The returns reported 211 Mainnet and 55 Testnet delisted records. All 397 Mainnet and 159 selected Testnet listed records had unknown trading state. No row in the qualified captures had explicit halt, pause or unsupported payoff evidence. There were 606 Mainnet and 212 selected Testnet records outside the observation and PAPER sample. Testnet instrument counts for unvisited namespaces are unknown. [Normalized capture](acceptance/phase207/coverage.json)

| Metric and denominator scope | Mainnet during its window | Testnet during its window |
| --- | ---: | ---: |
| Qualified namespaces among returned valid identities | 11/11 (100%) | 2/300 (0.67%) |
| Qualified namespaces among attempted | 11/11 (100%) | 2/2 (100%) |
| Instruments discovered among known complete namespace totals | 608/608 (100%) across returned inventory | 214/214 (100%) in the two traversed scopes only |
| Listed metadata qualified among traversed listed rows | 397/397 (100%) | 159/159 (100%) |
| Basic PAPER candidates among traversed qualified records | 397/608 (65.30%) | 159/214 (74.30%) |
| Current observation among selected attempts | 2/2 (100%) | 2/2 (100%) |
| Current two-sided book among selected attempts | 2/2 (100%) | 1/2 (50%) |
| Admitted among explicit scenario admissions | 6/6 (100%) | 4/4 (100%) |
| Constant Product completion among worker runs for that curve | 3/3 (100%) | 1/2 (50%) |
| Concentrated Liquidity completion among worker runs for that curve | 3/3 (100%) | 1/2 (50%) |
| Both curves complete among instruments with paired hypothetical runs | 2/2 (100%) | 1/2 (50%) |
| Collateral resolved among selected financial checks | 2/2 (100%) | 2/2 (100%) |
| Margin source supported among selected financial checks | 1/2 (50%) | 0/2 (0%) |
| Source-constrained admission and completion among qualified attempts | 2/2 (100%) each | No qualified attempts |

The Mainnet totals describe the returned public inventory and its separately timed metadata captures. The Testnet inventory and instrument denominators for the full network are unknown. The two curve totals include the additional Mainnet source-constrained runs. Paired completion counts only the matched hypothetical scenarios without source-constrained risk. Candidate readiness describes metadata prerequisites. A future configuration or snapshot has its own qualification result.

| Network | Namespace | Provider index | Receipt UTC | Instruments | Listed | Delisted |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| Mainnet | Core | 0 | 03:22:17.806027 | 235 | 177 | 58 |
| Mainnet | `abcd` | 6 | 03:22:25.510758 | 1 | 0 | 1 |
| Mainnet | `cash` | 7 | 03:22:25.807062 | 17 | 0 | 17 |
| Mainnet | `flx` | 2 | 03:22:26.179575 | 16 | 0 | 16 |
| Mainnet | `hyna` | 4 | 03:22:26.547410 | 25 | 0 | 25 |
| Mainnet | `io` | 10 | 03:22:26.907482 | 40 | 33 | 7 |
| Mainnet | `km` | 5 | 03:22:27.253776 | 23 | 0 | 23 |
| Mainnet | `mkts` | 9 | 03:22:27.612840 | 24 | 0 | 24 |
| Mainnet | `para` | 8 | 03:22:27.947660 | 41 | 34 | 7 |
| Mainnet | `vntl` | 3 | 03:22:28.311554 | 15 | 0 | 15 |
| Mainnet | `xyz` | 1 | 03:22:28.612991 | 171 | 153 | 18 |
| Testnet | Core | 0 | 03:22:19.350753 | 213 | 158 | 55 |
| Testnet | `KNETIQ` | 13 | 03:22:28.282056 | 1 | 1 | 0 |

## Observed sample and scenario outcomes

| Network and coin | Index, size decimals | Mark, oracle and previous day | Hourly funding | Notional quote / open interest base | Selected book |
| --- | --- | --- | ---: | --- | --- |
| Mainnet `ETH` | 1, 4 | 1548.13, 1548.93, 1578.6 | 0.0000008607 | 480808426.5856896043 / 656908.7148000002 | 1548.1 × 6.42 bid, 1548.3 × 298.9568 ask |
| Mainnet `xyz:AAOI` | 113, 2 | 30.875, 30.875, 32.51 | 0.00000625 | 1246589.6705799997 / 62109.64 | 30.886 × 64.75 bid, 30.891 × 64.74 ask |
| Testnet `ETH` | 4, 4 | 1548.1, 1548.9, 1578.0 | 0.0000125 | 4728059.3939999817 / 656.0636 | 1548.0 × 19.2998 bid, 1548.4 × 19.3542 ask |
| Testnet `KNETIQ:kHYPE` | 0, 4 | 0.97, 1.0, 0.97 | 0.0 | 0.0 / 0.0 | `UNAVAILABLE` · `BOOK_SIDE_MISSING` |

All listed context fields had `CURRENT` quality at receipt. The capture retains independent clocks, field quality, midpoint, spread, spread basis points and source binding. These public prices are indicative. The genuine zero funding on `KNETIQ:kHYPE` remains current evidence. The missing book side left midpoint and spread unavailable.

The controlled rerun of the Phase 20.4–20.5 cohort used 40 frames, 20,000 hypothetical quote capital, 40,000 hypothetical top depth, minimum order notional 10, and 1/3 bps maker/taker fees. Both ETH cases used `CRYPTO`, anchor 2500, `HIGH_VOLATILITY` and funding 0.00015 per four synthetic seconds. `xyz:AAOI` used `EQUITY`, anchor 30, `FLASH_MOVE` with funding disabled. `KNETIQ:kHYPE` used `UNKNOWN`, anchor 1, `QUIET` with funding disabled. Every classification was operator-declared and every anchor and depth was synthetic. [Predecessor cohort](PHASE20_4_5_ACCEPTANCE.md#bounded-official-provider-verification) · [Assumptions, bindings and fingerprints](acceptance/phase207/coverage.json)

| Network and coin | Scenario admission | Constant Product | Concentrated Liquidity | Financial source and risk |
| --- | --- | --- | --- | --- |
| Mainnet `ETH` | Both `ADMITTED` | Completed | Completed | Resolved USDC. Documented USDT reference and USDC P&L. `RISK_MARGIN_MODE_UNSUPPORTED` blocked source-constrained preparation. |
| Mainnet `xyz:AAOI` | Both curves admitted under each of two risk configurations | Completed both | Completed both | Resolved USDC and qualified `NO_CROSS` single-tier source policy. Each source-constrained run completed with 40 `NORMAL` modeled frames at declared 2× leverage and valuation of one collateral unit per PAPER quote unit. |
| Testnet `ETH` | Both `ADMITTED` | Completed | Completed | Resolved USDC. `RISK_MARGIN_MODE_UNSUPPORTED` blocked source-constrained preparation. |
| Testnet `KNETIQ:kHYPE` | Both `ADMITTED` | `NO_EXECUTABLE_QUOTES` | `NO_EXECUTABLE_QUOTES` | Resolved USDC. `RISK_MARGIN_MODE_UNSUPPORTED` blocked source-constrained preparation. |

The two `KNETIQ:kHYPE` rejections occurred at simulation after successful preflight. Only the published configuration was submitted. Source-qualified margin for `xyz:AAOI` covers the modeled source-constrained scenarios and the stated valuation.

| Stage and reason | Mainnet | Testnet |
| --- | ---: | ---: |
| Inventory malformed entry | 0 | 1 |
| Namespace `NOT_ATTEMPTED` · `OUTSIDE_SELECTION` | 0 | 298 |
| Candidate `DELISTED` | 211 | 55 |
| Selected book `UNAVAILABLE` · `BOOK_SIDE_MISSING` | 0 | 1 |
| Financial `UNSUPPORTED` · `RISK_MARGIN_MODE_UNSUPPORTED` | 1 | 2 |
| Admission rejections | 0 | 0 |
| Simulation `REJECTED` · `NO_EXECUTABLE_QUOTES` | 0 | 2 |

The live cohorts recorded zero stale or provider-capacity failures. The fixed scoped compatibility capture produced one each of `CONFIGURATION_INVALID`, `FUNDING_MODEL_UNSUPPORTED`, `MARKET_DELISTED`, `CONFIGURATION_FINGERPRINT_MISMATCH` and `SCOPED_GENERATION_STALE`. Additional fixture coverage records `INVALID_DATA`, `METADATA_FINGERPRINT_MISMATCH`, `MARKET_HALTED`, `MARKET_PAUSED`, `UNSUPPORTED_INSTRUMENT_PAYOFF`, `PRICE_UNREPRESENTABLE`, `SIZE_UNREPRESENTABLE`, `ORDER_NOTIONAL_TOO_SMALL`, `RISK_CAPITAL_INSUFFICIENT`, `RISK_EXPOSURE_INVALID`, `RISK_UNIT_MISMATCH`, `PAPER_WORKER_BUSY` and provider rate or capacity failures. These fixture outcomes have their own selected inputs and stages. [Rejection and resource checks](PHASE20_MARKET_ACCEPTANCE.md#scope-retirement-resources-and-recovery)

## Resource measurements

| Network | Limits set before the run | Sends by endpoint | Charged and peak rolling weight | Completion |
| --- | --- | --- | ---: | --- |
| Mainnet | 115 s, 55 requests, 900 rolling and total weight, 48 namespaces, 2 market samples, 8 scenario attempts | `perpDexs` 1, `meta` 11, `spotMeta` 1, context 2, book 2 | 304 / 304 | 17 sends, 15.90 s, zero active or waiting leases after shutdown |
| Testnet | 45 s, 15 requests, 300 rolling and 280 total weight, 2 namespaces, 2 market samples, 8 scenario attempts | `perpDexs` 1, `meta` 2, `spotMeta` 1, context 2, book 2 | 124 / 124 | 8 sends, 11.52 s, zero active or waiting leases after shutdown |

Each selected observation was repeated without additional Info sends. A preliminary successful run with the same limits and cohorts recorded the same outcomes and provider usage. An earlier report-formatting error interrupted two setup runs after initial reads and produced incomplete session metrics. The final budgets above apply to the recorded probe windows. The separate fixture used eight requests and 124 weight. Two focused fixture limits stopped at two requests or 40 weight and preserved partial denominators. An explicit SIGTERM probe emitted `CANCELLED` after four fixture sends and 62 weight, with no active or waiting leases after drain. The official windows demonstrate bounded reads and cache reuse. Production soak remains open.

## Reproduce the probe

Use the supported backend interpreter from `backend/`. The ordinary unit test runner excludes the probe entry point. Explicit `--instrument` inputs carry operator-declared classifications and synthetic anchors. `--sample-size` and `--scenario-limit` are global to a run. `--all-namespaces` traverses returned page order up to the declared cap. `--market-rows` optionally writes incremental qualified record evidence. The main JSON includes denominators, normalized samples and fingerprints. A deadline or interrupt stops admission and drains bounded work before writing the summary.

```sh
python tests/phase207_market_coverage.py --network mainnet --all-namespaces --namespace-limit 48 \
  --instrument ETH=CRYPTO,2500 --instrument xyz:AAOI=EQUITY,30 --sample-size 2 --scenario-limit 8 \
  --source-risk --repeat-observations --request-limit 55 --weight-limit 900 --total-weight-limit 900 \
  --seconds 115 --output mainnet.json --market-rows mainnet.jsonl

python tests/phase207_market_coverage.py --network testnet --namespace CORE --namespace KNETIQ --namespace-limit 2 \
  --instrument ETH=CRYPTO,2500 --instrument KNETIQ:kHYPE=UNKNOWN,1 --sample-size 2 --scenario-limit 8 \
  --source-risk --repeat-observations --request-limit 15 --weight-limit 300 --total-weight-limit 280 \
  --seconds 45 --output testnet.json --market-rows testnet.jsonl

python tests/phase207_market_coverage.py --network fixture --scenario-limit 8 --source-risk \
  --repeat-observations --output fixture.json
```

These samples use one sequential namespace acquisition per probe and zero automatic retries. Each sampled observation can be repeated once through the existing warm cache. Fixture evidence is separate from official coverage. The report statuses are `PASS`, `REJECTED`, `UNSUPPORTED`, `UNAVAILABLE`, `STALE`, `NOT_ATTEMPTED` and `BLOCKED`. A missing denominator yields no percentage. The report applies only to the selected evidence window. [Probe](../backend/tests/phase207_market_coverage.py) · [Limit tests](../backend/tests/test_phase207_market_coverage.py)
