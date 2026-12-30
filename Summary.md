# HyperAMM — Project Summary

## Phase 21 portfolio research

Phase 21.5 adds structured institutional configuration, valuation-aware charts and retained-frame risk observations to Portfolio Research. Phase 21.6 verifies that workflow alongside the existing coordinator, per-leg ledgers, cross-asset valuations and durable receipts. [Institutional predecessor](docs/PHASE21_5_ACCEPTANCE.md) · [Independent acceptance](docs/PHASE21_ACCEPTANCE.md)

Generalized Portfolio Research compares actual coordinated PAPER runs under explicit hypothetical price, liquidity, funding, availability, reference and collateral assumptions. Each arm has an independent ledger and full quote authorization witnesses. The comparison separates event-time flows from closing collateral valuation and carries per-market supervisory and informational adviser evidence. [Architecture and limits](docs/PHASE21_PORTFOLIO_AND_RISK_MODEL.md#generalized-portfolio-stress)

Phase 21.2 runs bounded hypothetical portfolios of independently qualified Core and HIP-3 perpetuals. Both existing AMMs advance on the same modeled grid within one shared research-worker job. The portfolio constrains candidate orders before matching, reconciles capital in each dedicated partition and retains a versioned receipt for offline review. Comparable totals depend on explicit financial-unit evidence. [Architecture](docs/PHASE21_PORTFOLIO_AND_RISK_MODEL.md) · [Acceptance](docs/PHASE21_2_ACCEPTANCE.md)

The Phase 21.3 and 21.4 entry checkpoint makes the authorization, margin and cancellation evidence in new coordinated receipts independently checkable. The original receipt format remains available for historical inspection. [Checkpoint](docs/PHASE21_3_4_ACCEPTANCE.md)

Phase 20.0 and 20.1 add read-only namespace inventory and on-demand Core and HIP-3 metadata pages. Market Explorer distinguishes page coverage from full inventory and namespace coverage. Legacy summaries, Generalized PAPER and advisory evidence bind to the authoritative research catalog. [Architecture](docs/PHASE20_MARKET_UNIVERSE_ARCHITECTURE.md) · [Acceptance](docs/PHASE20_0_1_ACCEPTANCE.md)

Phase 20.2 and 20.3 add generation-bound capability decisions and selected public context and book evidence in the existing Explorer. PAPER, operational and signed venue decisions have independent evidence requirements. [Capability and observation architecture](docs/PHASE20_CAPABILITY_AND_OBSERVATION_ARCHITECTURE.md)

Phase 20.4 and 20.5 extend Generalized PAPER to qualified Core and HIP-3 selections beyond the legacy catalog. Both AMM models use the same quote compiler, worker, risk and accounting. Versioned asset-family presets provide editable hypothetical assumptions under an operator-declared classification. The existing research journal retains the accepted scope and scenario for offline review. [Scoped PAPER architecture](docs/PHASE20_GENERALIZED_PAPER_ARCHITECTURE.md) · [Acceptance](docs/PHASE20_4_5_ACCEPTANCE.md)

Phase 20.6 integrates retained-inventory search, namespace-wide metadata filtering, bounded page observations and selected-market evidence into Market Explorer. Starter, Pro and Institutional share one selection and the existing PAPER entry point. [Explorer acceptance](docs/PHASE20_6_EXPLORER_ACCEPTANCE.md)

Phase 20.7 independently verifies the Phase 20 lifecycle and publishes reproducible, bounded provider coverage. The matrix distinguishes inventory qualification, current observations, hypothetical admission and completion, and separately supported financial evidence. [Market coverage](docs/PHASE20_PERP_COVERAGE_MATRIX.md) · [Final acceptance and Phase 21 handoff](docs/PHASE20_MARKET_ACCEPTANCE.md)

Phase 19.4 merged in PR #114. It adds coordinated local backup, verified staged restore and same-schema upgrade rehearsal. Settings reports each storage domain and the last validated backup. Phase 19.5 merged in PR #115 and exercises the full local recovery workflow, including read-only review and venue quarantine. [Phase 19 acceptance](docs/PHASE19_ACCEPTANCE.md) · [Operator runbook](docs/PHASE19_RECOVERY_RUNBOOK.md)

> **Phase 19.3 · merged in PR #113.** Replay can show whether a local historical dataset has a verified manifest or passed legacy validation. The optional manifest upgrade preserves original bodies and source fingerprints. Restored research results keep their own verified receipts. [Acceptance](docs/PHASE19_3_ACCEPTANCE.md)

> **Phase 19.2 · merged in PR #112.** A separate local venue journal preserves order and cancellation uncertainty across restart. Unsigned account inventory checks quarantine unrecognized orders. The local risk API exposes recovery status. Signed TESTNET remains blocked. [Acceptance](docs/PHASE19_2_ACCEPTANCE.md)

> **Phase 19.1 · merged in PR #111.** Local PAPER, comparisons, Replay and native portfolio results can survive a backend restart when the operator configures private Linux storage. Open **Restore previous research** in Simulation or Portfolio to inspect verified evidence. Historical results grant no permissions. [Configuration, tests and limits](docs/PHASE19_1_ACCEPTANCE.md)
  
> Adaptive virtual AMM, market-making, risk, simulation, accounting, and operator-terminal research system for Hyperliquid.

---

## Current project status — Phase 18 and Audit 4.0H-A–D (November 24, 2026)

**HyperAMM has merged Phase 18.7F and Audit 4.0H-A through H-D (PRs #106–#109).** Phase 18.7F passed bounded **single-operator, loopback DEMO/PAPER research** acceptance, not unrestricted signed venue execution or production readiness. Independent [Audit 4.0](AUDIT_REPORT_4.0.md) found 11 issues (two HIGH, eight MEDIUM, one LOW); all 11 received targeted remediation in H-A–D, with **local/fixture acceptance** documented in the individual reports. The original audit remains a historical finding record. [Phase 18.7F acceptance](docs/PHASE18_7_FINAL_ACCEPTANCE.md) · [Release runbook](docs/PHASE18_RELEASE_RUNBOOK.md)

| Scope | Merged implementation | Acceptance boundary |
| --- | --- | --- |
| Phases 1–12 | Two virtual AMM models, CLOB quote compilation, inventory/volatility/perpetual adaptation, RiskFirewall, FinalQuoteAuthorization, six supervisory agents, accounting, strategy simulation and original 12-page operator terminal | Historical local/fixture acceptance; not verified live execution or financial returns |
| Phases 13–14.6 | Refined operator UX, Research Vault and independent native BTC/ETH/SOL PAPER selection | Research selection never grants operational venue authority |
| Phases 15.1–15.5B | Independent official public SDK REST/WebSocket BTC/ETH/SOL observation, stream freshness and provider health | Read-only; sustained provider, browser and operating-system acceptance remains separate |
| Phases 16.1–16.6 | Admitted historical evidence vault, bounded Replay, modeled crossing/slippage/latency/partial fills and research comparisons | Hypothetical execution and unverified historical data licenses, not actual exchange fill proof |
| Phase 17 | BTC/ETH/SOL shared-capital **PAPER portfolio research**, subset accounting and stress | No simultaneous live multi-market portfolio execution or durable financial restart recovery; [17.6 acceptance](docs/PHASE176_FINAL_ACCEPTANCE.md) |
| Phases 18.0–18.7F | Qualified Core/HIP-3 perpetual discovery, public marks/funding and volume/OI summaries, Generalized and asset-aware single-market PAPER, collateral/risk research, three observational advisories, Market Explorer and Starter/Pro/Institutional (13 routes) | Discovery and read-only observations do not expand signed operational markets. Native portfolio remains BTC/ETH/SOL. |
| Audit 4.0H-A–D | Focused remediation for A4-001 through A4-011 | Locally accepted per H-A/H-B/H-C/H-D reports, without actual signed TESTNET or production certification |

### Phase 18 markets, live public observations and PAPER truth

Market Explorer uses qualified network/DEX/market identity to discover Core and HIP-3 perpetual metadata and obtain **official read-only Hyperliquid Info** marks, hourly funding, previous-day references, reported notional volume and base-unit open interest. These are **local receipt-time snapshots**, with explicit source/age, availability, expiry and provider quote-unit limitations; they are not executable quotes or verified universal USD denominations. A **November 23, 2026 point-in-time** Audit 4.0 Mainnet sample returned **570 records, 354 listed perpetuals and 11 namespaces (Core plus 10 named DEXs)**. The audit verified examples Core BTC, ETH, SOL, DOGE and HIP-3 `xyz:GOLD`, `xyz:XYZ100`, `xyz:AAOI` and `io:AAPL`. These are not continuously verified live counts or a promise of pricing availability for all 354 instruments.

Generalized and asset-aware **single-market PAPER** research uses exchange **metadata** to validate selected instrument identity, precision, risk and feasibility while its scenario prices and fills are **explicitly synthetic**. This is not automatic real-price execution. The three additional Phase 18 advisory agents—Market Eligibility, Funding/Basis and Quote Economics—are **observational/read-only**, separate from the six supervisory agents. Native live observation and the Phase 17 shared-capital portfolio remain scoped to BTC/ETH/SOL. The observed full Testnet discovery inventory exceeded the retained **64-namespace guard**, so a partial catalog cannot be called complete.

### Audit 4.0 remediation crosswalk

| Milestone | Finding IDs | Verified local changes |
| --- | --- | --- |
| [H-A · PR #106](https://github.com/btorressz/hyperamm/pull/106) | A4-005, A4-007, A4-010 | Bounded off-loop PAPER preflight; completed results retained as historical evidence after catalog expiry; stale terminal Markets/Risk labeling and fresh-only Start/Resume with independent emergency Kill. [Report](docs/AUDIT4_HA_ACCEPTANCE.md) |
| [H-B · PR #107](https://github.com/btorressz/hyperamm/pull/107) | A4-001, A4-002, A4-011 | Fail-closed TESTNET provenance checks, quarantine of unexplained account orders and private SDK cleanup. **Unsigned fixtures only; signed TESTNET remains blocked.** [Report](docs/AUDIT4_HB_ACCEPTANCE.md) |
| [H-C · PR #108](https://github.com/btorressz/hyperamm/pull/108) | A4-003, A4-004, A4-008 | Per-market native observation recovery, shared weighted public Hyperliquid REST admission, bounded operational callback ingress. Default **900 weight/rolling minute** process ceiling below provider's documented 1,200 weight/IP/minute; unrelated IP traffic is outside this control. [Report](docs/AUDIT4_HC_ACCEPTANCE.md) |
| [H-D · PR #109](https://github.com/btorressz/hyperamm/pull/109) | A4-006, A4-009 | Shared validated hourly funding range (inclusive ±0.005), quote/collateral compatibility gates and correct Funding/Basis confidence; selected Explorer Details now shows qualified mark and hourly funding even when the market is filtered or off-page. [Report](docs/AUDIT4_HD_ACCEPTANCE.md) |

### Latest reported acceptance and remaining gates

The merged **[H-D acceptance report](docs/AUDIT4_HD_ACCEPTANCE.md)** records **4,122 backend tests and 952 frontend tests passed**, plus Chromium acceptance across Phase 18.7, selected Details, advisory, native and H-A flows. All 38 controlled standard and 18 controlled asset-aware PAPER comparison pairs remained byte-identical, and the published combined native BTC/ETH/SOL portfolio digest reproduced. **Those are PR #109's reported test results, not tests executed for this documentation-only update.** The original two PR #100 aggregate SHA attestations remain separately unreproduced.

The authoritative operational chain remains operational market evidence → AMM/strategy → six supervisory agents → RiskFirewall → FinalQuoteAuthorization → PAPER/guarded optional TESTNET. Phase 18 read-only public prices, advisories and research cannot sign or grant execution authority. Source hardening intentionally leaves **signed TESTNET blocked**, pending genuine qualified TESTNET operational data, durable order ownership and separately authorized real venue submission/cancel/fill reconciliation. **No mainnet execution or remote multi-user production service is supported.**

Additional open acceptance includes a sustained official-provider soak under the shared weight budget; native macOS/Windows/mobile, independent Firefox/WebKit and manual VoiceOver/NVDA testing; durable restart recovery; historical-data authenticity/licensing; and select environment/dependency/deployment gates. A signed Testnet acceptance milestone would require separately authorized credentials and explicit operator permission, never default CI.

**Source truth:** Native-recorded labels, local receipt times, hashes and user assertions do not prove continuously authenticated market history, data licenses, actual venue fills or financial returns. See [README](README.md), [CODEBASE](CODEBASE.md), [roadmap](docs/ROADMAP.md), [changelog](CHANGELOG.md) and [Audit 4.0](AUDIT_REPORT_4.0.md). The detailed Phase 1–16 material below is preserved as dated engineering history; its then-current statuses and future roadmap bullets are superseded by this section.

## 🚀 Overview

HyperAMM is a research-focused market-making infrastructure project built with:

- **Python 3.12**
- **FastAPI**
- **React**
- **TypeScript**
- **Hyperliquid Python SDK**

The project explores how AMM-style liquidity models can be adapted to operate over Hyperliquid's central-limit-order-book structure.

Rather than deploying a traditional on-chain AMM directly, HyperAMM internally models liquidity using AMM mathematics and then compiles that desired liquidity into executable CLOB bid/ask levels.

The initial twelve foundation phases introduced the capabilities below. Phases 13–18 subsequently expanded the platform with historical Replay, native portfolio research, Core/HIP-3 discovery, public price observations and asset-aware PAPER:

- virtual constant-product AMM modeling
- concentrated liquidity
- inventory-aware quoting
- volatility adaptation
- order-book imbalance adaptation
- perpetual-market context
- multi-source reference-price validation
- deterministic institutional risk controls
- supervisory trading agents
- strategy simulation and optimization
- deterministic vault/accounting
- a full React trading and liquidity terminal

The system remains intentionally focused on:

**Bounded DEMO/PAPER research; optional TESTNET remains fail-closed pending separate signed venue acceptance**

and does **not** claim production-mainnet readiness.

## Audit informational boundaries

Audit 1.0 findings A1-024 through A1-027 are documented design boundaries rather
than requests for new runtime behavior:

- virtual `k` defines AMM curve geometry while configured per-side liquidity budgets define emitted quote capacity;
- scientific libraries may support future offline research, but they do not own live signing, risk, position or capital authority;
- vault/accounting state is non-custodial, in-memory research accounting with explicitly partial TESTNET economics;
- semantic versions, decision fingerprints, observation sequences and simulation fingerprints each identify a declared scope rather than a complete raw-evidence or build-provenance archive.

---

# 🧠 Core Design Philosophy

HyperAMM separates:

```text
Strategy
    from
Risk
    from
Execution
    from
Accounting
    from
Observability
```

The system is designed so that increasingly intelligent strategy components can propose changes without becoming the final authority over execution.

The core hierarchy is:

```text
Market Evidence
      ↓
Perpetual Context
      ↓
Fair Value
      ↓
Virtual AMM
      ↓
Concentrated Liquidity
      ↓
Inventory Policy
      ↓
Volatility / Book Imbalance
      ↓
Supervisory Agents
      ↓
Risk Firewall
      ↓
Final Quote Authorization
      ↓
Quote Reconciliation
      ↓
PAPER / Guarded TESTNET Execution
      ↓
Accounting / Vault
      ↓
React Operator Terminal
```

A major principle throughout the project is:

> **Agents recommend. Deterministic infrastructure decides and executes.**

---

# 🏗️ High-Level Architecture

```text
                         Hyperliquid
                             │
                   Market / Perp Evidence
                             │
                             ▼
                ┌────────────────────────┐
                │ Normalized Market Data │
                └────────────┬───────────┘
                             │
                             ▼
                ┌────────────────────────┐
                │   Perpetual Context    │
                │ Mark / Oracle / Funding│
                │ OI / Position / Basis  │
                └────────────┬───────────┘
                             │
                             ▼
                    Strategy Reference
                             │
                             ▼
                ┌────────────────────────┐
                │    Virtual AMM Core    │
                │       x * y = k        │
                └────────────┬───────────┘
                             │
                             ▼
                Concentrated Liquidity
                             │
                             ▼
                  Inventory-Aware Quotes
                             │
                             ▼
                 Volatility / L2 Adaptation
                             │
                             ▼
                  Supervisory Agents
                             │
                             ▼
             Multi-Source Reference Integrity
                             │
                             ▼
                  Phase 8 Risk Firewall
                             │
                             ▼
                FinalQuoteAuthorization
                             │
                             ▼
                  Quote Reconciliation
                             │
                             ▼
            PAPER / Guarded TESTNET Execution
                             │
                             ▼
               Deterministic Accounting
                             │
                             ▼
                    Vault / PnL / Equity
                             │
                             ▼
                 React Operator Terminal
```

---

# 📊 Phase 1 — Hyperliquid Market Data + PAPER Execution

The first phase established the market/execution foundation.

Implemented:

- Hyperliquid normalized market data
- L2 order book
- best bid / ask
- midpoint calculation
- DEMO market mode
- LIVE market mode
- PAPER execution adapter
- guarded TESTNET execution adapter
- normalized order models
- normalized fill models
- quote lifecycle management
- strategy start/stop behavior
- WebSocket terminal state

PAPER execution became the default environment for later strategy development.

Mainnet execution was intentionally excluded.

---

# 🧮 Phase 2 — Virtual Constant-Product AMM

Phase 2 introduced the internal AMM model.

The foundation is the classic constant-product relationship:

```text
x * y = k
```

The virtual pool maintains:

```text
virtual base reserve
virtual quote reserve
invariant k
AMM reference price
```

Instead of directly executing AMM swaps, the system samples the virtual AMM curve to determine how liquidity should be distributed around the current reference price.

This makes the AMM a **liquidity-generation model** rather than the exchange itself.

---

# 📚 Phase 3 — AMM Curve → CLOB Compiler

Phase 3 translated internal AMM liquidity into Hyperliquid-compatible order-book quotes.

The compiler:

```text
Virtual AMM Curve
       ↓
Sample Curve
       ↓
Calculate Reserve Deltas
       ↓
Normalize Price Tick
       ↓
Normalize Order Size
       ↓
Generate BID / ASK Levels
       ↓
CLOB Quote Ladder
```

An important design rule was preserving AMM-derived size differences rather than assigning identical fixed size to every order-book level.

The generated order ladder therefore represents the underlying liquidity curve rather than merely copying its prices.

---

# 🟢 Phase 4 — Concentrated Liquidity

Phase 4 extended the virtual AMM with concentrated-liquidity behavior.

The system can place more liquidity near the active price while reducing liquidity farther away.

Implemented concepts include:

- concentration factor
- lower concentration range
- upper concentration range
- normalized liquidity weights
- concentrated reserve allocation
- full-range fallback behavior

This allows HyperAMM to model both:

```text
Full-Range AMM Liquidity
```

and:

```text
Concentrated Liquidity
```

while still compiling the resulting liquidity to CLOB orders.

---

# 🛡️ Phase 4.1 — Execution Hardening

Phase 4.1 focused on execution correctness.

Major improvements included:

- fail-closed quote handling
- execution locking
- deterministic quote reconciliation
- stale-market invalidation
- cancellation behavior
- TESTNET reconciliation
- UNKNOWN exposure handling
- kill / resume behavior
- execution authority checks
- additional regression testing

The system established the rule that stale or invalid strategy authority cannot continue creating risk.

---

# 📦 Phase 5 — Inventory-Aware Quoting

Phase 5 added inventory management.

The strategy tracks:

```text
current position
target inventory
soft inventory limit
hard inventory limit
inventory ratio
```

Inventory may affect:

- reservation price
- BID size
- ASK size
- side suppression

Example:

```text
Too Long
   ↓
BIDs become less attractive / smaller
ASKs become more favorable for reducing inventory
```

Hard inventory limits remain deterministic safety constraints.

A strategy or agent cannot restore a side that inventory protection has suppressed.

---

# 🌊 Phase 6 — Volatility + Order-Book Imbalance

Phase 6 introduced market-adaptive quoting.

The system calculates:

## Realized Volatility

Using bounded historical midpoint observations and deterministic return calculations.

## L2 Book Imbalance

Using top-N bid and ask liquidity.

These signals can modify:

```text
spread multiplier
global size multiplier
BID size multiplier
ASK size multiplier
```

The policy is conservative:

- volatility may widen spreads
- volatility may reduce liquidity
- imbalance may modify side size
- market adaptation may not tighten beyond the base safety behavior
- hard inventory rules remain authoritative

---

# ♾️ Phase 7 — Perpetual vAMM Context

Phase 7 incorporated Hyperliquid perpetual-market evidence.

Inputs include:

- mark price
- oracle price
- funding rate
- open interest
- mark/oracle basis
- mark/mid basis
- oracle/mid basis
- TESTNET position evidence
- liquidation price
- leverage
- margin usage
- unrealized PnL

The strategy calculates a bounded:

```text
Strategy Reference Price
```

using market, mark, oracle, and funding context.

Funding influences the strategy reference price, but this is separate from accounting funding cash flows introduced later in Phase 11.

---

# 🌐 Phase 8 — Reference Integrity & Institutional Risk Firewall

Phase 8 introduced multi-source pricing and deterministic risk authority.

Reference hierarchy:

```text
RedStone
    PRIMARY EXTERNAL ORACLE

Hyperliquid oraclePx
    NATIVE ORACLE

Kraken
    INDEPENDENT EXCHANGE REFERENCE

CoinGecko
    TERTIARY AGGREGATE REFERENCE

Hyperliquid Mid
    VENUE EXECUTION EVIDENCE

Hyperliquid Mark
    PERPETUAL MARKET EVIDENCE
```

Reference evidence tracks:

- source
- price
- source timestamp
- observed timestamp
- freshness
- transport
- transport quality
- simulated/live status
- health
- provenance

Reference consensus states include:

```text
VERIFIED
DEGRADED
CONFLICTED
INSUFFICIENT
```

---

## 🔌 RedStone Provider Hardening

The RedStone integration was hardened after the initial Phase 8 implementation.

The provider hierarchy remains:

```text
RedStone Live WebSocket
    PRIMARY TRANSPORT

RedStone Public HTTP
    FALLBACK TRANSPORT
```

Both transports still represent **one RedStone provider vote**.

The public HTTP fallback does not become an additional oracle.

Transport provenance is tracked so the system can distinguish primary and fallback evidence.

Fallback RedStone evidence remains eligible for consensus but is conservatively capped rather than being treated as equivalent to a healthy primary live feed.

---

## 🛡️ Risk Firewall

Phase 8 introduced deterministic risk states:

```text
NORMAL
WIDEN
REDUCE
HALT
```

The firewall evaluates:

- reference integrity
- reference deviations
- stale data
- projected exposure
- inventory utilization
- drawdown
- equity
- liquidation distance
- accounting state
- manual kill state

Strategy output passes through the firewall before it can become executable.

Escalation is immediate while recovery may use hysteresis to avoid rapidly oscillating between states.

---

## 🔐 FinalQuoteAuthorization

Final executable quotes receive deterministic authorization containing provenance such as:

```text
market version
inventory version
perp version
reference version
agent version
risk version
accounting version
fingerprints
quote evidence
```

Material state changes invalidate stale authorization.

This creates a strong pre-transmission trust boundary.

---

# 🔴 Manual Kill Switch

The system contains a manual emergency kill mechanism.

Kill behavior is absolute:

```text
Manual Kill
     ↓
HALT
     ↓
No new risk
```

Automatic strategy logic cannot clear a manual kill.

Cancellation remains available so existing resting exposure can be removed.

---

# 🤖 Phase 9 — Supervisory Trading Agents

Phase 9 introduced deterministic and heuristic supervisory agents.

These are **not autonomous traders**.

Agents cannot:

- submit orders directly
- cancel orders directly
- replace orders directly
- restore inventory-suppressed sides
- override the risk firewall
- clear the kill switch
- enable mainnet
- bypass FinalQuoteAuthorization

Agents operate between strategy generation and Phase 8 risk.

```text
Base Strategy
      ↓
Phase 9 Agents
      ↓
Phase 8 Risk Firewall
      ↓
Final Authorization
```

---

## 🧠 Regime Agent

Classifies market conditions such as:

```text
QUIET
NORMAL
TRENDING
HIGH_VOL
DISLOCATED
```

Possible trend direction:

```text
UP
DOWN
NEUTRAL
```

Inputs may include:

- volatility
- momentum
- book imbalance
- funding
- basis
- reference state

Output may:

- widen spread
- reduce size
- reduce levels

---

## ☣️ Toxic Flow Agent

Analyzes fill behavior and post-fill markouts.

Signed markout logic distinguishes:

```text
BID fill
ASK fill
```

and measures whether price movement after execution was favorable or adverse.

The agent may conservatively:

- widen quotes
- reduce BID size
- reduce ASK size

It does not invent future observations.

Markouts mature only after the required future evidence actually exists.

---

## 📈 Execution Quality Agent

Evaluates execution quality using available evidence such as:

- fill count
- spread capture
- mature markouts
- reconciliation churn
- rejected orders
- unknown orders
- order lifecycle evidence

TESTNET does not fabricate unavailable fill-quality metrics.

---

## 🧩 Agent Supervisor

The AgentSupervisor combines recommendations conservatively.

Typical combination logic:

```text
spread = maximum requested widening

BID size = minimum recommendation

ASK size = minimum recommendation

levels = minimum allowed level count
```

The supervisor never creates more aggressive liquidity than the upstream strategy.

---

# 🧪 Phase 10 — Strategy Simulation & Optimization

Phase 10 added an offline deterministic research framework around the actual production strategy stack.

The simulator reuses:

```text
MarketPriceHistory
QuoteEngine
InventoryPolicy
MarketAdaptationPolicy
PerpContextPolicy
ReferenceConsensusPolicy
AgentSupervisor
RiskFirewall
FinalQuoteAuthorization
OrderManager
PaperExecutionAdapter
AccountingService
```

It does **not** implement a toy duplicate strategy.

---

## 🧭 Deterministic Scenarios

Built-in scenarios include conditions such as:

```text
QUIET
TREND_UP
TREND_DOWN
MEAN_REVERTING
HIGH_VOLATILITY
BID_HEAVY_BOOK
ASK_HEAVY_BOOK
FLASH_MOVE
ORACLE_DISLOCATION
REFERENCE_DEGRADATION
POSITIVE_FUNDING_STRESS
NEGATIVE_FUNDING_STRESS
```

Simulation frames contain deterministic:

- market data
- L2
- perp data
- mark
- oracle
- funding
- open interest
- external reference evidence

---

## ⏱️ Deterministic Simulation Clock

PAPER execution supports an injectable deterministic clock.

This ensures:

```text
same scenario
+
same config
=
same orders
same fills
same timestamps
same accounting
same metrics
```

---

## 📊 Simulation Metrics

Metrics include:

- starting equity
- ending equity
- session PnL
- return
- realized PnL
- unrealized PnL
- max drawdown
- fill count
- filled notional
- fill activity
- inventory exposure
- inventory utilization
- spread capture
- mature markout
- adverse fill rate
- reconciliation churn
- risk-state distribution
- agent-regime distribution

---

# ⚙️ Strategy Optimization

Phase 10 includes deterministic bounded grid search.

No:

- machine learning
- reinforcement learning
- LLM optimization
- Bayesian optimization
- autonomous live tuning

The optimizer evaluates explicitly allowlisted strategy and agent parameters.

Safety configuration remains immutable.

The optimizer cannot weaken:

```text
RiskFirewall
hard inventory limits
HALT thresholds
execution mode
reference safety
kill behavior
mainnet restrictions
```

Optimization compares:

```text
BASELINE

vs

Candidate Configurations
```

across:

```text
Training Scenarios
Validation Scenarios
```

with transparent objective-score components.

---

# 🧱 Phase 10.1 — Simulation Hardening

Phase 10.1 hardened the research layer.

Improvements included:

- simulation workload isolation from the FastAPI event loop
- bounded research concurrency
- one heavy research slot
- private worker-thread asyncio loop
- clean worker shutdown
- unexpected optimizer errors propagate
- invalid candidates remain rejected candidates
- code-owned simulation engine version
- fingerprint-bound engine provenance
- API spoof protection
- additional deterministic acceptance testing

Simulation cannot mutate the live runtime.

---

# 🏦 Phase 11 — Vault & Deterministic Accounting

Phase 11 introduced a dedicated accounting domain.

Architecture:

```text
Orders / Fills
      ↓
Accounting Events
      ↓
Immutable Ledger
      ↓
Position Accounting
      ↓
PnL
      ↓
Vault Equity
      ↓
Risk / Terminal
```

Accounting does not execute trades.

---

# 📒 Append-Only Ledger

The accounting ledger is:

- immutable
- append-only
- deterministic
- idempotent
- fingerprint chained

Each ledger entry binds:

```text
previous ledger fingerprint
economic event
post-entry balances
```

into a deterministic SHA-256 fingerprint.

---

# 🔁 Fill Idempotency

Repeated observation of the same fill does not double-book economics.

```text
Same Fill
   ↓
Already Accounted
   ↓
No Economic Change
```

Conflicting economics under the same identity fail closed.

---

# 📐 Average-Cost Position Accounting

Position convention:

```text
positive base = LONG
negative base = SHORT
```

The system supports:

```text
flat → long
flat → short
increase long
increase short
reduce long
reduce short
close long
close short
long → short reversal
short → long reversal
```

Example:

```text
LONG 1 @ 3000
SELL 2 @ 3100

→ close long 1
→ realize +100
→ open short 1 @ 3100
```

---

# 💰 PnL

Trading PnL uses one shared accounting implementation.

Long realized PnL:

```text
(fill - average entry) × closed quantity
```

Short realized PnL:

```text
(average entry - fill) × closed quantity
```

Unrealized PnL:

```text
(mark - average entry) × signed position
```

Net PnL:

```text
realized trading PnL
+
unrealized trading PnL
-
fees
+
funding
```

---

# 💸 PAPER Fees

PAPER fee accounting is explicitly simulated.

Fees may be configured using deterministic maker/taker fee rates.

They are labeled:

```text
PAPER_CONFIG
SIMULATED
```

The same fill cannot be charged twice.

---

# 💵 Funding Accounting

Funding used for strategy context remains separate from funding booked into accounting.

PAPER funding accrues at deterministic intervals.

Funding delta:

```text
-signed position × mark × funding rate
```

Positive accounting cash flow means funding was received.

Missing funding intervals are not silently interpolated.

---

# 📈 Vault Equity

PAPER vault equity:

```text
initial equity
+
realized PnL
+
unrealized PnL
-
fees
+
funding
```

The vault tracks:

- equity
- peak equity
- drawdown
- available capital
- reserved capital
- capital utilization
- accounting version
- accounting fingerprint

---

# 🔒 Capital Reservation

HyperAMM uses a conservative research capital-reservation model.

Reservation considers:

```text
current position exposure
+
effective desired/resting order exposure
```

KEEP/REPLACE overlap avoids accidental double counting.

This is explicitly:

**SIMULATED CAPITAL RESERVATION**

and is not represented as an exact clone of Hyperliquid's production margin engine.

---

# 🧾 Phase 11.1 — Accounting Integrity Hardening

Phase 11.1 hardened two major accounting invariants.

## 📈 High-Water Equity

Peak equity now updates after every committed economic change:

```text
fill + fee
funding
mark
```

rather than only during mark updates.

Invariant:

```text
peak_equity >= current_equity
```

for every complete valid PAPER accounting snapshot.

Intermediate equity highs between market marks are retained.

## 🔄 Execution / Accounting Consistency

The system explicitly compares:

```text
executed PAPER fills

vs

accounted TRADE_FILL events
```

and exposes:

```text
execution_fill_count
accounted_fill_count
unaccounted_fill_count
execution_accounting_consistent
```

Possible consistency states include:

```text
CONSISTENT
DIVERGED
UNAVAILABLE
```

If an executed fill is missing from accounting:

```text
Accounting becomes unavailable
CREATE blocked
REPLACE blocked
CANCEL still available
```

This ensures executed economic reality cannot silently diverge from the ledger.

A narrow internal reconciliation path can replay only safe pending PAPER fill evidence. Latched non-recoverable errors remain fail-closed rather than being silently cleared.

---

# 🖥️ Phase 12 — Full React Trading & Liquidity Terminal

Phase 12 transformed the project from a collection of strategy panels into a cohesive operator terminal.

Phase 12 is primarily:

```text
Frontend / UX / Visualization
```

with smaller backend observability enhancements.

No new trading authority was introduced.

---

# 🧩 Versioned Terminal Contract

The terminal uses a normalized backend contract:

```text
phase12-v1
```

Each frame contains:

```text
process_id
session_id
sequence
emitted_at
```

plus normalized state for:

- market
- strategy
- liquidity
- inventory
- perp context
- references
- agents
- risk
- execution
- vault
- accounting
- system health

---

# 🔢 Terminal Sequence

Terminal observations receive a process-wide monotonically increasing sequence.

This lets React detect:

- stale frames
- out-of-order frames
- process restart
- sequence gaps
- connectivity problems

Sequence is strictly observability metadata.

It has no trading authority.

---

# 🕒 Bounded Terminal History

Phase 12 includes a bounded in-memory terminal history.

Retained:

```text
3,600 observations
```

Maximum returned:

```text
1,000 observations
```

Available ranges include:

```text
1m
5m
15m
1h
Session
```

when enough current-session history exists.

No fake 4h/1d/24h history is generated.

History is:

```text
CURRENT SESSION ONLY
IN MEMORY
READ ONLY
NON-AUTHORITATIVE
```

---

# 📚 Structured Terminal Events

The terminal aggregates existing structured system events under categories including:

```text
MARKET
REFERENCES
STRATEGY
AGENTS
RISK
EXECUTION
ACCOUNTING
SYSTEM
```

The terminal exposes structured events instead of raw backend log files.

Sensitive credential-shaped values are redacted.

---

# ❤️ System Health

Phase 12 introduced observational system-health aggregation.

Subsystems include:

- market feed
- perp context
- references
- consensus
- RedStone transport
- agents
- risk
- final authorization
- execution
- venue reconciliation
- accounting
- execution/accounting consistency
- strategy

Normalized statuses:

```text
HEALTHY
DEGRADED
HALTED
UNAVAILABLE
```

System health is explicitly:

```text
OBSERVATIONAL
```

and never overrides the actual underlying risk/execution authorities.

---

# 🖥️ Terminal Pages

The current Phase 12 terminal contains twelve active pages:

```text
Dashboard
Markets
Strategy
AMM Settings
Execution
Risk
Supervisory Agents
Vault
Analytics
Simulation & Optimization
Logs
Settings
```

No Phase 12 navigation entry remains a placeholder.

---

# 📊 Dashboard

The Dashboard provides a high-density operator overview containing:

- market state
- price/liquidity chart
- L2 order book
- quick strategy controls
- operator KPIs
- liquidity distribution
- strategy attribution
- inventory skew
- supervisory-agent state
- recent execution
- system/reference/risk health

The dashboard reflects actual HyperAMM state rather than illustrative mockup values.

---

# 📉 Price & Liquidity Visualization

The terminal charts:

- midpoint
- fair value
- strategy reference
- mark
- Hyperliquid oracle
- reference consensus
- authorized BID
- authorized ASK

Charts use backend observation timestamps.

The Lightweight Charts instance is retained and updated incrementally instead of being recreated on every update.

---

# 📖 Order Book

The Hyperliquid L2 view includes:

- BID levels
- ASK levels
- cumulative depth
- spread
- spread bps
- depth shading
- imbalance
- feed freshness
- observation sequence

---

# 🌊 Liquidity Distribution

The terminal can visualize liquidity across quote distance.

Views include real backend-produced stages such as:

```text
Raw AMM

Strategy

Authorized
```

No AMM math is recreated in React.

---

# 🔬 Liquidity Pipeline

One of the major Phase 12 visualizations shows how an individual quote evolves through the system:

```text
Raw AMM
     ↓
Inventory
     ↓
Market Adaptation
     ↓
Perpetual Context
     ↓
Supervisory Agents
     ↓
Risk
     ↓
Final Authorized
     ↓
Resting CLOB
```

Each stage may expose:

- price
- size
- transformation factors
- survival/suppression state
- authorization provenance

Missing stages remain unavailable. Some retained lineage labels are approximate;
Audit 1.0 A1-021 qualifies exact per-stage provenance. A1-020 tracks history/live
chart ordering; local visual acceptance did not establish production authority.

---

# 📦 Inventory Skew Visualization

The terminal visualizes BID/ASK liquidity distribution relative to inventory.

It also exposes:

- current position
- target position
- inventory ratio
- reservation price
- BID size multiplier
- ASK size multiplier
- hard-limit state

---

# 🧮 Strategy Attribution

The terminal explains the current strategy using actual implemented transformations such as:

- perpetual reference shift
- inventory skew
- volatility score
- market spread multiplier
- market size multiplier
- book imbalance
- agent spread multiplier
- agent size multipliers
- risk spread multiplier
- risk size multiplier

It avoids inventing fake additive attribution when the real implementation uses multiplicative transformations.

---

# 🎛️ Strategy Controls

The Dashboard provides compact controls for common operations.

Advanced configuration is separated into:

```text
AMM Settings
```

The UI supports:

- strategy start
- strategy stop
- manual kill
- resume
- AMM configuration
- inventory configuration
- market adaptation
- perp configuration
- execution mode
- DEMO/LIVE market mode

The emergency kill action remains immediately accessible.

Resume may require confirmation.

---

# 📈 Strategy Page

The Strategy page answers:

> What is HyperAMM doing right now?

It displays:

- strategy status
- AMM model
- pool state
- current reference
- inventory policy
- market adaptation
- perp context
- strategy quotes
- agent quotes
- final quotes
- authorization
- liquidity pipeline

---

# ⚙️ AMM Settings

AMM Settings provides the advanced configuration interface.

It includes:

- AMM model
- virtual reserves
- concentration
- quote levels
- liquidity
- inventory limits
- inventory skew
- volatility thresholds
- book imbalance
- perp context
- refresh settings
- market/execution mode

The form includes:

- dirty-state preservation
- save/reset
- validation errors
- busy state
- success feedback
- context-change warnings

Backend validation remains authoritative.

---

# 🔄 Execution Page

The Execution page exposes:

- open orders
- recent order history
- PAPER fills
- reconciliation actions
- venue reconciliation
- execution quality
- rejected orders
- unknown orders
- order churn
- execution mode

For TESTNET, unavailable normalized fill history is shown explicitly as unavailable rather than as zero activity.

---

# 🌐 Markets Page

The Markets page provides market microstructure instead of raw JSON.

It includes:

- L2 order book
- BBO
- spread
- midpoint
- fair value
- mark
- oracle
- reference consensus
- funding
- open interest
- basis
- volatility
- book imbalance
- provider state
- connection/freshness status

---

# 🛡️ Risk Page

The Risk page exposes:

- manual kill state
- automatic risk state
- final authorization
- reference confidence
- projected exposure
- inventory utilization
- capital utilization
- vault drawdown
- liquidation distance
- accounting consistency
- authorization fingerprint
- recent risk-state transitions

Phase 8 remains the actual risk authority.

---

# 🤖 Supervisory Agents Page

The terminal presents the actual Phase 9 components:

```text
Regime Agent
Toxic Flow Agent
Execution Quality Agent
Agent Supervisor
```

It does **not** invent:

```text
Optimization Agent
Risk Supervisor Agent
```

because:

- Phase 10 optimization is offline research
- Phase 8 risk is separate deterministic authority

---

# 🏦 Vault Page

The Vault page displays Phase 11 accounting state.

It includes:

- equity
- peak equity
- drawdown
- settled capital
- available capital
- reserved capital
- capital utilization
- current position
- average entry
- realized PnL
- unrealized PnL
- fees
- funding
- net PnL
- execution/accounting consistency
- ledger
- accounting provenance

Phase 12 also adds bounded session charts for:

- equity
- high-water mark
- drawdown
- capital utilization
- exposure

---

# 📊 Analytics Page

Live session analytics include:

- equity curve
- PnL curve
- drawdown
- inventory exposure
- capital utilization
- fill activity
- filled notional
- spread capture
- mature markout
- adverse fill rate
- reconciliation churn
- retained risk-state distribution
- retained agent-regime distribution

Offline simulation results remain clearly separate from live-session metrics.

---

# 🧪 Simulation & Optimization Page

The Phase 10 research workflow remains available through the terminal.

The interface supports:

- deterministic scenarios
- simulation metrics
- baseline comparison
- optimization candidates
- training vs validation
- score components
- candidate comparison

There is intentionally no:

```text
Apply Best
Deploy Strategy
Auto Tune
Trade Candidate
```

action.

Optimization remains research-only.

---

# 📜 Logs Page

The Logs page is a structured system-event timeline.

It supports filters such as:

```text
ALL
MARKET
REFERENCES
STRATEGY
AGENTS
RISK
EXECUTION
ACCOUNTING
SYSTEM
```

It does not expose raw backend application logs or credentials.

---

# ⚙️ Settings Page

Settings contains safe terminal preferences and read-only diagnostics.

Possible UI settings include:

- display precision
- chart range
- compact layout
- history size

It does not expose:

- private keys
- API tokens
- RedStone credentials
- environment secrets

---

# 🔌 WebSocket Resilience

The React terminal handles:

```text
CONNECTING
CONNECTED
DISCONNECTED
STALE
ERROR
```

Reconnect backoff is bounded approximately:

```text
1.5s
3s
6s
10s max
```

The terminal detects:

- malformed payloads
- unsupported contracts
- non-increasing sequences
- backend restarts
- sequence gaps
- stale terminal connection

The last valid state is retained when malformed payloads are rejected.

---

# 📱 Responsive Terminal

Phase 12 added responsive layouts for:

```text
large desktop
compressed desktop
tablet
narrow stacked layouts
```

Tables remain horizontally scrollable where appropriate.

The system remains designed primarily as a professional trading terminal rather than a mobile-first consumer application.

---

# 🧪 DEMO / PAPER / TESTNET Truth Boundaries

The terminal explicitly labels the source and reliability of data.

## DEMO

```text
DEMO
SIMULATED
```

remains visible.

## PAPER

PAPER execution/accounting is clearly labeled simulated.

## TESTNET

TESTNET is guarded and may contain:

```text
PARTIAL
UNAVAILABLE
```

accounting/economic fields.

The system does not fabricate unavailable TESTNET:

- normalized fills
- realized PnL
- fees
- funding payments
- cash
- capital availability

---

# 🔐 Safety Boundaries

HyperAMM intentionally does NOT include:

```text
❌ mainnet launch
❌ wallet custody
❌ deposits
❌ withdrawals
❌ transfers
❌ bridging
❌ investor fund shares
❌ KYC
❌ autonomous optimizer deployment
❌ LLM trading authority
❌ direct agent order execution
❌ risk-bypass APIs
```

The project remains:

```text
Research Infrastructure
+
PAPER Trading
+
Guarded TESTNET
```

---

# 🧱 Authority Hierarchy

The final authority model is:

```text
Strategy
    proposes liquidity

Inventory
    constrains inventory risk

Market Adaptation
    widens/reduces under market conditions

Supervisory Agents
    recommend additional caution

Reference Integrity
    validates market evidence

Risk Firewall
    decides whether risk may exist

Accounting
    determines capital/equity truth

FinalQuoteAuthorization
    binds trusted state

OrderManager
    reconciles desired vs resting liquidity

Execution Adapter
    transmits only authorized actions
```

No React component or terminal health indicator becomes part of that authority.

---

# 🧪 Validation

The repository grew substantially throughout the roadmap.

Historical locally accepted test milestones included:

```text
Phase 4.1
88 tests passing

Phase 8.2
287 tests passing

Phase 10.1
407 tests passing

Phase 11
492 tests passing

Phase 11.1
517 tests passing

Phase 12
546 tests passing
```

Historical Phase 12 acceptance at merge (2026-10-06, America/Los_Angeles):

```text
Python 3.12.14

546 passed
1 warning
```

The remaining warning is an upstream Starlette/httpx deprecation warning rather than a HyperAMM test failure.

Phase 12 also passed:

- FastAPI startup/shutdown
- REST endpoint acceptance
- WebSocket acceptance
- sequential terminal-frame acceptance
- terminal contract validation
- bounded-history validation
- structured-event validation
- frontend TypeScript typecheck
- production frontend build
- Chromium page rendering
- responsive layout testing
- malformed/out-of-order payload handling
- stale terminal handling
- TESTNET partial-state rendering
- `git diff --check`

---

# 🖥️ Historical Phase 12 Frontend Acceptance (2026-10-06)

The completed React terminal contains twelve active pages and passed browser rendering without page-level errors.

Responsive checks included widths approximately:

```text
1600px
1200px
900px
600px
390px
```

The terminal avoids document-level overflow while allowing internal tables/panels to scroll where required.

---

# 📡 Phase 12 Terminal Payload

The live terminal snapshot contains normalized state including:

```text
contract_version

process_id
session_id
sequence
emitted_at

market
strategy

fair_value
pool

strategy_quotes
agent_quotes
authorized_quotes
quotes

inventory
market_adaptation
perp_context

references
reference_consensus

agents
agent_events

risk_firewall
risk_authorization
risk_events

projected_exposure
pnl_drawdown

vault
accounting

orders
fills

venue_reconciliation
reconciliation

system_health
execution_summary
diagnostics
```

Heavy data such as:

```text
full history
full ledger
simulation traces
optimizer result sets
```

is intentionally excluded from every WebSocket frame.

---

# 🗂️ Project Areas

The project is organized broadly around:

```text
backend/app/

amm/
strategy/
market_data/
references/
risk/
agents/
execution/
simulation/
accounting/
terminal/
api/
```

Frontend areas include:

```text
frontend/src/

pages/
components/
hooks/
stores/
utils/
```

Each major architecture phase has dedicated domain separation rather than placing all logic inside the runtime or UI.

---

# 📌 Historical Phase 1–12 roadmap status (October 2026 snapshot)

```text
Phase 1
Market data + PAPER execution
✅ COMPLETE

Phase 2
Virtual constant-product AMM
✅ COMPLETE

Phase 3
AMM → CLOB compiler
✅ COMPLETE

Phase 4
Concentrated liquidity
✅ COMPLETE

Phase 4.1
Execution acceptance/hardening
✅ COMPLETE

Phase 5
Inventory-aware quoting
✅ COMPLETE

Phase 6
Volatility + book imbalance
🟡 IN REVIEW

Phase 7
Perpetual vAMM context
🟡 IN REVIEW

Phase 8
Reference integrity + risk firewall
🟡 IN REVIEW

Phase 9
Supervisory agents
🟡 IMPLEMENTED / IN REVIEW

Phase 10
Strategy optimization + simulation
✅ BUILD / HARDENING DONE

Phase 10.1
Simulation runtime/provenance hardening
✅ ACCEPTED

Phase 11
Vault / accounting
✅ BUILD DONE

Phase 11.1
Accounting invariant hardening
✅ ACCEPTED

Phase 12
Full React trading / liquidity terminal
✅ IMPLEMENTED / IN REVIEW
```

---

# ⚠️ Remaining Limitations

The full Phase 1–12 implementation roadmap exists, but this does not mean the system is production-mainnet ready.

## Phase 8 External Provider Acceptance

Real external-provider acceptance remains separate from offline deterministic acceptance.

The project still needs environment-supported live verification of the complete reference-provider stack where required.

## Phase 9 Review Status

Phase 9 remains implemented/in review even though later phases successfully reuse its architecture.

## Session History

Terminal history is:

```text
in-memory
current-session
bounded
```

There is no durable:

```text
24h
multi-day
historical database
```

storage.

## TESTNET Fill History

Normalized authoritative TESTNET fill history remains unavailable where the existing SDK/runtime does not provide it.

The terminal explicitly reports this rather than fabricating data.

## No Mainnet

HyperAMM intentionally remains PAPER / guarded TESTNET focused.

---

# 🎯 What HyperAMM Demonstrates

From an engineering/research perspective, HyperAMM demonstrates how several normally separate trading-system concerns can be composed into one architecture:

```text
AMM mathematics

CLOB liquidity generation

inventory management

market microstructure

volatility adaptation

perpetual-market signals

oracle/reference integrity

institutional risk controls

deterministic agent supervision

execution reconciliation

strategy simulation

parameter optimization

ledger accounting

capital management

operator observability
```

while keeping deterministic safety infrastructure downstream from strategy intelligence.

---

# 💡 Research Goal

The original research question was:

> How can AMM-style liquidity models be adapted to work effectively with Hyperliquid's order-book structure?

The project evolved into a broader question:

> How can AMM-derived liquidity, adaptive market-making logic, deterministic risk controls, supervisory agents, execution evidence, accounting provenance, simulation, and operator observability be composed into one coherent market-making infrastructure stack?

HyperAMM is the result of exploring that architecture.

---

# 📝 Short Project Description

I built a research-focused Python/FastAPI + React/TypeScript adaptive virtual AMM and market-making system for Hyperliquid, covering constant-product and concentrated-liquidity models, inventory-aware quoting, volatility and order-book adaptation, perpetual-market context, CLOB order generation, multi-source price validation, deterministic institutional risk controls, supervisory trading agents, strategy simulation and optimization, deterministic vault/accounting infrastructure, and a full React operator terminal.

The goal was to explore how AMM-style liquidity models could be translated into adaptive bid/ask liquidity for Hyperliquid's order-book structure while maintaining clear trust boundaries between strategy, risk, execution, accounting, and observability.

---

# ✅ Historical Phase 1–12 implementation milestone

The complete planned Phase 1–12 implementation roadmap is now present.

```text
Market Data
      ↓
Virtual AMM
      ↓
Concentrated Liquidity
      ↓
Inventory
      ↓
Market Adaptation
      ↓
Perpetual Context
      ↓
Supervisory Agents
      ↓
Reference Integrity
      ↓
Risk Firewall
      ↓
Final Authorization
      ↓
Execution
      ↓
Accounting
      ↓
Simulation / Optimization
      ↓
Full Operator Terminal
```

At the original Phase 12 milestone, the project was described as:

**A comprehensive research-grade market-making infrastructure stack for Hyperliquid with PAPER execution, guarded TESTNET integration, deterministic risk/accounting authority, offline simulation/optimization, and a full operator terminal.**

It should not yet be described as:

**production-mainnet trading infrastructure.**

---

# Historical HyperAMM update — October 14, 2026 (superseded by November 5)

> **Historical snapshot:** The October 14 and November 5 sections preserve earlier engineering states and plans; the November 24 Phase 18/Audit 4.0 status at the top supersedes their then-current claims.

## What HyperAMM can do now

HyperAMM has grown beyond its original virtual AMM and PAPER trading terminal. It is now a local, open-source market-making and research platform that brings together liquidity modeling, market data, conservative risk checks, supervised strategy decisions, accounting, simulation, and a detailed React interface.

The original trading and quote-management system remains separate from newer market-intelligence features. The active operational system is not automatically switched when someone browses BTC, ETH, or SOL market data or chooses a different market for a research simulation.

The project can be explored using deterministic DEMO market data and PAPER execution. Some Hyperliquid TESTNET functionality is guarded separately. **Mainnet trading, custody, deposits, withdrawals, and money transfers are not supported or claimed to be ready.**

## Additional improvements to the original trading system

After the first twelve phases, the repository received several rounds of independent audits and targeted improvements:

- **Safer outgoing orders:** The system now checks the exact price and size that would reach the Hyperliquid SDK, including venue rounding, before final authorization. This prevents an authorized mathematical quote from quietly becoming a different order on the wire.
- **More reliable market data:** Changes to an order book are tracked even when the exchange timestamp stays the same. Out-of-order or replayed evidence cannot silently replace the current trusted market state.
- **Stronger reconnection and shutdown:** Hyperliquid and terminal WebSocket handling has more explicit ownership, cleanup, retry, and recovery behavior. Genuine long-running exchange acceptance is still a separate test.
- **More reliable fills and accounting:** Closed-order history is bounded, duplicate order slots are handled more carefully, and simulated fills are checked against accounting records.
- **Clearer price timestamps:** The time attached to an exchange price stays tied to that price. A newer message or terminal refresh does not make older market evidence current again.
- **Safer configuration changes:** Runtime startup, shutdown, and configuration updates have stricter ordering. When an important transition fails, new quote creation is blocked rather than assuming recovery succeeded.
- **More accurate measurements:** Volatility sampling and execution-quality calculations now state their assumptions, check numerical limits, and preserve evidence used in their results.
- **Better audit history:** Audit 1.0 and Audit 2.0 document what was checked, what was corrected, and what still needs outside testing. Not every audit finding was a production defect, and not every remaining acceptance gate is closed.

These improvements are covered in the linked [changelog](CHANGELOG.md), [Audit 1.0](AUDIT_REPORT_1.0.md), and [Audit 2.0](AUDIT_REPORT_2.0.md).

## More capable supervisory agents and optional predictive research

The original Regime, Toxic Flow, and Execution Quality agents were expanded to explain more about market conditions and simulated execution:

- **Regime Agent improvements:** More context from price movement, order-book pressure, funding, basis, and inventory.
- **Toxic Flow improvements:** Several post-fill observation periods, stronger sample tracking, and clearer evidence about whether a fill was followed by an unfavorable price move.
- **Execution Quality improvements:** Better PAPER fill timing, partial-fill and order-lifetime observations, while leaving unavailable TESTNET measurements unavailable.
- **Liquidity Quality Agent:** Examines whether the visible order book shows enough liquidity and whether that liquidity is uneven or weak.
- **Perpetual Crowding Agent:** Looks at supported funding, open interest, and related perpetual-market observations without treating any single signal as proof of crowding.
- **Optional predictive adverse-selection research:** An offline logistic-regression model can be trained and evaluated using controlled historical research features and labels.

**Important:** Predictive machine learning remains in SHADOW mode. It provides research observations only and cannot place trades, change executable quotes, relax risk checks, or automatically become an active trading model. Deterministic risk rules and FinalQuoteAuthorization still decide what may be sent to the execution layer.

## Price providers and market-data integrity

The reference-price system was also improved:

- **RedStone:** The primary live transport has a separate public HTTP fallback. Both count as one RedStone source, not two independent votes.
- **CoinGecko:** Enabled requests require the appropriate Demo or Pro API key and use the expected secure host and header. Bad settings and provider errors are handled conservatively.
- **Kraken and Hyperliquid:** Their exchange and perpetual evidence continue to have distinct source roles and freshness rules.
- **Yahoo Finance:** An optional research-only observation source was added. Its data can appear in read-only diagnostics but does not influence trading consensus, risk decisions, authorization, or accounting.

The system distinguishes prices supplied by the exchange, prices from external providers, and simulated DEMO data. A price arriving through a new transport does not automatically prove that the underlying economic information is new. Actual provider connectivity, usage rights, and live-network acceptance remain subject to separate checks.

## Optional Redis infrastructure

HyperAMM can optionally connect to Redis to help distribute terminal updates and coordinate limited research and WebSocket resources.

In plain English, Redis can temporarily hold the latest terminal snapshot, share selected updates, track whether a worker is alive, and help enforce limits on simultaneous browser/research activity. The existing application still owns strategy, risk, orders, and accounting; Redis does **not** become the trading engine.

Redis is **off by default**. It is an optional temporary coordination layer, not a permanent trade database. The project does not yet implement PostgreSQL-based durable accounts, permanent ledger recovery, or a distributed multi-worker trading service.

See [Redis documentation](docs/REDIS.md) for configuration and limits.

## Phase 12.1–12.3 — Reliability improvements to the operator terminal

After the original Phase 12 terminal was built, three focused updates made it safer to use:

- **12.1 — WebSocket reliability:** Better handling when browser clients disconnect, tests stop, and background connection tasks are cancelled.
- **12.2 — Quote and liquidity accuracy:** Execution-facing quote checks now use the prices actually rounded to exchange ticks. The interface can also show how liquidity is grouped at those executable prices.
- **12.3 — Freshness and session protection:** Old terminal sessions, timestamps that are far outside acceptable time, and replayed messages cannot pretend to be current market evidence.

These updates improve reliability and clarity; they do not replace the original PAPER/TESTNET execution authority.

## Phase 13 — Improved React interface and research experience

Phase 13 made the terminal easier to navigate, inspect, and use for research while keeping its existing safety rules.

### Phase 13.1 — Navigation and visual design

The React application gained a more consistent dark, professional-looking interface. Its twelve main pages have clearer navigation, bookmarkable routes, better browser back/forward behavior, saved sidebar preferences, and mobile-friendly navigation.

### Phase 13.2 — Trading workspace clarity

The quote and execution pages now better distinguish:

- A **proposed** quote that has not yet been authorized.
- A quote **authorized** by the backend.
- An order that is actually **retained/resting** in the execution view.
- An order or quote with **uncertain, outdated, or historical** evidence.

Execution history gained better filtering, sorting, and order-detail inspection. These improvements avoid suggesting that a proposed quote is already a filled trade. This phase focused mainly on the interface; it did not introduce new signing or order authority.

### Phase 13.3 — Agents, Vault, Analytics, Simulation, Logs and Settings

- **Agents:** Clearer cards explaining each agent's observations, advice, reasons, and available supporting evidence.
- **Vault:** Better viewing of simulated equity, ledger entries, accounting consistency, and which backend session the information belongs to.
- **Analytics:** More useful charts for equity, profit and loss, drawdown, inventory and capital use, with history-range and freshness information.
- **Simulation:** Better charts, traces, simulated performance summaries, and optimizer-result inspection.
- **Logs:** Searchable and filterable operational events with clearer session identity.
- **Settings:** A cleaner separation between local display preferences and read-only backend settings.

The added frontend pages and controls continue to use backend evidence instead of calculating or granting trading permission in the browser.

## Phase 14 — Customizable Research Vault

Phase 14 added a separate place to experiment with **hypothetical research settings** without changing the live operational Vault.

Researchers can now:

- Choose from prepared capital/fee/funding research presets.
- Make controlled changes to allowed starting equity, simulated fees, funding settings, and capital-utilization assumptions.
- Preview whether those settings are valid before running research.
- Run the existing PAPER simulator or bounded optimizer using an accepted research configuration.
- Compare a preset baseline with a customized configuration using a controlled, shared simulation dataset.
- See differences in simulated results and inspect which exact settings produced them.

The original accounting and risk settings are still protected. Choosing a research preset does not move money, change real balances, or deploy a trading strategy.

### Phase 14.6 — BTC, ETH and SOL research markets

Research is no longer tied to ETH-like price assumptions for every run. A researcher can select **BTC-PERP, ETH-PERP or SOL-PERP** for an individual PAPER study. The system uses market-specific pricing and size rules and identifies whether metadata came from the exchange or from a clearly marked DEMO research profile.

Each run still studies **one selected market at a time**. This is not a live multi-market portfolio engine, and selecting a research market does not switch the market used by the operational trading service.

## Phase 15 — Independent Live Market Intelligence

Phase 15 is a larger new area of HyperAMM, separate from the original operator's quote-generation and execution controls.

### Phase 15.1 — Read-only market snapshots

Added a separate, opt-in way to request native Hyperliquid market observations for BTC, ETH and SOL. The results can contain order-book prices and sizes, midpoint, spread, mark, oracle, funding, open interest, source timestamps, and reasons why evidence is missing or stale.

The service is **read-only**. It cannot use a market-data request to start the strategy, switch execution markets, or place an order. External networking is disabled by default.

### Phase 15.2 — Read-only live streams and provider health

Added a separate WebSocket observation service for BTC, ETH, and SOL. It is designed to receive native order-book and perpetual-market updates, maintain bounded recent observations, reconnect safely, and publish status to browser clients.

Source freshness, observer identity, generation changes, and provider health are tracked so that a disconnected, replaced, or outdated stream cannot simply appear current. The external sources listed in this view are not automatically enabled, and several native values come from **one Hyperliquid source group**, not independent sources.

### Phase 15.3 — Live Markets terminal

The Markets page now includes an **independent Live Market Intelligence view** alongside the original Operational Market view.

A visitor can select BTC, ETH, or SOL for observation without changing the strategy's trading market. The live view includes:

- A selected-market overview and read-only price history.
- A native order-book display and spread information.
- Mark price, oracle price, funding, and open-interest context.
- Source and provider-health information with timestamps.
- Visible connecting, stale, unavailable, reconnecting, and recovery states.
- Layouts checked on desktop, tablet, and mobile sizes.

This workspace can still show a useful disabled/unavailable state even when the original operational terminal is not connected.

### Phase 15.4 — Market vs Research Comparison and Explainability

HyperAMM can now show **actual observed market evidence next to a completed hypothetical PAPER simulation** for the same selected market.

For example, a user can inspect a BTC order-book midpoint observed by the read-only service and compare it with the midpoint assumed by a completed BTC research scenario. Where the evidence supports it, the interface also shows differences in bid/ask prices, spread, funding, and visible book depth.

The comparison explains which numbers can be compared, which are missing, and how the results were produced. Existing simulation performance, including PAPER profit and loss, remains clearly labeled **hypothetical**.

These numbers are not necessarily from the same point in time. A live snapshot compared with an older synthetic scenario is **not** a matched historical backtest, proof that the strategy would have filled, or evidence of realized profit.

Research results submitted by the browser are structurally checked but are **not authenticated proof of a previous server-run simulation**. The comparison feature is computational and does not automatically optimize, trade, or apply new strategy settings.

### Phase 15.5A/B — Security, regression and SDK lifecycle (merged)

PRs [#54](https://github.com/btorressz/hyperamm/pull/54) and [#55](https://github.com/btorressz/hyperamm/pull/55) merged local/API security, lifecycle, stream integrity, recovery and observation hardening. PR #55 reported **1,916 backend, 652 frontend and 47 Chromium tests/workflows passed**, but **genuine permitted Hyperliquid delivery, independent macOS, and long-lived venue soak remain open**. The combined Phase 15 acceptance is *not* complete; see [Phase 15.5B](docs/PHASE155B_ACCEPTANCE.md).

## What is different in the terminal today?

The original twelve-page navigation remains. Inside the **Markets** page, users now have three distinct ways to inspect information:

1. **Operational Market:** The existing strategy-facing market and quote evidence.
2. **Live Market Intelligence:** Independent read-only BTC/ETH/SOL exchange observations, if available and enabled.
3. **Market vs Research:** A frozen comparison between a selected market observation and a separately completed PAPER simulation.

The **Simulation & Optimization** page now also includes Phase 16.4 Historical Replay Studio, where previously admitted local BTC/ETH/SOL histories can be replayed into independent PAPER segments and examined through chart, order book and execution-comparison views. The **Vault** page remains a separate accounting/research-configuration interface. None of these browser selections grant operational trading authority.

## Testing and development status (updated November 5)

These are historical per-PR results, not a fresh independent test run:

| Milestone | Recorded results | Caveat |
| --- | --- | --- |
| [15.5A · PR #54](https://github.com/btorressz/hyperamm/pull/54) | 1,822 backend + 641 frontend; 28 Chromium workflows; 7 real Redis checks | Offline fixtures; venue/macOS verification open |
| [15.5B · PR #55](https://github.com/btorressz/hyperamm/pull/55) | 1,916 backend + 652 frontend; 47 Chromium workflows | Genuine SDK metadata proxy-blocked |
| [16.1B · PR #57](https://github.com/btorressz/hyperamm/pull/57) | 146 focused passes; full backend 2,058 passed / 3 failed / 1 skipped | Same 3 static documentation failures on untouched base |
| [16.2 · PR #58](https://github.com/btorressz/hyperamm/pull/58) | 205 focused passes; 2,102 full backend passed / 3 failed / 1 skipped | Same baseline failures; no licensed native history proof |
| [16.3 · PR #59](https://github.com/btorressz/hyperamm/pull/59) | 376 focused passes; 2,244 full backend passed / 3 failed / 1 skipped | Same static failures; fills hypothetical |
| [16.4 · PR #60](https://github.com/btorressz/hyperamm/pull/60) | Tests added; **native and Chromium suites not executed by author** | Compilation, backend, browser and operational isolation acceptance open |

The three pre-existing full-backend failures concern static scans of unchanged `docs/PHASE155B_ACCEPTANCE.md`; one optional ML/scikit-learn test skipped. **The full backend suite was not green.** Phase 16.4 still requires actual Python/Node tests, TypeScript/Vite, browser replay/segment/error cases and operational strategy/risk/signer isolation. See [16.4 acceptance](docs/PHASE164_ACCEPTANCE.md).

## What HyperAMM did not claim in the November 5 snapshot

These are historical statements; Phase 17 portfolio PAPER research has since shipped, but it still is not live multi-market execution.

- **No production-mainnet execution.** Guarded TESTNET code and PAPER tests are not proof of completed signed venue acceptance.
- **No unrestricted public or multi-user deployment.** The current application is designed for local, single-operator research. Loopback and CORS checks are not user authentication.
- **No guaranteed live external data.** Genuine Hyperliquid REST/WebSocket connection, reconnect/soak behavior, and permitted provider access must be verified separately from fixtures.
- **No continuously authenticated market-history database.** Operational/Phase 15 histories and optional Redis caches are bounded/ephemeral. Phase 16 separately persists deliberately admitted historical research files in an owner-only POSIX vault, without automatic full-market capture, exchange authenticity or licensed data guarantees.
- **No real or automatically trusted research profits.** Simulated fills, funding, returns and comparisons remain hypothetical and limited by their inputs.
- **No autonomous ML trading.** Predictive models remain SHADOW research, not final quote authority.
- **No simultaneous BTC/ETH/SOL portfolio execution or shared-capital portfolio engine.** Phase 16 *does* implement deterministic single-market historical replay and a React Replay Studio; Phase 17 shared-capital portfolio research remains future work.
- **No Pyth integration or added execution signing authority.** The provider and risk-authority boundaries remain as documented.

An external venue connection may also be unavailable depending on configuration, geographic restrictions, or applicable data-access terms. The project does not offer a workaround for venue restrictions.

## Updated short description

**HyperAMM is an open-source Hyperliquid virtual AMM/CLOB market-making and quantitative PAPER research platform built with Python/FastAPI and React/TypeScript. It combines adaptive liquidity modeling, deterministic risk/final authorization, supervisory agents, accounting, scenario simulation, read-only BTC/ETH/SOL market intelligence and bounded historical evidence import, replay, modeled execution sensitivity and an integrated Historical Replay Studio.**

HyperAMM remains a **local research system**, not a production-mainnet trading service. Its strongest engineering distinction is that strategies, agents, and research can provide information or proposals while separate deterministic checks retain control over executable orders.

## Further reading

- [Full dated changelog](CHANGELOG.md) — all merged PRs and what they changed.
- [Roadmap](docs/ROADMAP.md) — implementation history, remaining phases, and acceptance gates.
- [Codebase guide](CODEBASE.md) — where backend/frontend features live and how the pieces connect.
- [Architecture](docs/ARCHITECTURE.md) — how information moves from market data to strategy, risk, execution, and accounting.
- [Audit 1.0](AUDIT_REPORT_1.0.md) and [Audit 2.0](AUDIT_REPORT_2.0.md) — reviewed limitations and hardening findings.



## Historical Phase 15.5B — October 29, 2026 update

Phase 15.5A merged in PR #54. Phase 15.5B now hardens the independent public
BTC/ETH/SOL observation layer and has Linux offline acceptance: 1916 backend and
652 frontend tests pass, 47 actual Chromium workflows pass, and a short bounded
fake-SDK soak completed without owned resource leaks. One genuine venue metadata
attempt was blocked by the Cloud proxy; macOS/local/Replit and long venue soak
remain unverified. This does not grant trading readiness or complete Phase 15.
See [the new acceptance report](docs/PHASE155B_ACCEPTANCE.md).

## Phase 16.1A–16.4 — Historical Replay & PAPER Execution Research (November 5, 2026)

Phase 16 adds a **new research evidence path** to HyperAMM—not a new exchange broker, an automatic historical market collector, a second simulation engine or portfolio-scale live trading.

### 16.1A/B — Immutable historical evidence and secure local storage

Frozen `phase16-replay-v1` contracts in `backend/app/research_replay/models.py` and `provenance.py` capture BTC/ETH/SOL L2 and perpetual-context observations, ordered receipts, observer generations, explicit gaps, recorded-native versus synthetic labels, and SHA-256 fingerprints. `validation.py` / `importers.py` accept bounded, operator-asserted permitted local JSON; `storage.py` provides an owner-only POSIX vault with atomic no-clobber publication, locks and revalidation. There is **no browser upload, licensed-history downloader or authenticated source attestation**. Data rights, source identity and native timestamp labeling are user assertions.

### 16.2 — Deterministic receipt-order replay

`research_replay/adapter.py`, `runner.py` and `contracts.py` reuse the same one-slot `SimulationExecutor`, `SimulationEngine`, PAPER execution, risk authorization and accounting. Receipt batches preserve sequence and original evidence, missing L2/mark/oracle/funding/OI is not fabricated, and gaps/observer resets/unavailable frames create independent segments with fresh state. Results retain source/model/configuration/fill metrics and archived traces with fingerprints. There is **no continuous PnL or return across declared gaps**.

### 16.3 — Bounded simulated execution sensitivities

Frozen `phase163-v1` assumptions optionally model order/cancel latency, adverse slippage, retained-depth traversal, participation and partial fills, while retaining the existing crossing-only baseline. Separate baseline/modeled PAPER runs within each historical segment produce backend-computed PnL/fill-count deltas. These numbers **are not authenticated actual fills, hidden liquidity, queue priority, network delays or trading forecasts**.

### 16.4 — Historical Replay Studio

Within the **Simulation & Optimization** React page, the merged `components/replay/` workspace selects previously admitted datasets, displays source/receipt-time provenance, provides bounded replay/execution settings, navigates independent frame timelines, renders observed L2/mark/oracle and PAPER segment metrics and shows backend-calculated baseline-versus-modeled results. React playback is **display navigation only**; it never submits a trade. The existing charting library, state architecture and one worker are reused.

To use the optional studio, an operator pre-provisions a trusted owner-only local POSIX vault and sets `HISTORICAL_REPLAY_ROOT=/absolute/trusted/path` in backend configuration, then explicitly imports/adopts a permitted JSON dataset through the existing Python importer and `HistoricalStorage`. If no root is configured the historical endpoints return 503; busy research returns 429, and rejected evidence 422. Merely configuring the path does not create an authenticated market history or load data.

**Acceptance:** Phase 16.4 [PR #60](https://github.com/btorressz/hyperamm/pull/60) is merged, but native backend/frontend tests, TypeScript/build and Chromium were **not executed in its implementation environment**. Do not report this milestone as independently accepted. See [Phase 16.4 acceptance plan](docs/PHASE164_ACCEPTANCE.md).

### Remaining research roadmap (historical November 5 plan)

These were future plans at the time; Phases 16.5–17 have since shipped. Refer to the current status above.

- Phase 16.5 — Scenario versus historical replay comparison and explainability (**planned**).
- Phase 16.6 — Regression, security and cross-platform/live-permission acceptance (**planned**).
- Phase 17 — BTC/ETH/SOL shared-capital multi-market portfolio research (**planned**, not currently executable).

The Phase 15 read-only observer remains separate from Phase 16 stored replay; neither one changes the operational strategy's selected market, risk, signer, orders or capital. See [CODEBASE.md](CODEBASE.md), [CHANGELOG.md](CHANGELOG.md), [README.md](README.md), and [Phase 16.2](docs/PHASE162_ACCEPTANCE.md) / [16.3](docs/PHASE163_ACCEPTANCE.md) / [16.4](docs/PHASE164_ACCEPTANCE.md) documentation.
