# Phase 19.0 — Durable State Architecture, Contracts & Threat Model

> **Phase 19.5 review.** Each failed store retains its own diagnostics. Startup excludes overlapping domains before opening their owners. The offline barrier still captures all configured domains together. Recovery during loss of an original volume uses a separately sealed copy. Recovered market metadata stays offline. [Cross-store acceptance](PHASE19_ACCEPTANCE.md)

> **Phase 19.4 implementation.** Coordinated offline backup holds all configured store leases before capture. Verified staging and recovered read-only inspection preserve the three independent store contracts. Multi-root promotion is deferred. [Operator runbook](PHASE19_RECOVERY_RUNBOOK.md) · [Acceptance](PHASE19_4_ACCEPTANCE.md)

> **Phase 19.3 · merged in PR #113.** The Phase 16 vault retains its original dataset schema and bodies. New admissions publish a required manifest, and operators can explicitly add one to legacy data. The Replay catalog exposes local integrity under the existing read-only boundary. [Implementation and acceptance](PHASE19_3_ACCEPTANCE.md)

> **December 25, 2026 update.** [Phase 19.1 implementation and acceptance](PHASE19_1_ACCEPTANCE.md) covers the opt-in local research journal and historical receipt reader. The [Phase 19.2 review candidate](PHASE19_2_ACCEPTANCE.md) adds a separate venue-intent store and unsigned reconciliation. The original Phase 19.0 design record follows.

**Status:** architecture-only candidate for independent review. **No durable writer, reader, migration, API, UI, signing or runtime integration is implemented by 19.0.**

**Scope:** P0 local durable research lifecycle, recovery, and deployment foundation, ahead of Phases 19.1–19.5. This document describes a proposed implementation and its acceptance gates, **not** claims about current crash recovery.

**Repository basis:** `btorressz/hyperamm`, `main` at `02c111141235a7bbb50549eff159e681b33bfc82` (reviewed December 21, 2026), after Phase 18.7F and Audit 4.0H-A–D, through PR #109. [Roadmap](ROADMAP.md) · [Phase 18.7 acceptance](PHASE18_7_FINAL_ACCEPTANCE.md) · [Audit 4.0H-B](AUDIT4_HB_ACCEPTANCE.md) · [Audit 4.0H-D](AUDIT4_HD_ACCEPTANCE.md) · [Storage ADR](PHASE19_STORAGE_DECISION.md).

## 1. Decision summary and strict safety boundary

Use a **small, independent local transactional journal** for job/intent transitions; keep large, immutable research evidence in an **owner-only POSIX content store**, building on `HistoricalStorage`. Favor SQLite with WAL for the journal **only if** Phase 19.1/19.2 verification establishes that local-disk fsync, locking, backup, directory ownership, schema compatibility and crash recovery work on the supported deployment. Never use Redis, UI state, log entries, the terminal's bounded in-memory history, or a content hash as authoritative recovered account state.

A persisted record means *evidence of a prior local decision*, not an instruction to restart work. The existing `SimulationExecutor` stays the sole serialized research worker. Its currently shielded execution can continue after a client disconnect; a canceled HTTP task is **not** proof of canceled worker computation. The guarded `HyperliquidTestnetExecutionAdapter` is currently **fail-closed for TESTNET** because no qualified same-network operational market-data source has been accepted. These contracts do not change that. Phase 22 retains real signed integration and venue acceptance; Phase 19.2 only exercises unsigned fixture reconciliation.

This phase adds only:

- `backend/app/recovery/contracts.py`: passive, strict, immutable Pydantic v1 contracts with legal state-transition validators.
- `backend/app/recovery/__init__.py`: no registration or side effects.
- `backend/tests/test_phase190_contracts.py`: deterministic contracts and adversarial transition coverage.
- This architecture report and the separate storage decision record.

