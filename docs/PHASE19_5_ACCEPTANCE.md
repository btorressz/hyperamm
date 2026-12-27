# Phase 19.5 recovery acceptance

**CONDITIONAL for bounded local Linux recovery.** This record covers one trusted operator, an owner-only overlay-backed Cloud workspace, loopback DEMO/PAPER, independent local evidence stores, and unsigned venue fixtures. [Cross-phase matrix](PHASE19_ACCEPTANCE.md) · [Operator runbook](PHASE19_RECOVERY_RUNBOOK.md)

## Frozen baseline and scope

Fetched `origin/main` and froze `3d23850f8964c1ffd44a98302d6f08231a9bb6df`. The local checkout was clean and GitHub reported all five predecessor PRs merged. The independent comparison used a detached worktree at that exact revision. The candidate source and tests are recorded at `fec9ef8c4c7e38a26348d2e5e98ea388d2796c2c`.

| Phase | Merged PR | Merge commit | Reviewed boundary |
| --- | --- | --- | --- |
| 19.0 | [#110](https://github.com/btorressz/hyperamm/pull/110) | `a4207ade9848ac56b76df64460192a9202bb5d47` | Contracts, threat model, initial storage decision |
| 19.1 | [#111](https://github.com/btorressz/hyperamm/pull/111) | `28f65e828b97d431d5b06d8724cb995143ea6c8b` | One-slot worker, research WAL, immutable results, read API |
| 19.2 | [#112](https://github.com/btorressz/hyperamm/pull/112) | `d2370cfba8cdd712e84249f7808bd613d61142d3` | Durable venue uncertainty, cancel fences, unsigned account inventory |
| 19.3 | [#113](https://github.com/btorressz/hyperamm/pull/113) | `2e4b7abcbc3ce7d9734539b4475028c0c17ad02d` | Canonical historical bodies, requirements and manifests |
| 19.4 | [#114](https://github.com/btorressz/hyperamm/pull/114) | `3d23850f8964c1ffd44a98302d6f08231a9bb6df` | Common offline barrier, sealed staging, read-only review |

Reviewed the PR scope and changed paths, [original Audit 4.0](../AUDIT_REPORT_4.0.md), [H-A](AUDIT4_HA_ACCEPTANCE.md), [H-B](AUDIT4_HB_ACCEPTANCE.md), [H-C](AUDIT4_HC_ACCEPTANCE.md), [H-D](AUDIT4_HD_ACCEPTANCE.md), [Phase 17.6 portfolio acceptance](PHASE176_FINAL_ACCEPTANCE.md), [Phase 18.7F](PHASE18_7_FINAL_ACCEPTANCE.md), and the [Phase 19 architecture](PHASE19_ARCHITECTURE.md), [storage decision](PHASE19_STORAGE_DECISION.md) and [19.1](PHASE19_1_ACCEPTANCE.md), [19.2](PHASE19_2_ACCEPTANCE.md), [19.3](PHASE19_3_ACCEPTANCE.md) and [19.4](PHASE19_4_ACCEPTANCE.md) acceptance records. Measurements in predecessor reports remain historical evidence.

| Work | Scope |
| --- | --- |
| Reuse · target 75% | Existing application lifespan, local directory leases, one-slot executor, SQLite and vault validators, offline CLI, unsigned transport fixtures, financial probes, browser harnesses, Recovery Status and Research History. |
| Enhance · target 20% | Active root validation, lost-original-volume staging, offline catalog guard, inexpensive review-mode health flag, existing terminal and Replay presentation, and more precise process and browser fault boundaries. |
| Add · target 5% | Cross-store lifecycle and restart acceptance tests, this record, the cross-phase matrix and compact evidence. |

Percentages are scope targets. Financial and execution code uses the original ownership paths.

## Decisions and defects reproduced on main

| Frozen behavior | Correction and regression |
| --- | --- |
| A sealed, otherwise valid backup could not be staged after the original configured volume was missing. The CLI returned `EVIDENCE_MISSING` during overlap checks. | Check configured path relationships and available directory identities. A missing original can stay configured while the sealed generation and existing destination go through authoritative validation. The clean subprocess verifies the original bytes and reopens the copied receipt when the original path is absent. |
| Ordinary startup opened a nested historical root while its containing research root failed with a generic evidence error. | Detect implicated roots before opening either owner. Both report `ROOTS_OVERLAP`. A separate venue owner remains quarantined and readable. If two roots alias a checkpointed research journal, the read-only validator can still serve original receipts while new research admission stays blocked. |
| Recovered `GET /research-markets` reached the SDK constructor despite review mode. The subprocess sentinel stopped it with exit 90 before network I/O. | Return redacted HTTP 503 for the recovered live catalog. The health route reports review mode with `no-store`. Recovery review mounts the existing receipt reader and dataset inspection, hides research submission and operational controls, and retains header Kill. |

The three backend cases failed on frozen production code in 14.78 s. The first candidate run passed those cases and all 49 Phase 19.4 cases. A broader run found that the overlap guard also blocked a previously readable receipt when a venue root aliased the research directory. The final regression verifies that the independently checked receipt remains available while mutation stays blocked. [Regression tests](../backend/tests/test_phase195_final_acceptance.py)

## Cross-store ownership and quiescence

| Domain and owner | Durable identity and bounds | Normal restart and backup/restore acceptance | Failure isolation |
| --- | --- | --- | --- |
| `recovery/journal.py`, `receipts.py`, `simulation/executor.py` | `research.sqlite`, application ID `0x48524A31`, v1, 256 jobs, exact `head`, validated immutable bodies and an indexed event chain | Ten research operations covered across Phase 19.1 cases. Combined lifecycle retains normal PAPER, two Generalized PAPER instruments, Replay and native BTC/ETH/SOL. Result bodies, receipt pointers and store head are compared. | Interrupted work gains no completion. Accepted receipts can remain retrievable after historical source loss. The same new Replay request rejects missing source. |
| `recovery/venue_journal.py`, `venue_reconciliation.py`, `execution/venue_inventory.py` | `venue.sqlite`, application ID `0x48564A31`, v1, 512 intents and 4,096 events, independent witness, exact local account, network, journal, market and order binding | Reopen under pinned fixture identity. Preserve unresolved send/cancel, pending accounting and unmanaged inventory. Older backup reviewed against a newer witnessed head. | Every unresolved case preserves quarantine. Empty fixture inventory cannot clear an unexplained send. Signer and transport tripwires remain active. |
| `research_replay/storage.py`, `integrity.py`, `recovery.py` | 256 canonical `phase16-replay-v1` dataset bodies, `phase193-integrity-v1` requirements/manifests, source and gap binding | Original bytes and independently revalidated copies agree. Recovered Replay shows both `LEGACY_VALIDATED` and `VERIFIED_MANIFEST` dataset classes. | A required manifest missing from a bundle degrades the vault. Research receipts retain independent identity. Catalog, provenance and new Replay still require valid current evidence. |

In the recorded combined run the ordinary and recovered processes each held 23 file descriptors and seven threads after health responded. Both processes exited after SIGTERM. The backup contained five research jobs at sequence 15, two venue intents at sequence 13, and three historical datasets. The later rollback review compared venue sequence 13 with sequence 14. The 17 sealed file digests and boot measurements are in the [evidence manifest](acceptance/phase195/evidence.json).

The application holds a shared maintenance-parent lease while the local executor, optional Redis coordination, read tasks, runtime, providers and transport owners are alive. Graceful shutdown first closes admission, drains the real worker and outstanding reads, retires producer generations and releases resources. Offline capture then acquires the exclusive maintenance-parent lease and all configured source leases in research → venue → historical order. Capture validates checkpointed originals, copies and syncs files into a hidden stage, independently opens staged stores, and publishes a no-clobber generation. Verification in a later process rechecks the sealed inventory and all authoritative validators. [Lifespan](../backend/app/main.py) · [Backup implementation](../backend/app/recovery/backup.py)

A clean old generation and a newer independently witnessed venue journal can coexist. Rollback review reports the different local head and both sequences. The newer journal and pending exposure stay in place. The backup captures a **common offline local quiescence interval**. Exchange state can change independently of that interval. A valid result or verified generation carries authority `NONE`.

## Crash and consistency matrix

PASS below covers the exact fixture boundary and subsequent reopen on this Linux filesystem. A subprocess `SIGKILL` leaves the operating system and storage stack running. An injected I/O error exercises the named error path. Physical power-cut behavior requires separate hardware evidence.

| Owner and interruption window | Durable evidence and expected outcome | Fresh coverage |
| --- | --- | --- |
| Research before PREPARED / after PREPARED | Empty history before append. A retained PREPARED becomes CANCELED before compute can run. | SIGKILL in Phase 19.5 and 19.1 fixtures |
| Research after RUNNING / during computation | Committed RUNNING becomes INTERRUPTED. No receipt is served. | SIGKILL on computation entry and worker-loss/Redis drain fixture. Termination inside the engine loop is NOT RUN. |
| Research after domain result validation / before immutable writes | Validated in-memory result gives no receipt or completion. | SIGKILL after `receipts.verify` |
| Research immutable staging / after file fsync before linking | A hidden staged body can remain. Durable state becomes INTERRUPTED and the stage is counted as unindexed. | SIGKILL at the pre-link boundary and the existing ENOSPC fixture. Termination partway through a physical file write is NOT RUN. |
| Research after immutable publication / before COMPLETED transaction | Published orphan stays unindexed. No false completion was reported. | SIGKILL after file publication and failed append paths |
| Research after COMPLETED / during recovery readback | Existing witnessed receipt remains recoverable and byte-identical. | SIGKILL after commit and during recovery readback, new processes reread |
| Research during shutdown | Worker ownership persists through graceful drain. Kill at the closing checkpoint retains verified result for next startup. | Real shutdown and SIGKILL on checkpoint entry. Termination inside SQLite checkpoint internals is NOT RUN. |
| Venue before PREPARED / before send fence | No fake transport effect before the verified fence. PREPARED survives as evidence. | SIGKILL before preparation and after PREPARED |
| Venue after fence SQLite commit / before witness publication | Journal fails closed on witness mismatch before any fake transport effect. | SIGKILL between commit and witness |
| Venue after witnessed MAY_HAVE_SENT / before fake transport | Unexplained send survives even with an empty independent inventory. | SIGKILL at the fence callback. A new process retains uncertainty. |
| Venue after issue / after response / before acknowledgement event | May have sent until independently reconciled. No resubmission. | SIGKILL after fake issue, before event append and after committed acknowledgement |
| Venue before and after CANCEL_PENDING / after CANCEL_MAY_HAVE_SENT | Prior state or cancellation uncertainty survives. Ambiguous cancellation requires independent inventory. | SIGKILL at prior acknowledgement, pending transition, witnessed cancel fence and fake cancellation |
| Venue during independent inventory / partial fill and accounting | Last trusted journal state remains available. Fresh unsigned inventory can append proven partial/terminal status with accounting still pending. | SIGKILL on inventory callback, before partial append and after retained partial evidence. Interruption inside the application of accounting ledger entries is NOT RUN. |
| Venue close | New owner can reopen the witnessed append without blind effect replay. | SIGKILL at close checkpoint entry and graceful callback-drain regression |
| Vault after requirement / during dataset staging | Requirement remains. Incomplete dataset fails closed. | SIGKILL before stage creation and after body stage fsync |
| Vault after dataset publication / during manifest staging | New body requires its manifest and cannot appear as legacy. | SIGKILL after body fsync, before manifest link and before publication finalizes |
| Vault after manifest publication / explicit upgrade | Fully committed manifest remains valid. A link without cleanup fails closed. Legacy bytes survive upgrade interruption. | SIGKILL after link, after parent sync, and during explicit upgrade |
| Vault readback and catalog scan | No changes to legacy or verified byte inventory, released directory ownership. | SIGKILL after validation of a dataset under the read lease, then fresh-process scan |
| Backup before source leases / after some leases / during inventory | No new generation, originals match, new process reacquires all leases and captures. | SIGKILL before the maintenance lease, before venue lease while research is held, and after research inventory |
| Backup copy / after sync before publish | Hidden stage fails verification, previous backup and originals remain valid. | SIGKILL on copy sync and before publication, full-disk, short-write, quota, scan-budget and fsync errors |
| Backup after publication / during verification | A separately revalidated published generation can survive loss of the command response. Killing a verifier leaves the prior generation intact. | SIGKILL after publish and during rehash, then independent verify |
| Restore staging and validation | A hidden partial restore remains unavailable. Originals and sealed backup survive. | SIGKILL during copy, staged domain validation and before publication |
| Upgrade rehearsal | A hidden compatible-copy stage remains unavailable after interruption. | SIGKILL before rehearsal publish. Same-version success and incompatible version refusal. |
| Rollback review | The verified staged copy remains after interruption. The current journal retains its newer state. | SIGKILL while reading newer venue head, fresh verification and newer-head comparison |
| Recovered review cleanup | Graceful process exit and later lease reacquisition preserve the original and staged inventories. | Graceful subprocess shutdown and SIGKILL after runtime retirement, before the recovery leases close. A new process reopens the same staged copy. |

## Defensive failures and runtime authority

Fresh Phase 19 tests cover incorrect SQLite application IDs and schema versions, missing databases and witnesses, truncated or checksum-invalid WAL, rollback and chain gaps, duplicate identity/sequence and bad projection, account/network/journal mismatch, missing or substituted result bodies, unindexed staging, missing or conflicting manifest, and directory/file identity changes. Trust-boundary fixtures cover symlink and hard-link rejection, FIFO, modes, foreign ownership fixture, unsafe path and directory replacement, nested/overlapping roots, lease contention, incomplete/unsupported seals, changed bytes and unexpected files including a stand-in secret. Reopen uses the existing strict validators. Damaged artifacts are retained for inspection. [Research](../backend/tests/test_phase191_journal.py) · [Venue](../backend/tests/test_phase192_intent_journal.py) · [Vault](../backend/tests/test_phase193_vault_integrity.py) · [Maintenance](../backend/tests/test_phase194_recovery.py)

Transport checks use unsigned effect counters and SDK/wallet sentinels in disposable processes. Original and restored sessions reject remote or forwarded authority under the local HTTP/WebSocket rules. Negative tests cover TESTNET startup/transition, stale authorization, rejected signing, and preservation of unmanaged exposure. Strategy Start and Resume in a recovered process return HTTP 403. Emergency Kill latches with a held recovery scan, a degraded optional Redis connection, or a recovered quarantined venue journal. The current PAPER path still uses the existing RiskFirewall, FinalQuoteAuthorization, OrderManager and PaperExecutionAdapter, the six supervisory agents and three observational agents. [Authorization and finance](../backend/tests/test_phase187d_authority_acceptance.py) · [H-B](../backend/tests/test_audit4_hb.py) · [Kill and Redis](../backend/tests/test_redis_lifespan.py)

The combined lifecycle exercises a real backend with a refused Redis socket. The independent Redis 7.4.8 loopback run passed actual Pub/Sub, cache TTL, Lua capacity, coordinator heartbeat, daemon outage, manual Kill, reconnect and resource drain. [Redis evidence](acceptance/phase195/redis.json) Phase 19.1 separately covers the coordinated research worker and disconnect. H-C covers weighted provider admission, cooldown after HTTP 429 and isolated recovery with local clients. Recovered browser review also sees an injected 429 and continues serving local information. A successful signed or private operation and an external provider soak are NOT RUN. [Provider and lifecycle tests](../backend/tests/test_audit4_hc.py)

## Financial and source parity

The same commands ran in separate frozen and candidate trees. Each complete capture matched using `cmp`. Digests below are the previously published values, independently reproduced.

| Controlled fixture | Scope | Digest |
| --- | --- | --- |
| Standard PAPER | 38 fixed-clock admission/result pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| Asset-aware PAPER | 18 fixed-clock admission/result pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native portfolio | 39 scenario datasets and combined BTC/ETH/SOL evidence | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |
| Historical Replay | 16 deterministic replay, modeled crossing and comparison cases | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

Native comparison includes scenario clocks, fills, ledger, AMM/risk fingerprints, fee/funding, Decimal capital and P&L, and portfolio reconciliation. Separate recovery evidence captures exact copy bytes and store identities. A new process and session have new operational identifiers while original research receipts retain their identity. The original PR #100 aggregate attestation remains an independent gap. [Published native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Phase 18.7F attestation](PHASE18_7_FINAL_ACCEPTANCE.md)

## Browser evidence

The recovery harness passed 10 Chromium workflows. Document width matched viewport width at 390, 768, 1024, 1440 and 1920 CSS pixels. Chromium Page Zoom changed width from 1440 to 720 and DPR from 1 to 2 at 200%. Keyboard refresh retained visible focus on the named button and announced completion. The recovery-panel axe-core 4.11.1 scan reported zero WCAG 2.0/2.1 A/AA violations and zero incomplete entries. The harness saw zero page errors. Legacy/manifest selection and restored receipt display remained available in review, submission and Resume controls were absent, and emergency Kill worked. The targeted receipt and H-A workflows cover interrupted or corrupt receipts, stale session/reconnect and fresh-only controls. [Recovery browser evidence](acceptance/phase195/recovery-browser.json) · [390 px Settings](acceptance/phase195/recovery-390.webp) · [200% Settings](acceptance/phase195/recovery-200-percent.webp) · [Restored receipt](acceptance/phase195/recovered-receipt.webp)

The initial Phase 18.2 run failed after clock advance because discovery retired the entire advisory panel before the advisory-specific message rendered. The corrected harness accepts the two explicit expiry messages and asserts retired output, disabled eligibility and disabled Run. The initial Phase 18.7 run reached expired discovery before asset-aware eligibility. Its revised fixture refreshes discovery before that test. Product expiration rules retain their existing behavior. A later H-A run caught an ordinary PAPER result being unmounted while the mode check refreshed on process replacement. The final terminal keeps that workspace mounted during the mode check and preserves observational Settings. H-A reran successfully with the original receipt retained and fresh admission still required.

## Environment and reproducibility

| Item | Fresh environment and boundary |
| --- | --- |
| Host and stores | Debian GNU/Linux 13 (trixie), x86-64, Linux overlayfs. Tested local descriptor pinning, owner leases, SQLite WAL, file and directory sync and rename publication on that mount. |
| Python | CPython 3.12.14 with SQLite 3.53.1 and `SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE`. A fresh venv installed the wheel with test, Redis, ML and Yahoo extras. `pip check` passed. FastAPI 0.168.5, Starlette 1.11.2, Pydantic 2.14.4, httpx 0.29.0, Uvicorn 0.58.0. Exact package inventory is recorded separately. |
| Frontend install | Node 24.22.3, npm 11.19.1, Vite 7.3.8. Tracked lockfile SHA-256 `551ec50311e4fcbf241bd0d691bf7777db939736da9b1dceb339bb771070f690`. `npm ci` used a writable workspace cache after the default cache failed. |
| Python resolution | The version ranges in `backend/pyproject.toml` permit transitive changes between installs. The recorded resolution supports this run. |
| Browser | Chromium 156.0.8078.79, Playwright 1.62.0, axe 4.11.1. Firefox and WebKit binaries were absent from this executor. Manual screen reader, native Safari, Windows, macOS and physical mobile are NOT RUN. |
| Filesystem and hardware | Physical power interruption, separate ext4/XFS/Btrfs qualification, and removable/network storage are NOT RUN. Overlayfs confirms the tested APIs and process-death behavior under that host's sync semantics. |
| Deployment | Startup uses one worker, loopback and `--no-proxy-headers`. Automated restore promotion, unsafe schema migration, live authenticated reconciliation and global rollback have no CLI commands. Compatible rehearsal stages a new verified copy. |

## Commands and results

Reproduce in separate workspaces for the frozen and candidate trees. Use the current project version from `backend/pyproject.toml` and a disposable mode-0700 parent for stores and browser outputs. Use the backend interpreter as `PYTHON` and a local axe-core 4.11.1 copy as `AXE`.

```sh
python3.12 -m venv "$OUT/venv"
. "$OUT/venv/bin/activate"
python -m pip install 'pip>=26.2,<27'
python -m pip install './backend[test,redis,ml,yahoo]' 'playwright==1.62.0'
python -m pip check
python -m pip list --format=json
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
(cd backend && python -m pytest -q -rs --tb=short)
(cd backend && python -m pytest -q -s --tb=short tests/test_phase19*.py)
python frontend/tests/browser-phase194.py --output "$OUT/recovery" --axe "$AXE"
python frontend/tests/browser-phase1641.py --python "$PYTHON" --output "$OUT/replay"
python frontend/tests/browser-phase182.py --python "$PYTHON" --output "$OUT/paper" --axe "$AXE"
python frontend/tests/browser-phase187.py --python "$PYTHON" --output "$OUT/terminal" --axe "$AXE"
python frontend/tests/browser-phase186.py --python "$PYTHON" --output "$OUT/explorer" --axe "$AXE"
python frontend/tests/browser-phase182.py --receipts --python "$PYTHON" --output "$OUT/receipts"
python frontend/tests/browser-phase182.py --audit4-ha --python "$PYTHON" --output "$OUT/ha"
python frontend/tests/browser-phase187.py --audit4-hd --python "$PYTHON" --output "$OUT/hd" --axe "$AXE"
```

| Verification | Observed result |
| --- | --- |
| Full frozen backend | **4,408 passed** in 2,018.41 s, zero failures or skips and six warnings. |
| Full candidate backend | **4,435 passed** in 1,794.22 s, zero failures or skips and the same six warnings. |
| Focused recovery and authority | **469 passed** in 522.66 s, one TestClient deprecation warning. Covers Phase 19.0–19.5, Audit H-B/C/D, RiskFirewall and final authorization, and Redis lifespan. |
| Focused negative storage and lifecycle | **24 passed**, one warning in 17.67 s. Another **17 passed**, one warning in 130.50 s, for the cross-store tests and prior venue diagnostic regression. |
| Extended vault crash regression | **8 passed**, one warning in 58.20 s. |
| Frontend | Locked install, typecheck, **969 tests passed**, zero failures or skips, and Vite production build passed. The Node tests took 30.83 s and the build took 7.11 s. |
| Chromium | Recovery 10 workflows, Phase 16.4.1 17 PASS messages, Phase 18.2 36 PASS messages, Phase 18.7 14 workflows, Phase 18.6 eight workflows, Phase 19.1 five PASS messages, H-A four workflow messages and H-D seven workflows. |
| Local Redis | **Seven checks passed** with Redis 7.4.8, including real daemon loss and reconnect. |

Focused counts overlap the full suite. Browser workflow messages are separate from Node tests. npm reported the existing esbuild install-script notice. Vite reported existing React Query directives and the chunk-size advisory. The frozen backend warnings cover Starlette TestClient/httpx, scikit-learn logistic regression, a tampered Pydantic portfolio fixture and three advisory `model_fields` accesses.

The full test record and resource measurements are in the [evidence manifest](acceptance/phase195/evidence.json). A setup attempt started collection before the Python install finished and ended with missing imports. Verification runs started after installation completed. The candidate wheel was also installed in a second clean venv using the recorded dependency resolution. Outside the checkout, its preflight returned application version 0.4.0 and three unconfigured stores, and `pip check` passed. The installed wheel reached healthy loopback startup and status in 1.871 s and exited after graceful SIGTERM in 0.214 s. For the financial probes, export `PYTHONPATH="$PWD:$PWD/tests"` from each tree's `backend/` and run `python tests/phase187_paper_compatibility.py standard`, repeat with `asset`, run the linked native probe, and run `python tests/phase166a_parity.py --output "$OUT/replay.json"`. Compare all four resulting files between trees.

## Remaining gates

Independent draft review, unsupported platform and filesystem qualification, physical-power-loss testing, assistive technology and hardware coverage, and longer mixed-load operation remain open. Local hashes bind bytes and declarations to the retained evidence. Separate source agreements, authenticity, historical coverage and licensing still require evidence. Signed TESTNET, Mainnet execution, HIP-3 signing, authentic account fills/fees, automatic promotion and institutional deployment remain blocked for this scope.
