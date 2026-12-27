# Phase 19.2 — Durable intent and account reconciliation

Fetched and froze `main` at `28f65e828b97d431d5b06d8724cb995143ea6c8b`, the merge of [PR #111](https://github.com/btorressz/hyperamm/pull/111). The first-parent history also contains [PR #110](https://github.com/btorressz/hyperamm/pull/110), merge `a4207ade9848ac56b76df64460192a9202bb5d47`. This candidate covers local Linux storage and unsigned venue fixtures. Signed TESTNET source and actual private venue transport were **NOT RUN**. The operational source rejection remains in force.

## Ownership and scope

H-B checked account-wide open orders and quarantined unmatched inventory. A new process lost the local client ID, cancellation pins, and the evidence that a send might have crossed the transport boundary. Phase 19.2 retains those bindings in a separate, read-only recovery projection. An empty open-order response leaves a previously sent intent unresolved until a matching point-status record arrives.

| Change | Files and responsibilities |
| --- | --- |
| Reuse | `local_directory.py`, `recovery/files.py`, `recovery/contracts.py` for traversal, lease, publication and passive contracts. H-B's `venue_inventory.py` supplies account-wide scope parsing, venue economics, CLOID derivation and limits. |
| Enhance | The guarded adapter and fixture seam share the point-status parser and status mapping. Recovery retains cancellation and accounting pins in its own bounded projection. Main lifespan owns the optional lease. The existing risk GET adds redacted evidence. |
| Add | `recovery/venue_journal.py`, `venue_facts.py` and `venue_reconciliation.py` implement the store, normalized facts and standalone unsigned observation seam. `tests/phase192_process.py` owns the fake effects and subprocess boundaries. |

Recovered facts stay out of the production adapter's `OrderHistory`, the strategy's quote ladder and `AccountingService`. No production route calls the fixture seam. H-B's submit provenance rejection, owned cancellation and SDK teardown remain in place. RiskFirewall, FinalQuoteAuthorization and manual Kill continue to own their existing decisions. PAPER and research need no venue store.

## Local configuration and storage

`VENUE_INTENT_STORE_ROOT` defaults to unset. Use a dedicated, pre-provisioned, absolute mode-0700 Linux directory on approved local storage. Use a sibling directory for `RESEARCH_STORE_ROOT`. `VENUE_INTENT_ACCOUNT_FINGERPRINT` is the expected lowercase SHA-256 digest of the canonical tuple `("HYPERLIQUID", "TESTNET", lowercased_address)`, calculated by `venue_facts.account_fingerprint`. Set it from trusted local configuration. Pin the initialized manifest's 32-character lowercase hexadecimal journal ID in `VENUE_INTENT_JOURNAL_ID` to reject a different store even for the same account. A digest binds local evidence to its declared account. Account authentication remains a separate gate. The service opens an existing store for inspection. Explicit initialization of an empty directory is available to the trusted local writer used by the fixtures. A missing binding or uninitialized configured directory reports unavailable.

The venue store uses `venue.sqlite`, application ID `0x48564A31`, schema revision 1, and an independent `JournalManifest`. The research DB, application ID, schema, 256-job quota, ten operations and immutable receipt formats are separate. Both stores reuse descriptor-based traversal, the OS-level writer lease on the directory inode, private-file format checks and fsynced witness publication. Existing research history stays readable across independent venue faults.

- Linux local mount allowlist and mode checks reuse 19.1. Ancestors must be trusted and traversal rejects symlinks and parent escapes. Store files require mode 0600, one link and the effective UID. Startup rejects unexpected entries, a foreign application ID, unknown schema, wrong account or malformed database.
- SQLite uses WAL, synchronous FULL, a 250 ms busy timeout, strict tables, foreign keys, 4 KiB pages, exact schema comparison, integrity checks and a 32 MiB page/file bound. A checkpoint limits ordinary WAL growth beginning at 8 MiB. Startup checks WAL header, frame lengths, salts and rolling checksums before SQLite can ignore a broken tail. Checkpoint-on-close is disabled so a rejected store preserves its WAL.
- There are at most 512 distinct intents and 4,096 global records of at most 4,096 bytes each. Each record hashes canonical bytes including the previous event digest. Each intent has a contiguous revision. The same transaction appends the event and advances its SQL projection. The reader replays events, checks immutable bindings and reconstructs the projection, then compares it with the SQL index. There is no compaction or deletion. Capacity exhaustion blocks further appends.
- The fsynced head witness binds journal ID, account, schema, genesis, sequence and event fingerprint. The required witness is exact. A process killed between SQLite commit and witness publication produces an unavailable journal until separately reviewed. A fence in that window cannot have dispatched its effect. An unwitnessed response append also leaves the store blocked. The service keeps the artifacts and reports null counts when it cannot trust the chain.
- The hash chain and separate witness detect accidental corruption and inconsistent rollback. A trusted OS owner who can replace the store and witness together is outside the threat model. The durability evidence is for process death on the tested local storage.

## Write ordering and evidence

A normalized TESTNET/Core BTC, ETH or SOL intent binds client ID, derived CLOID, market, asset index, venue precision, side, price, original size, optional source digest, journal, account and lease generation. The store retains a request fingerprint, exact venue order ID once known, accepted cumulative fill, evidence origin, fingerprint and observation time. It stores neither raw SDK payloads nor signing material.

| Boundary | Durable behavior |
| --- | --- |
| Prepare | Append `PREPARED` before any attempt. A local discard may append `CANCELLED` only from `PREPARED`, with local origin and no venue identity or evidence. An inherited `PREPARED` cannot cross a send fence in a new lease generation. |
| Send | Commit and read back `MAY_HAVE_SENT`, sync and verify the head, then call the fake transport. Record a response as `ACKNOWLEDGED`. Open or terminal state requires independent evidence. Timeout/response loss leaves the fence in place. No effect retry follows a fence or commit failure. |
| Cancel | Record `CANCEL_PENDING`, then commit, witness and verify `CANCEL_MAY_HAVE_SENT` before fake cancellation. A cancel response alone leaves exposure pinned. An independently observed open remainder or partial fill retains the cancellation pin. Independent terminal status can clear the cancellation pin while leaving accounting work pending. |
| Replacement | No replacement is admitted through the unsigned transport fixture. Original terminal evidence, account/fill consumption and fresh quote authority are prerequisites for a distinct future intent. |
| Replay | Exact old evidence is idempotent. Conflicting evidence for the same observation clock, regressing fill size, a pre-fence status time and conflicting immutable IDs fail closed. |

Phase 19.0 transition v1 keeps its original edges. The store emits transition v2 for independently discovered external cancellation, partial fill while a cancel is pending, and re-observation of an open order in a fresh lease. These edges require independent evidence and do not represent a new send or cancel. All stored transitions still carry authority `NONE`.

## Independent inventory and accounting

The unsigned read seam uses H-B's Core/spot and named perp DEX sweep, up to 32 scopes and 1,999 open-order rows total. It also checks the fixture's independent per-scope counts and Core asset metadata. It allows at most 16 point-status reads per operation. Exact client ID/CLOID and OID, when available, must agree with market, side, limit price, original quantity, network, source and account. A bounded worker owns the fixture callback across waiter timeout and shutdown. SQLite write transactions contain no provider calls.

Unmanaged rows are quarantined separately by count and normalized inventory digest. An equal market, price or quantity does not create ownership. Missing CLOIDs cannot claim a durable intent even when an OID matches. A contradictory, malformed, rate-limited, timed out or truncated response leaves reconciliation unavailable. A missing or unverifiable point status leaves the intent pending. Open-order and terminal facts have monotonic fill quantities. A fresh observation expires after 10 seconds, on a later journal append, on a failed read or across lease generations.

The accepted fill quantity cannot prove individual fills, execution prices, fees, realized P&L, funding, positions, balances or withdrawable collateral. Fixture terminal evidence and observed fills retain pending accounting pins. A venue-confirmed terminal with zero reported fill also stays pinned pending independent accounting completeness. No PAPER ledger value is used to clear a venue pin. A qualified fill/fee/account consumption contract remains a gate for a later signed pathway.

## Operator status

`GET /api/v1/risk` adds `venue_intent_journal` under the existing local API boundary with `Cache-Control: no-store`. It returns configuration, startup recovery and integrity, account/source compatibility, unknown, unresolved, cancellation, pending accounting and unmanaged counts, historical inventory timestamps, freshness and a fixed reason. `last_verified_reconciliation_at` describes the latest complete order matching, including terminal checks where needed. It carries no account economic or signing authority. Fresh and correctly matched inventory still reports `BLOCKED` with authority `NONE`.

| Startup or current evidence | Disposition |
| --- | --- |
| Directory unconfigured | `UNCONFIGURED`. PAPER and research work normally. |
| Directory invalid, busy, foreign, incomplete or corrupt | `UNAVAILABLE`, counts unknown. Preserve the artifacts. |
| Journal verified at startup | `QUARANTINED`. Retained facts remain historical. No startup transport, resubmission, cancellation or strategy resume. |
| Independent inventory with unmanaged rows or missing status | `BLOCKED` with retained quarantine or missing-order count. |
| Complete unsigned order matching | `BLOCKED` pending independent account evidence and the separate source/risk gates. |

API diagnostics disclose no account digest, address, CLOID, order ID, local path, raw payload or credentials. The existing browser consumes its current operational status and controls. This phase uses the risk API for local diagnosis and adds no browser action or presentation change.

## Crash and storage acceptance

The fixture runs in disposable interpreters with private SDK, wallet, signing and exchange constructor sentinels. Every kill case asserts actual SIGKILL, opens the same root from a separate process and verifies retention or a fixed unavailable disposition. A normal reopen released the lease for the next process. Observed dispositions matched the fixture assertions below.

| Fault boundary | Observed disposition |
| --- | --- |
| After durable PREPARED, before send fence | Retain PREPARED through restart, no effect and no replay. |
| After SQLite fence commit, before witness | Store unavailable, no simulated transport. |
| After verified MAY_HAVE_SENT, before fake issue | Retain potential exposure, including when inventory is empty. |
| After fake issue, before local acknowledgment | The independent account fixture matches OPEN by real persisted CLOID and economics. Exactly one fake submit. |
| After acknowledgment commit, before inventory | Recover ACKNOWLEDGED; only independent account read moves it to OPEN. |
| After CANCEL_PENDING / after CANCEL_MAY_HAVE_SENT | Retain the fence and pin, with no fake cancel on startup. Open inventory cannot confirm cancellation. |
| After fake cancel and before response handling | Retain cancel uncertainty until matching terminal status. Pin pending account evidence. One fake cancel. |
| After partial fill; before terminal fill history | Keep the accepted cumulative fill after restart. Terminal status can establish FILLED, with fill/fee/account work still pending. |
| Unmanaged active order with empty local history | Quarantine unowned exposure with zero effect calls. Preserve the unmanaged receipt through another startup. |
| Missing sequence, repeated record, broken digest, wrong witness or SQL projection | Reject the persistent journal and preserve its files. |
| Truncated WAL / complete-size WAL with corrupt checksum | Reject before checkpointing. |
| Wrong account, identity, schema, application ID, loose mode or symlink | Reject reuse or initialization over the invalid evidence. |
| Competing process / shutdown during held callback | Second owner blocked. Timed-out caller does not release the lease. Shutdown drains the actual worker, retains its acknowledgment and releases the lease. |
| Failed SQL transaction / witness publication | No fake transport crosses a failed fence. If response commit fails, preserve the earlier uncertainty. |
| Independent research restart and a misconfigured venue root | Research receipt and original result remain readable. The venue error cannot replace research or venue evidence. |

## Regression and financial evidence

Verification used Debian 13 x86-64 on the local Cloud workspace, Python 3.12.14, SQLite 3.53.1, pytest 9.1.1, pytest-asyncio 1.5.0, FastAPI 0.168.5, Starlette 1.11.2, Pydantic 2.14.4 and AnyIO 4.16.0, with the repository's test, Redis, ML and Yahoo extras. The initial network-isolated runs stalled in Starlette TestClient's local event-loop wakeup. The completed runs used the environment's working local sockets. Starlette emitted its TestClient/httpx deprecation warning on frozen main and the candidate. A development run started before the terminal-accounting assertion was updated reported one failure for the now-pinned zero-fill cancellation. The completed 220-case run below used the corrected assertion and the journal ID pin.

From `backend/`, with the project environment active:

```sh
python -m pytest -q -rs --tb=short tests/test_phase190_contracts.py tests/test_phase191_journal.py tests/test_audit4_hb.py tests/test_phase192_intent_journal.py
python -m pytest -q -rs --tb=short
PYTHONPATH=.:tests python tests/phase187_paper_compatibility.py standard
PYTHONPATH=.:tests python tests/phase187_paper_compatibility.py asset
```

| Regression | Result |
| --- | --- |
| Frozen Phase 19.0, Phase 19.1 and H-B | 156 passed, 1 warning, zero failures and skips |
| Candidate Phase 19.0, Phase 19.1, H-B and Phase 19.2 | 220 passed, including 64 new cases, 1 warning, zero failures and skips |
| Full candidate backend | 4,285 passed in 29m 15.92s, 6 warnings, zero failures and skips |

The full run included H-A through H-D, execution and risk authority, SDK lifecycle and Kill, both PAPER AMMs, accounting, Replay, portfolio, and research persistence suites. Its six warnings were one Starlette TestClient/httpx deprecation, one scikit-learn logistic regression `C` deprecation, one Pydantic serialization warning in a tampered selection fixture, and three Pydantic instance `model_fields` deprecations in the Phase 18 advisory contract tests. Python compilation and `git diff --check` also passed.

The local API test exercises the passive diagnostic, emergency Kill and research receipt retrieval across lifespans. The frontend, terminal presentation and browser readiness rules have no changes. Frontend install, typecheck, unit/build and Chromium viewport, zoom, keyboard and accessibility runs were outside this API-only change. The original Phase 19.1 test totals are historical.

The controlled PAPER comparator and published native probe ran against both the frozen main worktree and candidate, using fixed inputs and clocks. The outputs matched byte for byte. No expected digest changed.

| Check | Published SHA-256 |
| --- | --- |
| 38 standard PAPER admission/result pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| 18 asset-aware PAPER admission/result pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| 39 native datasets and BTC/ETH/SOL portfolio evidence | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |

[Controlled PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native reproduction](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility)

## Remaining gates

Phase 19.3 owns historical vault integrity and migration. Phase 19.4 owns backup, rollback, deployment and operator recovery presentation. Phase 19.5 owns broader failure and restore acceptance. Phase 22 owns qualified signed Testnet sources, authenticated account binding, actual private transport acceptance and independent fill/fee/account consumption. The fixture results cover process-death recovery on tested Linux local storage. Physical power cuts, hostile OS ownership, unsupported mounts, official provider soak and signed venue acceptance remain separate.