There are no changes to existing API routes, application lifecycle, `OrderManager`, accounting, frontend, deployment configuration, funding, curves, agents or signing. **19.0 local contract acceptance does not satisfy 19.1–19.5 implementation acceptance.**

## 2. Repository reality and ownership map

| Current owner | Observed behavior / limitation | Phase 19 reuse |
| --- | --- | --- |
| `app/simulation/executor.py` | One lifespan-owned `ThreadPoolExecutor(max_workers=1)` for all mutating research, two bounded preflight threads; completion callback releases busy state only on real worker completion; shutdown drains work. No durable per-run journal. | Wrap admission, worker start and accepted receipt publication in a journal; **do not** clone an executor or infer job end from HTTP cancellation. |
| `app/api/simulation.py`, `app/api/market_universe.py` | Scenario, optimizer and Generalized PAPER endpoints validate bound results; generalized PAPER uses off-loop preflight and source/catalog rechecks. Accepted results can be kept in frontend memory, not across backend restart. | Persist validated, server-owned completed result receipts once the full response is accepted; preserve current eligibility and one-job admission. |
| `app/api/historical_replay.py`, `app/portfolio_research/*`, `app/api/portfolio_research.py` | Replay uses admitted local evidence; portfolio computes native BTC/ETH/SOL PAPER scenarios with sealed economic receipts. Routes share the research executor. | Store immutable accepted receipts and transition facts without changing their Decimal math or cross-leg fingerprints. |
| `app/research_replay/storage.py` | Owner-only POSIX root, pinned directory, `flock`, bounded 256 datasets, no-clobber publish, `fsync`, canonical readback; no overwrite/delete API. | Reuse its trusted local storage primitives and validated imported datasets, but do **not** mutate its existing dataset serialization or assume a SQLite DB is interchangeable. |
| `app/execution/order_manager.py`, `app/execution/hyperliquid.py`, `app/execution/venue_inventory.py` | Current `StrategyOrder` history and uncertainty pins are process-local. H-B validates account-wide open inventory and quarantines unmanaged orders; unmatched historical fills/ownership after restart cannot be fully recovered. The adapter rejects new signed TESTNET sends. | Design append-only intent and reconciliation states, using **read-only unsigned fixtures** until separate signed acceptance; unknown account exposure must never become an empty account by absence of local memory. |
| `app/accounting/service.py`, `app/accounting/ledger.py`, `app/accounting/models.py` | PAPER ledger/event fingerprints, capital and consistency checks exist; account snapshots and venue-completeness truth do not become durable automatically. | Bind receipt/intent references to immutable ledger economics; no direct state injection into restored accounting in 19.0. |
| `app/terminal/*`, `app/infrastructure/redis.py`, `app/infrastructure/terminal_transport.py` | Terminal history is bounded/current-session. Optional Redis transport and research coordination are not durable authoritative order/account stores. | Keep ephemeral; expose provenance of *recovered read-only* state later, never use transport cache for financial authorization. |
| `app/main.py`, `app/runtime.py` | One FastAPI lifespan builds source owners, executor, runtime; ordered shutdown drains resources; runtime source and session identity separate from read-only explorer. | Introduce future startup gate **before** enabling operator controls and future drain/backup sequence; do not alter lifespan in 19.0. |
| `frontend/src/components/simulation/GeneralizedPaper.tsx`, `frontend/src/pages/Simulation.tsx`, `frontend/src/pages/PortfolioResearch.tsx`, `frontend/src/pages/Settings.tsx`, `frontend/src/pages/Logs.tsx` | Results and status presently use in-memory React component/store retention, including H-A result preservation through catalog expiry; no backend restart restore. | Future read-only result restoration/status UI. No frontend work in 19.0. |

### 2.1 Data classification (explicit trust tiers)

