# Phase 19.1 — Durable research lifecycle and restart recovery

**Local acceptance passed · December 25, 2026.** Independent review remains open in [draft PR #111](https://github.com/btorressz/hyperamm/pull/111). A trusted operator can restore previously accepted local research after replacing the backend and browser session. Persistence is optional. No job resumes automatically. Signed TESTNET remains blocked.

## Baseline and ownership

Fetched `main` and froze `14210cd9b2ba0d5782a386a0f7adfe37004a8a41` before edits. It includes [PR #110](https://github.com/btorressz/hyperamm/pull/110), merge `a4207ade9848ac56b76df64460192a9202bb5d47`. On the baseline a four-frame PAPER POST returned 200. The job collection returned 404 both in that process and a fresh interpreter. The first journal test required a module that did not yet exist.

Reviewed the [architecture](PHASE19_ARCHITECTURE.md), [storage ADR](PHASE19_STORAGE_DECISION.md), contracts and adversarial tests, [18.7F](PHASE18_7_FINAL_ACCEPTANCE.md) and audits [H-A](AUDIT4_HA_ACCEPTANCE.md), [H-B](AUDIT4_HB_ACCEPTANCE.md), [H-C](AUDIT4_HC_ACCEPTANCE.md) and [H-D](AUDIT4_HD_ACCEPTANCE.md). Traced API input capture, engine and source fingerprints, serializers, optional Redis ownership, H-A result retention and fresh-input gating.

| Scope | Owners and changes |
| --- | --- |
| Reuse | Phase 19 transition and pointer contracts, one Phase 10 mutating worker, bounded preflight, Redis coordination, Phase 16 vault trust and domain validators, Phase 17 accounting and seals, generalized PAPER admission, React Query and existing research panels |
| Enhance | FastAPI lifespan owns recovery and drain. The existing worker captures proposal provenance before acceptance. Engine and reader share the same run fingerprint function. The importer and journal share descriptor-based directory traversal. Simulation and Portfolio provide historical selection. |
| Add | Research-only SQLite event journal, bounded private files and typed receipt verifier, three local GETs, a completion header, browser binding checks and fault fixtures |

## Configuration and trust boundary

Leave `RESEARCH_STORE_ROOT` **unset** for the original in-memory workflow. To opt in, provision a dedicated empty directory owned by the backend user with mode `0700`. For example, under an already trusted private home on a local Linux filesystem, run the following as the service user before starting the normal single-worker backend.

```sh
mkdir -m 700 "$HOME/hyperamm-research"
export RESEARCH_STORE_ROOT="$HOME/hyperamm-research"
```

Use an absolute path in the environment or dotenv. Keep this separate from `HISTORICAL_REPLAY_ROOT`. Never use a shared, synchronized, network or temporary public directory. No setup, repair, migration or deletion occurs on behalf of a misconfigured operator. An empty provisioned root initializes revision 1. A nonempty incompatible root blocks durable operations. Health and the ordinary operational controls retain their existing owners.

- Linux descriptor walk with no symlinks or parent escapes. Ancestors must be directories owned by the effective UID or root, without group/world writes. An immutable read-only filesystem root may have a mapped UID. The final directory must be the pinned owner inode. A nonblocking exclusive directory `flock` lasts through shutdown. A second writer fails even in another process. Use one Uvicorn worker.
- The actual mount ID from procfs must resolve to ext4, XFS, Btrfs or overlay. Known sync folder names are rejected. The operator must independently rule out sync agents and unqualified backing storage. Overlay in this test environment establishes process-restart behavior only. No claim covers hostile same-UID changes, complete store rollback, lost volumes or hardware that ignores sync.
- Regular files are private `0600` with the same UID. Startup bounds the inventory, checks SQLite headers and WAL framing, then verifies application ID `0x48524A31`, user version 1, exact STRICT schema, WAL mode, FULL synchronous and integrity. Standard-library sqlite3 uses a 250 ms busy timeout, disabled trusted schema, 4 KiB pages and a 4,096-page database limit. No SQL is assembled from client fields.
- One append-only `events` table binds global sequence, job, revision, canonical transition and a SHA-256 chain. Each job/revision is unique. Startup validates sequence continuity, previous state, request identity, times, pointer binding and legal transitions before rebuilding the in-memory projection. A synced 64-byte chain head detects loss of previously acknowledged WAL history. One committed event may lead that witness after a crash. A witness ahead of the verified chain blocks opening. The chain provides corruption detection, not authentication.
- The root holds at most 256 jobs and 256 MiB of staged and published content. The bounded scan allows 276 names including system files and staging slack. Captured inputs are limited to 512 KiB. The entire versioned receipt must fit 32 MiB. Existing tighter domain bounds still apply. A full store cannot evict evidence to admit another job. Do not remove or alter individual files. Stop admissions, drain and preserve the entire root for review if storage is unhealthy. Consistent backup, migration and rollback procedures remain open.

## Acceptance, cancellation and recovery

1. The ordinary route checks and any necessary catalog qualification and preflight still run. Busy work is rejected immediately. The local worker deep-copies inputs, captures only selected JSON-mode typed fields and binds operation, engine version and captured data with the existing stable fingerprint. Storage paths, credentials, callables, provider payloads and compiled workloads stay outside the capture.
2. Inside the admitted thread, commit PREPARED with a new random job ID and then RUNNING before entering the service. Canceling before submission leaves no job. Canceling an HTTP await cannot release the shielded worker. Redis still manages an expiring observational mirror and lease. Its loss cannot retire a local job or create another worker.
3. Validate the result with its original Pydantic type and operation-specific checks. Serialize canonical JSON with version, job, operation, captured inputs and the complete result. Decimal strings and original fingerprints survive intact. No simulation clock is replaced by wall time. No accepted financial model gains a new field.
4. Write a private exclusive stage, flush and fsync, link the content by SHA-256 without replacement, unlink the stage, sync the directory and read the bytes back. Recheck the actual body, type and pointer before committing the pointer **inside the COMPLETED event**. Sync the witness before acknowledging success. An error after a database commit can leave a committed job without an HTTP acknowledgement. Inspect history before deciding whether to request new work.
5. Recovery executes off the event loop before durable admission. On shutdown the owner drains the actual worker, outstanding reads and SQLite checkpoint before releasing storage. A disconnected browser can look up the job later. Recovery never invokes execution or account reconciliation.

| Last durable evidence | Startup or lookup disposition |
| --- | --- |
| PREPARED only | CANCELED. The mandatory RUNNING commit precedes every possible service call. |
| RUNNING or failed computation | INTERRUPTED. No new work is submitted. |
| Staged file or content without an authoritative event | Count as unindexed at startup. Never infer completion, attach it to another job or delete it. |
| COMPLETED and verified content | Serve historical evidence with the original bindings. List pages recheck actual bytes against the previously validated digest. Detail and result reads also reparse and revalidate domain evidence. |
| Missing, truncated, swapped or invalid accepted content | Append UNVERIFIABLE and withhold the body. Unsafe store structure or an unverifiable journal blocks the store as a whole. |
| Previously interrupted native scenario | A separately admitted identical source-independent scenario may establish REPLAYABLE for the old ID. The new run receives a distinct ID. Other interrupted jobs stay interrupted without such proof. REPLAYABLE supplies no result or permission. |

## Coverage and identity

Paths below are POST routes under `/api/v1/`. All ten mutating operations use the same worker. Catalog, summary, provenance, preview and eligibility lookups do not create jobs.

| Operation | Route | Revalidated evidence |
| --- | --- | --- |
| run_scenario | simulation/run | SimulationResult or CapturedScenarioResult, scenario, strategy, market profile, dataset/run, vault, accounting and proposal |
| run_generalized_paper | generalized-paper/run | GeneralizedPaperResult, qualified identity, network, proposal, metadata and catalog binding, risk, result seal and original admission window. 2,000,000-byte result limit. |
| optimize | simulation/optimize | OptimizationResult, grid membership, ranking, objective, dataset sets, candidate configuration, evaluations and aggregates |
| compare_research_configs | research-vault/compare | ResearchComparisonResult, both effective proposals, shared dataset, both run identities and deltas |
| replay_history | historical-replay/run | HistoricalReplayResult, request, dataset/source, declared gaps, segment clocks, reset capital and archived engine results |
| compare_scenario_historical | research-comparison/scenario-historical | ScenarioHistoricalResponse, comparison receipt, selected source and both captures. 1,000,000-byte result limit. |
| run_portfolio_research | portfolio-research/run | PortfolioExecutedResult, requested configuration and bundle seal, leg and vault identities |
| analyze_portfolio_research | portfolio-research/analyze | PortfolioAnalysisResult, execution, aggregate accounting, risk policy and evidence seal |
| stress_portfolio_research | portfolio-research/stress | PortfolioStressResult, request, baseline, stress and evidence seal |
| terminal_portfolio_research | portfolio-research/terminal | TerminalResult, mode, request, configuration and projection seal |

Portfolio results retain the existing 200,000-byte transport limit. For older results without an aggregate seal, the pointer uses the existing stable fingerprint over JSON-mode evidence. Embedded run, dataset, ledger, portfolio and financial identities retain their old meanings. Current discovery expiry does not invalidate historical qualification. Source authenticity, licensing, synthetic data and cross-market timing limitations still apply. Large valid workloads can exceed the durable budget. They receive no durable acknowledgement.

## Local API and browser

Successful durable POSTs expose `X-Research-Job-Id` after commit. Their response bodies are unchanged. The existing loopback and Origin boundary covers these read-only endpoints.

| GET under `/api/v1` | Result |
| --- | --- |
| `/research-jobs?limit=10&offset=0` | Most recently prepared first, 1–25 jobs, offset 0–255, startup count of unindexed files |
| `/research-jobs/{job_id}` | Current verified transition for a 32-character lowercase hexadecimal ID |
| `/research-jobs/{job_id}/result` | Bound job and original result, plus the portable captured request where generalized or terminal browser checks require it |

Responses use `Cache-Control: no-store`. Historical jobs carry `historical=true`, `read_only=true`, `authority=NONE` and `execution_eligible=false`. Up to four off-loop reads are retained across disconnects, with a 15-second HTTP wait. Missing jobs return 404, incomplete or retired results 409, saturated reads 429, disabled or unavailable storage 503. Invalid IDs and bounds are rejected. There is no state-changing job endpoint or file export.

Open **Restore previous research** in Simulation, Results, Replay, comparison or Portfolio. Select a job explicitly. The browser checks the selected event against the returned event, then uses the relevant existing validators and panels. **Historical · Verified persisted receipt** shows the completion instant, job, request and source identities separately from live controls. Restoring a result never writes a market selection, eligibility token, runtime session or proposal. Non-completed jobs show their state without financial values. A failed verification displays an accessible error. No local storage fallback supplies authority.

## Fault and restart record

[Journal tests](../backend/tests/test_phase191_journal.py) launch [disposable interpreters](../backend/tests/phase191_process.py) running the real application lifespan, TestClient routes and local worker. Every kill requires an actual negative SIGKILL exit status and a fresh process reading the same private directory. The helper forces DEMO/PAPER, disables TESTNET, and exits unsuccessfully if account creation, message signing, exchange construction, order, cancel or leverage methods run. Restoration also traps scenario execution. The browser harness separately replaces real Uvicorn processes.

| Boundary exercised | Observed evidence |
| --- | --- |
| A–D · normal exit after native scenario, Core DOGE, HIP-3 xyz:GOLD, Replay and native portfolio | Fresh terminal process and session IDs. All five restored response values equal their original JSON, including Decimal strings, fingerprints, source and catalog bindings. Replay retains two segments separated by DISCONNECT. Each BTC/ETH/SOL leg reconciles initial equity plus net PnL. Reserve plus ending equities equals 100,000 plus summed PnL. |
| After PREPARED, entering the transition to RUNNING | SIGKILL. One CANCELED, zero unindexed files. |
| E · inside the scenario service after RUNNING | SIGKILL. One INTERRUPTED, no result and no restart computation. |
| F · entering body publication before creating the file | SIGKILL. One INTERRUPTED, zero unindexed files. |
| G · immediately after durable link, sync and readback, before pointer commit | SIGKILL. One INTERRUPTED and one unindexed body. An independently staged temporary file also stayed unindexed. |
| H · after an acknowledged POST, before graceful shutdown or checkpoint | SIGKILL. One COMPLETED and readable result. Separately deleting or truncating its uncheckpointed WAL blocked verification. |
| I · damage after commit | Corrupting one of five bodies offline left four readable after restart. Missing data, truncation, byte changes, symlink replacement and swaps during service retired the affected receipt with revision 4 and a 409 result response. |
| J · second process and SQL contention | Second process failed the writer lock. An independent SQLite IMMEDIATE transaction caused bounded 503 admission failure with no job. A new request succeeded after release. |
| K · injected ENOSPC at body publication | 503, one INTERRUPTED, no completed pointer. Over-budget content and duplicate destinations failed closed. No physical partition was filled. |
| L · cancel the HTTP task during a held service call, then shut down | Still RUNNING, concurrent request 429, health 200, worker drained to one COMPLETED. Cancel before submission produced no record. |
| M · replace Uvicorn and reload Chromium | Explicit GET restoration of all ten operations, no automatic PAPER rerun. Corrupt GOLD offline and restart again to observe UNVERIFIABLE and no restored output. |
| N · discovery 429 and optional Redis loss | Captured GOLD remains historical. With the Redis test server disconnected, new admission failed 503 and the previous local owner drained to COMPLETED. The same cancellation test passed with coordination off. |
| O · operational isolation | Signing and venue sentinels untouched. H-B quarantine, H-C provider and stream bounds, H-D financial units and H-A historical retention remain in the regression scope. |

Additional cases include a future fact, naive clocks, illegal or duplicate transitions, a completion with no file, a worker returning another request's result, source substitution, altered optimization score, authority injection, invalid model fields, private input rejection, relative paths, permissive ancestors, wrong UID (synthetic stat record), schema and sequence damage and application ID mismatch. A separate local smoke test used the Phase 16.3 depth-sensitive modeled crossing fixtures for BTC, ETH and SOL. All three results including their archived baseline comparisons restored after removing the source vault configuration.

## Financial and authority compatibility

Ran the same probes before edits and against the candidate with `backend` and `backend/tests` on PYTHONPATH. Compared the complete outputs with `cmp`. No digest was regenerated as a new expected value. The controlled values match [H-D](AUDIT4_HD_ACCEPTANCE.md).

| Fixed-clock probe | Identical result |
| --- | --- |
| 38 standard admission/result pairs | SHA-256 `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| 18 asset-aware admission/result pairs | SHA-256 `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| 39 native datasets, BTC/ETH/SOL legs and aggregation | Published combined comparison `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |

Use [the controlled PAPER script](../backend/tests/phase187_paper_compatibility.py) with `standard` and `asset`, and [the native comparison](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md) in both trees. The original PR #100 aggregate attestation remains a separate open question. Constant-product and concentrated-liquidity math, Decimal accounting, six supervisory and three research advisory roles, RiskFirewall, FinalQuoteAuthorization and execution policy are unchanged. Historical evidence cannot authorize orders, signing, leverage changes or new research.

## Verification environment and reproduction

Debian 13 x86-64, local Cloud overlay, Python 3.12.14, SQLite 3.53.1, Node 24.22.3, npm 11.19.1, Vite 7.3.8, Chromium 156.0.8078.79, Playwright 1.62.0 and axe-core 4.11.1. Installed the backend editable with test, redis, ml and yahoo extras. Use a private output path on trusted storage outside the checkout. The receipt browser case creates a temporary private subdirectory there. The Python journal tests use private temporary directories under the trusted backend working directory.

```sh
# From backend with its virtual environment active
python -m pytest -q -rs --tb=short tests/test_phase190_contracts.py tests/test_phase191_journal.py
python -m pytest -q -rs --tb=short
PYTHONPATH=.:tests python tests/phase187_paper_compatibility.py standard > "$OUT/standard"
PYTHONPATH=.:tests python tests/phase187_paper_compatibility.py asset > "$OUT/asset"

# From frontend
npm ci
npm run typecheck
npm test
npm run build

# From the repository root. Use Playwright's Python and set PYTHON to the backend interpreter.
python frontend/tests/browser-phase182.py --receipts --python "$PYTHON" --output "$OUT/receipts"
python frontend/tests/browser-phase182.py --audit4-ha --python "$PYTHON" --output "$OUT/ha"
python frontend/tests/browser-phase187.py --python "$PYTHON" --axe "$AXE" --output "$OUT/phase187"
python frontend/tests/browser-phase187.py --audit4-hd --python "$PYTHON" --axe "$AXE" --output "$OUT/hd"
python frontend/tests/browser-phase155b.py --python "$PYTHON" --output "$OUT/native"
python frontend/tests/browser-phase186.py --python "$PYTHON" --axe "$AXE" --output "$OUT/phase186"
python frontend/tests/browser-phase182.py --python "$PYTHON" --axe "$AXE" --output "$OUT/phase182"
```

### Results

| Check | Outcome |
| --- | --- |
| Complete backend | 4,221 passed, zero failures, zero skips and six warnings in 1,556.88 s. Includes the H-A–D, worker/admission, Redis, operational strategy, risk, accounting, final authority, historical storage, Replay, comparison, native portfolio and generalized PAPER suites. |
| Focused Phase 19 | 99 passed in 125.73 s, zero failures or skips, one Starlette warning. Includes 50 original contract cases and 49 new cases. |
| Store capacity smoke | 256 distinct two-frame scenario jobs committed. The 257th received 503 without a job header. After reopening, the newest 25 and offset 255 matched their original IDs. Both oldest and newest results returned 200. |
| Frontend | Clean npm install, typecheck, 969 tests passed with zero failures, cancellations or skips, and production build passed. |
| Phase 19.1 | Five logged Chromium checks passed. Ten restored operations, discovery 429, three experience modes at 390/768/1440 px, actual 200% zoom, disabled Run, one original generalized POST, no page errors. Offline refresh and five injected incomplete states withheld output. An actual corrupt receipt was separately retired on restart. |
| H-A | Four Chromium workflows passed, including completed evidence after catalog expiry and terminal loss, control recovery and late-response rejection. |
| H-D | Seven workflows, five layouts, two axe scans with zero violations, zero page errors and real 200% zoom. |
| Phase 15.5B | Six native observer workflows, including disconnect and subscriber release, zero page errors. |
| Phase 18.2 combined | 36 logged checks across generalized PAPER, risk, advisory and asset-aware workflows. Both axe scans passed. |
| Phase 18.6 | Eight workflows, 35 viewport checks and 14 axe scans. Zero violations or page errors. Actual 200% zoom passed. |
| Phase 18.7 | 14 workflows, 39 route/mode combinations, 71 viewport checks, 26 axe scans without violations, zero page errors. At 200% Chromium reported a 720 px viewport and 720 px document. |

### Warnings and iterations

- Starlette warns about the httpx TestClient adapter. The optional sklearn fit warns that C is deprecated. Pydantic reported one intentionally malformed portfolio selection during tamper testing and three deprecated instance accesses to model_fields in advisory tests. The frontend emitted one Zustand unavailable-storage diagnostic. npm warned about esbuild's uncovered postinstall script. Vite ignored 15 TanStack module directives and warned that the 873.37 kB main chunk exceeds 500 kB. A writable workspace npm cache resolved the initial cache permission error.
- Early development runs exposed a mapped read-only filesystem root and an optimizer argument error (7 failed, 16 passed), then fixture errors in an execution mode assertion (7 failed) and a missing declared observer gap (1 failed, 6 passed). Corrected the code and fixtures. The first full run was stopped after 2,013 passes and one Phase 16 import-boundary failure. Factored the directory walk into a standalone module and preserved the boundary test.
- The second full run (4,217 passed, two failed, six warnings in 1,646.52 s) exposed a snapshot timing race and an assertion on preflight thread identifiers after shutdown. The preflight test passed unchanged in isolation in 3.74 s. The stream test passed in isolation. Its existing two-second wait now includes both drop accounting and the asynchronous snapshot call, with the original assertions retained. No production stream logic changed. Both cases passed in the final complete run.
- During browser development, corrected an ambiguous fingerprint locator, persistent zoom context and response-body capture. A legacy request can omit baseline PAPER settings. Restore now supplies the established default to the Replay validator. Two Phase 18.7 attempts crossed discovery expiry before fresh eligibility. The harness explicitly verifies expiry, disabled controls and refresh. A combined Phase 18.2 workflow also inherited an expiring catalog in the advisory step. It now starts that independent fixture with its own lifespan. Production deadlines and eligibility checks are unchanged.

### Scope still open

No live provider soak, live Redis cluster, venue account access, physical power cut, actual full partition, hostile owner, network or synchronized filesystem qualification, Windows/macOS, physical mobile, manual screen reader or hosted CI acceptance was performed. Browser checks used loopback fixtures and real local research computation. Older standalone browser scripts outside the named runs were not repeated. No production deployment, exchange effects or hardware-level durability are claimed.

- **19.2** remains a separate unsigned intent and account reconciliation effort with independent review. The passive venue contracts are unused here.
- **19.3** covers vault integrity, rights and source verification, migration design and consistent backups.
- **19.4** covers upgrade, rollback, verified restore and operator-facing recovery status.
- **19.5** covers broader chaos and platform testing, the full recovery runbook and independent acceptance. Signed TESTNET still requires separate authorization and all operational gates.
