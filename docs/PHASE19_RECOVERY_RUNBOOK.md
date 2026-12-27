# Local deployment and recovery

Phase 19 supports one trusted operator and one loopback backend on Linux. Use Python 3.12 or newer with SQLite WAL support. The venue writer also requires Python's `SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE` binding. Vite 7 requires Node 20.19+ or 22.12+ with npm. The Phase 19.5 verification used Node 24 and the tracked `frontend/package-lock.json`. Python resolves version ranges at install time. [Measured versions and scope](PHASE19_5_ACCEPTANCE.md)

The persistent-storage path uses Linux `/proc`, directory `flock`, descriptor-relative file access, file and directory `fsync`, and `renameat2(RENAME_NOREPLACE)`. Use a supported trusted local ext4, XFS, Btrfs or overlay mount with working sync semantics. Platform qualification covers the tested Linux workspace. Network and cloud-sync mounts, shared or removable filesystems without verified durable semantics, macOS and Windows require separate qualification. Run the tools as the existing store owner.

## Install and provision

From the checkout:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install './backend[test,redis,ml,yahoo]'
(cd frontend && npm ci && npm run build)
```

Use the normal startup script from an activated environment, or the service manager equivalent with one loopback worker, no reload and no proxy headers. The HTTP graceful-shutdown window in the startup script is 30 seconds. Lifespan drain can continue beyond that window while an already admitted bounded worker or storage read completes.

```sh
./scripts/run_backend.sh
```

Keep `.env` private. Provision separate mode-0700 directories under trusted absolute paths with root- or operator-owned, non-group/world-writable ancestors. Example for an operator-owned installation under a private parent:

```sh
install -d -m 700 /absolute/private/hyperamm
install -d -m 700 /absolute/private/hyperamm/research /absolute/private/hyperamm/historical
install -d -m 700 /absolute/private/hyperamm/venue /absolute/private/hyperamm/backups
install -d -m 700 /absolute/private/hyperamm/restore-review
```

Configure only the domains the installation uses:

| Setting | Purpose |
| --- | --- |
| `RESEARCH_STORE_ROOT` | Research SQLite, witness and immutable receipt bodies. Ordinary startup may initialize a new, explicitly provisioned empty root. |
| `HISTORICAL_REPLAY_ROOT` | Historical body, requirement and manifest files. Admit evidence with the existing validated importer. |
| `VENUE_INTENT_STORE_ROOT` | Existing independent venue journal and witness. Runtime expects initialized evidence. |
| `VENUE_INTENT_JOURNAL_ID` and `VENUE_INTENT_ACCOUNT_FINGERPRINT` | Expected local identities pinned independently in trusted configuration. Keep these available through recovery. |
| `RECOVERY_BACKUP_ROOT` | Separate backup parent. Configure the same path for the backend and maintenance CLI. |
| `RECOVERY_RESTORE_ROOT` | Full path to a sealed `restore-<id>` generation for an explicitly read-only review session. Leave unset for ordinary operation. |

Use disjoint roots. `ROOTS_OVERLAP` identifies an ordinary startup configuration that points multiple stores at the same directory or nests one under another. A checkpointed research journal can still serve receipts after its read-only validator succeeds. Correct the settings before restarting any affected writer.

Backups contain allowlisted validated evidence only. Exclude `.env`, wallet and API credentials, connection strings, Redis data, provider caches and unrelated directories. Treat the resulting evidence as private. A vault or receipt may contain business-sensitive research input even when the package contains no wallet credentials. The local OS owner controls both the data and its witness.

## Stop, inspect, and back up

1. Stop sending new work. Use the existing emergency Kill control if operational risk requires it. It stops quoting and retains the manual Kill state of the current process.
2. Send SIGTERM to the backend or stop its service. Wait for process exit and the shutdown-complete log. Request cancellation or a disconnected tab does not end computation. The service drains the real worker and tracked storage reads before releasing owners and the shared maintenance lease.
3. If teardown reports an unconfirmed shutdown, retain the logs and originals. For nonempty WAL or other journal issues, bring up the original compatible owner offline from external inputs to verify and checkpoint the original under its recovery protocol. Then shut down gracefully and inspect again. Preserve the database, WAL, SHM and witness together during investigation. Missing evidence or discarded WAL never proves empty exposure.
4. Run the following commands from `backend/`, with the same private settings used by the service.

```sh
python -m app.recovery preflight
python -m app.recovery backup
python -m app.recovery verify /absolute/private/hyperamm/backups/backup-<id>
```

Use the returned generation name in place of `backup-<id>`. Preflight inspects domains without initializing them. An empty, configured, never-opened research root needs its first ordinary startup before backup. `NO_CONFIGURED_STORES` means there is nothing to capture. When stores are configured, successful capture holds the backup-parent lease and all configured source leases together in research, venue, historical order. Independent store owners still control their own schemas and evidence. The offline barrier gives a common quiescent interval for the included local domains. Exchange and provider effects fall outside that interval.

The CLI backs up only checkpointed journals. A zero-length WAL and SHM may remain adjacent to a clean original. Both are validated as private local files and stay on the original. Captured SQLite files carry complete committed state and must independently match the exact witnesses and chains. An active writer, a nonempty WAL, a bad witness, unindexed research files, or an unfinished historical commitment blocks the coordinated generation. Retain unindexed evidence for diagnosis.

The CLI limits work to 1,100 files, 5 GiB and a 180-second scan budget with checks between bounded operations. A single operating-system call or domain-validation step can take longer than an individual checkpoint of the deadline. The destination must have available capacity for all copied bytes plus 16 MiB and its directory entries. The backup parent is limited to 256 published and incomplete entries. Keep older generations using your own separately reviewed retention procedure.

Each `backup.json` is canonical JSON containing a versioned manifest and its SHA-256 seal. It records the application version, generation ID, timestamps, included schemas, chain heads and counts, venue binding digest and sequence, and each captured file's exact size and digest. Validation rehashes every file and independently reopens all stores. A complete generation has a `backup-<id>` name and reports `VERIFIED` with snapshot scope `COMPLETE_COORDINATED`. A hidden `.stage-backup-*` directory is incomplete and must stay out of inventory selection. The CLI publishes by no-clobber rename only after writing, syncing, and reading back the staged generation. Preserve failed stages and logs. Move an abandoned stage as a whole to a separate private diagnostic parent after the CLI exits. For a retry, use the original verified stores and make a new generation.

## Restore and review

1. Pick a verified `backup-<id>` and provision an empty private restore parent. Keep it separate from the backup and active store trees.
2. Verify and stage the backup. A restore copies the exact sealed contents into separate mode-0700 store directories. A staged `restore-<id>` is only published after full independent validation.

```sh
python -m app.recovery verify /absolute/private/hyperamm/backups/backup-<id>
python -m app.recovery restore /absolute/private/hyperamm/backups/backup-<id> /absolute/private/hyperamm/restore-review
python -m app.recovery verify /absolute/private/hyperamm/restore-review/restore-<id>
```

3. To inspect in the browser, shut down the ordinary backend. Run the loopback backend with `RECOVERY_RESTORE_ROOT` set to the new `restore-<id>` path. Keep the independently pinned venue binding. Startup revalidates the generation and holds its store leases. Review mode uses local DEMO/PAPER diagnostics, disables Redis and external observers, and permits historical reads, health and emergency Kill. New research, Start, Resume and other mutations are blocked. Read completed research by its original job ID and compare its exact result and provenance. Replay lists stored validated datasets, including accepted legacy bytes. The review session starts no strategy and restores no terminal snapshot or discovery catalog.
4. In Settings, open **System Recovery & Storage**. The panel reports current local checks independently of terminal freshness. The endpoint is `GET /api/v1/recovery/status` with `Cache-Control: no-store`. Logs and Risk link to Settings. A verified venue journal stays quarantined. Unknown send/cancel effects, unmanaged inventory and pending accounting remain local historical evidence. A missing unmanaged count is unresolved, never zero by implication.

A verified generation can be staged and reviewed when an original volume is missing. Keep its original configured path reserved. The review terminal offers local dataset inspection, stored research and emergency Kill. `GET /api/v1/health` reports recovery mode without waiting for the full storage scan.
5. Shut down the review backend before moving any review files. If staging or verification fails, preserve the backup, originals and abandoned stage. Start another review in a freshly provisioned empty parent. Removing the review setting on a previously ordinary, verified installation returns it to the ordinary startup path. Generation directory names remain reserved for read-only review. Ordinary startup and backup reject them as active store paths.

**Promotion status: manual offline review only.** Phase 19.4 exposes no promotion command. Before considering any separately reviewed replacement procedure, stop all owners, independently verify current targets and proposed copies, preserve exact before/after identities and retain originals under their old paths. A procedure must tolerate interruption between per-root operations. Do not repoint venue execution at a previous local snapshot. A newer venue event may exist locally or at the exchange. Keep that account quarantined pending separately authorized reconciliation using current account evidence. Signed TESTNET is blocked throughout Phase 19.4.

## Upgrade, rehearsal and rollback review

1. Record source app version, checkout SHA, Python and SQLite versions, dependency inventory and store schemas. Stop the service, preflight, create the coordinated backup and verify it with the current installation.
2. Install the candidate in a separate environment. From its backend, use an empty private rehearsal parent:

```sh
python -m app.recovery rehearse /absolute/private/hyperamm/backups/backup-<id> /absolute/private/hyperamm/rehearsal --target-version 0.4.0
```

The currently defined transition is an identity rehearsal for research SQLite application ID `0x48524A31` revision 1, venue SQLite application ID `0x48564A31` revision 1, and historical `phase16-replay-v1` bodies with optional `phase193-integrity-v1` bundles. `COMPATIBLE_COPY_VERIFIED` confirms exact immutable evidence survived readback with the installed reader. `migrations: []` records that no schema migration ran. A different backup application version, backup contract or unsupported schema is blocked. Repeat in a new empty rehearsal parent. Failed iterations leave the originals intact.
3. Review test results and release notes before switching the backend executable. Restart with the original verified roots only after confirming the candidate supports them. Inspect Settings and the existing emergency controls before admitting work. For a failed candidate, keep the originals and restart a previously verified compatible executable after checking the current on-disk schemas.
4. For an older backup, stage it and compare local venue heads without replacing anything:

```sh
python -m app.recovery rollback-review /absolute/private/hyperamm/backups/backup-<id> /absolute/private/hyperamm/rollback-review
```

Any result keeps venue blocked. A changed head, an unavailable current head or even the same retained head needs current independent account evidence before any separately authorized venue work. No downgrade conversion, automatic resumption, multi-root rollback transaction or signer recovery is available.

## Fixed diagnostic codes

| Code | Operator response |
| --- | --- |
| `OWNER_BUSY`, `DRAINING` | Wait for the actual backend or offline owner to finish. Check shutdown completion. |
| `ROOTS_OVERLAP`, `FILESYSTEM_UNAVAILABLE`, `DESTINATION_INVENTORY_INVALID` | Confirm separate provisioned paths, safe ancestors, supported local mount, file ownership and free space. |
| `WAL_CHECKPOINT_REQUIRED` | Use the original compatible owner to recover and checkpoint. Never delete WAL/SHM to force success. |
| `EVIDENCE_MISSING`, `EVIDENCE_INCONSISTENT`, `HISTORICAL_BUNDLE_INCOMPLETE` | Preserve the damaged source and independent witnesses. Check earlier verified backups and inspect only copies. |
| `SCHEMA_INCOMPATIBLE`, `BACKUP_VERSION_INCOMPATIBLE`, `APPLICATION_VERSION_INCOMPATIBLE` | Use a supported reader for the recorded version or escalate to release engineering. |
| `BACKUP_MANIFEST_INVALID`, `BACKUP_FILE_HASH_MISMATCH`, `BACKUP_INVENTORY_MISMATCH` | Withdraw the damaged generation from use and verify another sealed copy. Do not repair a seal by recomputing its digest. |
| `DESTINATION_CAPACITY`, `BYTE_LIMIT`, `INVENTORY_LIMIT`, `SCAN_BUDGET_EXCEEDED` | Verify quotas and available space. Retain current generations under a trusted offline procedure. |
| `RESTORE_DESTINATION_NOT_EMPTY`, `GENERATION_ALREADY_EXISTS` | Use a new empty review parent. Keep the existing copy. |

Hashes establish local content identity under the trusted-owner model. Provider authenticity, data rights, market completeness, financial outcomes, current venue inventory, hardware durability and execution readiness each require separate evidence. [Final acceptance matrix](PHASE19_ACCEPTANCE.md)