| Tier | Examples | Required durability | Can authorize venue operations? |
| --- | --- | --- | --- |
| **Authoritative intent / uncertainty evidence** | Guarded `TESTNET` create/cancel intent, account binding fingerprint, `MAY_HAVE_SENT`, unknown order, venue response/fill references, reconciliation gate | Transactional local journal with crash barriers, retention and independent venue revalidation | **No**. A record is *not* authorization; current source, risk, account and FinalQuoteAuthorization remain mandatory. |
| **Immutable accepted research output** | Completed PAPER, replay or native portfolio result with full validated receipt, source/proposal and financial fingerprints | Atomic immutable content commit plus transactional index/pointer | **No**. Historical evidence only. |
| **Historical admitted dataset** | Phase 16 JSON imported L2/perp context and provenance | Existing owner-only validated HistoricalStorage, optional versioned manifests | **No**. User-declared rights/source are not exchange proof. |
| **Current operational finance/account state** | In-memory ledger, reservations, account margins and live uncertainty | Only independently reconciled events and validated ledgers may be used to reconstruct **read-only** state; signed path blocked until separately accepted | **Not from persisted copies alone.** |
| **Ephemeral/cache/display** | SDK WebSocket/L2 snapshots, local receipt age, advisory cache, selected Explorer page, terminal WebSocket, Redis relay, queued preflight, React state | No recovery requirement; revalidate/refetch after restart | **No**. |

## 3. Contract inventory: v1, immutable, no runtime hooks

Source: [`backend/app/recovery/contracts.py`](../backend/app/recovery/contracts.py). The v1 definitions are intentionally standalone and frozen/strict (`extra="forbid"`, `validate_default=True`, revalidated Pydantic instances). All fingerprints are 64 lowercase hexadecimal characters. IDs are bounded opaque keys, **never filesystem paths, secrets, user credentials or proof of ownership**. Datetimes must be offset-aware. JSON round trips and the narrow valid/invalid state matrix are tested.

### 3.1 Research receipt pointer — `phase19-research-receipt-v1`

Fields: `job_id`, one of the current **mutating** research executor operations, `request_fingerprint`, `result_fingerprint`, `canonical_body_sha256`, `receipt_id`, bounded `receipt_size_bytes` (at most 32 MiB in this proposed v1 envelope), `accepted_at`, `committed_at`, optional catalog/source fingerprints, plus strict `read_only=true`, `execution_eligible=false`, `authority="NONE"`.

A pointer is **not a completed result by itself**. The Phase 19.1 writer must re-parse the *full result into its existing versioned domain model* and verify its canonical bytes, result fingerprint, proposition/market/source bindings and receipt length before an atomic commit. Reading later must repeat verification. A SHA-256 integrity digest is not an exchange signature or provenance/license proof. A committed receipt may remain available when the original market catalog has expired; future new admissions may not reuse that expired authority.

### 3.2 Research job transition — `phase19-research-job-v1`

Includes `job_id`, operation, request fingerprint, per-job `revision`, previous/current states, event time and an optional *committed* receipt pointer. **Only `COMPLETED` can carry a pointer**, and its receipt identity/operation/request bind back to the transition. `COMPLETED` must be journaled *after* immutable receipt commit and readback verification. Replays require a new job ID and new explicit acceptance; they do not mutate a terminated job to `RUNNING`.

| From | Permitted transitions | Meaning / safety note |
| --- | --- | --- |
| `None` | `PREPARED` | Admitted local descriptor only; revision 1, not yet executed. |
| `PREPARED` | `RUNNING`, `CANCELED`, `UNVERIFIABLE` | A prepared job may cancel before worker admission; inconsistent input is unverifiable. |
| `RUNNING` | `COMPLETED`, `INTERRUPTED`, `UNVERIFIABLE` | A canceled HTTP awaiter **does not** change this state while the worker remains active. |
| `COMPLETED` | `UNVERIFIABLE` | Integrity failure can withdraw *readability*, not rewrite old completed evidence. |
| `INTERRUPTED` | `REPLAYABLE`, `UNVERIFIABLE`, `CANCELED` | REPLAYABLE only after isolated source/worker checks and explicit new-run decision. |
| `REPLAYABLE` | `UNVERIFIABLE` | No implicit replay or transition to running in the same job. |
| `UNVERIFIABLE`, `CANCELED` | none | Terminal evidence of uncertainty or cancellation, not execution authority. |

`validate_research_history` checks a single job's contiguous revisions, stable operation/request identity, nonregressing time and legal state links. **The future store** must atomically append events and independently verify receipt contents; tests here validate contracts only.

### 3.3 Venue intent transition — `phase19-intent-journal-v1`

The contract is explicitly **Hyperliquid native Core TESTNET only**: no Mainnet, HIP-3, other account/network or signing expansion. Contains bounded `journal_id`, global `journal_sequence`, `previous_journal_fingerprint`, `intent_id`, per-intent `revision`, previous/current states, receipt time, strict network/venue, Core market, *hashed* account identifier, client order ID, request/source fingerprints, evidence origin and optional venue evidence/order references. It has `authority="NONE"` and `read_only=true`; the model itself never calls venue, creates orders or clears quarantine.

- **Local send fence:** `PREPARED → MAY_HAVE_SENT` must commit and durably sync **before** invoking any future SDK call. A crash after this fence leaves uncertainty even if no packet went out.
- **Acknowledgment:** only SDK/venue-sourced evidence may move to `ACKNOWLEDGED`, `OPEN`, `PARTIALLY_FILLED`, `FILLED`, or `REJECTED`. This contract requires an evidence fingerprint; it does **not** independently authenticate the venue. 19.2 must bind such evidence to exact account/network/coin/order and source session via the actual fake/venue adapter boundary.
- **Cancel fence:** `OPEN/PARTIALLY_FILLED/ACKNOWLEDGED → CANCEL_PENDING → CANCEL_MAY_HAVE_SENT` before transmission. A cancel response alone is not sufficient to claim cleared exposure unless accepted venue inventory/status corroborates it.
- **Unknown:** `MAY_HAVE_SENT`, cancel uncertainty, contradicted/missing venue evidence and account inventory failures must become `UNKNOWN`/BLOCKED, never automatically retried or silently cleared. Reconciliation of an UNKNOWN record needs independent qualified venue evidence, not operator acknowledgment alone.
- **Terminal:** `FILLED`, `CANCELLED`, `REJECTED` have no further transitions for the same intent. A replacement is a **new intent** with its own stable ID, linked to earlier evidence by the future journal owner.
- **No exact-once network guarantee:** repeated delivery, lost responses, crashed requests and external fills can happen. The design aims for atomic local decision records, idempotent *local* commits and detectably uncertain external effects—not magical exactly-once orders.

`validate_intent_history` verifies an individual intent's stable request/account/market binding, contiguous revisions, strictly increasing global journal sequence **within that intent's events**, state linkage and nonregressing time. Only the future journal writer can verify the **complete global** journal sequence/hash chain, unique IDs, account inventory, completeness and durable fsync. The model itself cannot prove that a fingerprint matches real venue bytes. Existing audit H-B signed TESTNET gate remains blocked.

### 3.4 Manifest — `phase19-journal-manifest-v1`

A minimal schema revision 1 claim for `journal_id`, TESTNET network, account fingerprint, creation time, last sequence, last entry fingerprint, and `clean_local_shutdown`. A zero-length journal uses sequence 0 and the all-zero genesis fingerprint. **A clean-local-shutdown bit is never authoritative proof of no venue orders, no missing fills or safe trading.** The future startup gate must re-read and verify the actual journal and venue inventory independently.

### 3.5 Persisted relational schema *proposal* (not implemented)

```text
journal_manifest(journal_id PK, schema_revision, network, account_fingerprint,
                 created_at, last_sequence, last_entry_fingerprint, clean_local_shutdown)
research_jobs(job_id PK, operation, request_fingerprint, current_revision, state,
              updated_at, current_receipt_id NULL)
research_job_events(job_id, revision, previous_state, state, at, receipt_id NULL,
                    event_bytes_sha256, UNIQUE(job_id, revision))
research_receipts(receipt_id PK, job_id, canonical_body_sha256, result_fingerprint,
                  source_fingerprint NULL, bytes, immutable_content_name, committed_at)
venue_intent_events(journal_id, journal_sequence PK, intent_id, revision,
                    prior_state, state, network, market, account_fingerprint, client_order_id,
                    request_fingerprint, origin, venue_evidence_fingerprint NULL,
                    previous_entry_fingerprint, row_fingerprint,
                    UNIQUE(journal_id, intent_id, revision))
recovery_reviews(id PK, startup_id, scope, disposition, evidence_fingerprint,
                 created_at, resolved_at NULL)  # read-only operator diagnosis only
```

These are illustrative entities, **not executed DDL**. A final schema must avoid duplicated mutable truth: append-only events are primary; materialized current state is a derived index, rebuildable and checked on read. Large result/dataset bytes belong in the owner-only content store, not in a multi-MiB journal row. Prefix/schema version changes must be additive and explicit, not implicit automatic coercion or `model_copy` trust.

## 4. Crash/restart and evidence barrier matrix

| Crash / failure point | Durable fact that may exist | Safe recovery decision | Phase owner |
| --- | --- | --- | --- |
| Before journal root/manifest is validated | None/unknown | `BLOCKED`; no venue start, report incompatible/missing journal. Research runs remain unavailable until vetted initialization. | 19.2/19.4 |
| Research request before `PREPARED` commit | No known job | Do not invent completion; explicit resubmit is a **new** job. | 19.1 |
| Research `PREPARED` committed, before worker starts | PREPARED | Can mark CANCELED after proving worker did not start; never infer it ran. | 19.1 |
| Worker running, HTTP client disconnects | RUNNING | Keep in RUNNING until actual worker callback finishes; no duplicate job. | 19.1 |
| Process crash mid-PAPER / replay / portfolio computation | RUNNING without accepted receipt | On restart classify INTERRUPTED; never automatically restart, or call it completed. | 19.1 |
| Computation finished but before immutable bytes commit | RUNNING; perhaps orphan staging | Discard/inspect orphan under bounded lock, mark INTERRUPTED/UNVERIFIABLE; no completed receipt. | 19.1/19.3 |
| Immutable receipt published, before index/job COMMITTED | Valid orphan receipt | Verify and quarantine orphan; do **not** mark completed until index and binding are confirmed under an explicit recovery protocol. | 19.1 |
| Job index `COMPLETED` but body missing/corrupt | Inconsistent record | UNVERIFIABLE; never show financial result as accepted or autorun again. | 19.1/19.3 |
| User reopens a completed research result after original catalog expires | Immutable verified receipt | Display historical READ-ONLY captured result; new work requires current admission. | 19.1/19.4 |
| TESTNET intent before local PREPARED commit | No committed intent | No network call permitted. Keep TESTNET disabled. | 19.2 |
| `MAY_HAVE_SENT` synced, crash before SDK invocation | Unknown whether remote call happened | Quarantine UNKNOWN; never blindly replay. | 19.2 |
| SDK request sent, reply lost or timeout | MAY_HAVE_SENT / UNKNOWN | Read entire applicable account inventory + order/fill history; no new risk until independently resolved. | 19.2 / signed in 22 |
| SDK acknowledged, crash before event commit | May-have-sent local record only | Quarantine, reconcile; **do not** create duplicate order. | 19.2 |
| Cancel fence synced, crash during send / no status | CANCEL_MAY_HAVE_SENT | Quarantine; do not treat as canceled; safe risk reduction only where ownership/evidence permits. | 19.2 |
| Venue order disappeared but fee/fill history not recoverable | OPEN/UNKNOWN possibly stale | Keep accounting/exposure unknown, reject new action; absence from open-order list alone not proof of terminal economics. | 19.2 / 22 |
| One record missing, duplicate sequence, corrupt tail or foreign account | Invalid chain | STOP loading; fail closed, no truncation-to-success or silent auto-repair; preserve read-only evidence for forensics. | 19.2/19.5 |
| SQLite WAL checkpoint/power loss or local disk full | Possibly incomplete last transaction | Verify transactional commit, integrity, content/index agreement, manifest and readback; otherwise BLOCKED. | 19.1/19.2/19.5 |
| Schema downgrade/upgrade mismatch | Incompatible journal | Refuse write/open; backup and staged migration. No auto-coercion of authority. | 19.3/19.4 |
| Optional Redis absent, Hyperliquid public 429, browser WS stale | Ephemeral source lost | Do not infer durable state from cache; show stale/blocked, preserve immutable receipts. | 19.4/19.5 |
| Cleanup or shutdown partially fails | Session owner uncertain | Retire process/session authority; record incomplete drain; restart into review/blocked until verified. | 19.4/19.5 |

## 5. Security, threat model and non-goals

**Local trust assumptions:** one trusted OS user; loopback FastAPI/React; pre-provisioned owner-only local POSIX directory; honest app process and approved SDK; bounded untrusted provider/JSON data; potentially malicious web pages or external callers; crash, kill -9, power loss and I/O errors. Local filesystem/same-user compromise is **out of scope for cryptographic provenance**; an adversary with write access as the owner can rewrite hashes and journal content. Shared/network drives, cloud-mounted database files and multi-instance concurrent writers are unsupported until separately verified.

**Controls to enforce in 19.1–19.5:**

1. Owner-only file/parent permissions (0700 directories, 0600 files), trusted absolute roots, no symlink traversal or relative path injection, inode/ownership checks and local disk requirements.
2. Single writer per database/store; validate runtime/session ownership, lock and journal generation; never claim cross-process safety from a per-process `asyncio.Lock`.
3. Pydantic strict version/format/length checks and domain revalidation after deserialization; no arbitrary model imports or Python pickle.
4. Transactional commit before external-side-effect fence; fsync and orderly WAL/backup checkpoint without false promises under failing hardware. Crash in ambiguous window is UNKNOWN.
5. Bounded record counts, payload lengths, queue sizes, retention, migration steps and recovery scan time. Reject over-capacity rather than truncating authoritative state.
6. No private keys, seed phrases, signed transaction payloads, auth headers, wallet sessions, access tokens, raw home-directory paths, PII or full provider request bodies in journals/diagnostics/backups.
7. Account identity stored only as bound fingerprint; actual locally configured signer/account must be independently reverified at venue integration, never recovered from a digest or browser field.
8. No automatic conversion of `UNKNOWN`/`UNVERIFIABLE` into `VERIFIED`/`COMPLETED`; no manual force-clear of active unmanaged exposure.
9. No cache freshness promotion: SOURCE_CLOCK vs LOCAL_RECEIPT, catalog generation and venue account session cannot be reconstructed from elapsed wall time alone.
10. No signing authorization implied by journal state. H-B's TESTNET denial remains until separately reviewed qualified TESTNET feed, account/nonce protection and real signed acceptance in Phase 22.
11. Backups remain owner-only, exclude credentials and are restored into a **read-only verification mode** first. A backup from another network/account/store fails closed.
12. Explicit retention and privacy policy: research receipts bounded by per-store file count/byte quota; historic authoritative venue intent and unresolved evidence cannot be pruned merely due to age. Purge only after separately verified terminal lifecycle and audited operator policy.

**Not done in 19.0:** no SQLite database, no ALTER TABLE, no filesystem writes, no migrations, no automatic recovery, no new scheduler, no SDK integration, no trade authorization changes, no frontend page, no CI, no deployment, no live signed TESTNET/Mainnet, no multi-tenant access, no guarantee of exchange-authenticated data or income.

## 6. Proposed consistency and lifecycle protocol (19.1/19.2 design)

1. **Initialization:** acquire local exclusive store ownership; verify owner-only path and SQLite header/schema; validate journal manifest, global append chain, per-intent revisions and receipt content bindings. Missing foreign or corrupt authoritative state blocks operational readiness. An empty store does not prove an empty venue account.
2. **Research run:** after ordinary PAPER admission, record PREPARED with input fingerprints; record RUNNING only after actual one-slot worker ownership; never add a second worker. After computation, validate existing result model, canonicalize and atomically publish immutable body, verify readback, then in one local transaction bind committed pointer and record COMPLETED. Only then return a durable completion claim. Interrupted/failed commits remain noncompleted. Explicit replay creates a new job ID with new current admission.
3. **Operational intent (future unsigned fixture only):** append PREPARED; append and fsync MAY_HAVE_SENT before touching SDK; after response append venue evidence/status. For cancellation append CANCEL_PENDING and durable CANCEL_MAY_HAVE_SENT before external cancel. On crash/timeout/ambiguous venue status, block and preserve uncertainty. The account-wide inventory reader is necessary but not enough to recover historical terminal fills.
4. **Startup gate:** validated local journal is *necessary*, **not sufficient**, for possible signed readiness. Require qualified current TESTNET source, exact account/network/market binding, independently checked venue inventory/status/fills, capital/accounting verification, RiskFirewall and FinalQuoteAuthorization. These actual signed gates remain unimplemented/blocked by design.
5. **Shutdown:** prevent new admissions, drain current worker, attempt safe SDK shutdown, checkpoint persistent state, verify ownership and record local shutdown status. A clean flag does not reopen execution without independent checks.
6. **Audit:** store hashes allow detection of accidental alteration but not trusted attestation. Preserve redacted recovery diagnostic codes and small immutable source pointers, not live account credentials or raw provider payloads.

**Transaction ordering note:** SQLite cannot atomically commit an external POSIX file publication and a SQL transaction. The design explicitly handles valid orphan files or index-without-file states as review-required, rather than claiming cross-resource atomicity. SQLite cannot atomically commit an exchange call. Only local durable effects can approach exactly-once under unique IDs and verified transactions.

## 7. Storage decision and migration policy

**Provisional choice:** SQLite 3 with WAL and `synchronous=FULL` on validated **local** POSIX storage for a bounded single-process transactional journal, coupled with the existing immutable file vault for larger research receipts. See [storage decision record](PHASE19_STORAGE_DECISION.md) for alternatives, validation gates, downgrade/rollback and failure policy. This is a **design proposal**, not a newly added dependency, DB connection, migration or deployment permission.

**Migration architecture:** `schema_revision=1` is explicit. Open unknown/newer schema in read-only inspection or fail closed; backup/checksum before staging v2; run migration on a copy, compare source/target signed-off lifecycle and content hash sets; atomically switch only after fsync and readback; never rewrite old journal events in place. No direct downgrade if a newer writer has emitted states not understood by v1. Retain evidence and provide operator rollback to the backed-up copy, still in blocked verification mode.

## 8. Proposed future phase/PR handoff

| Subphase | Primary layer | REUSE | ENHANCE / ADD | Explicit acceptance |
| --- | --- | --- | --- | --- |
| **19.1 — Research jobs/results** | 85% backend / 15% frontend | Single executor, generalized PAPER/Replay/portfolio APIs, H-A result retention, source/fingerprint models | Implement owner-only content store + SQLite-backed immutable receipt index, job event transactions and validated read-only results API; small restore UX in existing Simulation/Results | Terminate process after worker completed, restart, validate body/financial fingerprint; crash before receipt/index commit never appears COMPLETED; no auto-replay. |
| **19.2 — Intent/account reconciliation journal** | 95% backend / 5% frontend | OrderManager, H-B full account inventory/quarantine and SDK lifecycle, accounting consistency | Implement append-only transactional intent fence, bounded order/fill references, global sequence/hash checks and blocked startup; expose read-only unresolved counts | Unsigned SDK fixtures crash before/after send/cancel, detect unknown orders; no double effect, no accidental cancel of unrelated orders, no TESTNET enablement. Independent security review mandatory. |
| **19.3 — Vault integrity/reproducibility** | 95% backend / 5% frontend | Existing 256-dataset POSIX vault, fingerprint/readback/importer validators | Versioned integrity manifests, explicit legacy validation and immutable metadata upgrades, bounded retention and source labels | Corrupt, missing or unsupported evidence fails closed. Original dataset IDs and hashes are preserved. Permitted use remains user asserted. |
| **19.4 — Upgrade/deployment/recovery UI** | 65% backend / 35% frontend | FastAPI lifespan, Settings/Logs/Simulation/Replay, terminal session identity | Local startup and safe drain, version-aware backup/restore with read-only verification; add small recovery status UX, no new route if existing workspaces suffice | Safe restart/rollback/upgrade and redacted operator report; no Start/Resume on stale or blocked recovery, Kill remains appropriately reachable. |
| **19.5 — Fault injection/final acceptance** | 90% backend / 10% frontend | Deterministic tests, existing browser acceptance, Audit 4.0H-A/B/C/D and financial probes | Subprocess kill-at-boundary matrix, migrations, Redis-off, disk-full, corrupt journal, provider 429, browser display regressions; docs and recovery runbook | Actual process restart, clean boundaries, no duplicate sends, financial byte parity, explicit remaining signed venue blockers; [final acceptance](PHASE19_ACCEPTANCE.md) created in that phase. |

Planned final exit docs: `docs/PHASE19_RECOVERY_RUNBOOK.md` and `docs/PHASE19_ACCEPTANCE.md`, to be written and validated when the implementation exists, not prematurely claimed in this architecture PR.

### Implementation sequencing

1. Approve this state-machine and storage ADR in **19.0**, then verify integration seams against HEAD before touching source owners.
2. Build **19.1** independently of TESTNET: immutable research receipt writer/readback, lifecycle events, negative crash tests and small UI.
3. Implement **19.2** as a separate high-risk unsigned PR with independent review, blocking all ambiguous venue states. It may share the validated store but never depend on active signing.
4. Implement **19.3** after the store manifest/binding stabilizes; may run in parallel with 19.2 **only after** schema ownership is fixed.
5. Implement **19.4** migration/backup/local restart and frontend status after 19.1–19.3 are integrated.
6. Run **19.5** independent failure injection and financial parity across all accepted paths, with no auto-merge or production claims.

## 9. Phase 19.0 acceptance checklist (design-only)

- [x] Inventoried actual research/execution/accounting/vault/terminal/runtime owners.
- [x] Added passive versioned job/receipt/venue-intent/manifest Pydantic contracts.
- [x] Specified legal transitions, explicit uncertainty, identity/fingerprint and timestamp constraints.
- [x] Specified crash windows, source trust tiers, retention and security boundary.
- [x] Proposed SQLite WAL vs owner-only POSIX store split without adding storage code.
- [x] Defined 19.1–19.5 REUSE / ENHANCE / ADD and hardening acceptance.
- [ ] Independent review of contract compatibility against full repository and current external environments.
- [ ] Full backend/frontend tests and real process/crash tests: **not executed for 19.0**; they are implementation gates in subsequent phases.
- [ ] Signed TESTNET and durable restart recovery: **BLOCKED / NOT IMPLEMENTED**.

The focused Phase 19.0 contract unit suite is the only local executable evidence supplied by this PR. Its results must not be presented as completed persistence, recovery or signed-venue acceptance.
