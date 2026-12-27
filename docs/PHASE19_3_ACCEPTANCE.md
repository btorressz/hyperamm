# Phase 19.3 — Historical vault integrity and reproducibility

**Draft for independent review.** The verified baseline is `origin/main` at `d2370cfba8cdd712e84249f7808bd613d61142d3`. Its first-parent history includes the merges of PR #110 (`a4207ad`), PR #111 (`28f65e8`) and PR #112 (`d2370cf`). [Architecture](PHASE19_ARCHITECTURE.md) · [Storage decision](PHASE19_STORAGE_DECISION.md) · [19.1](PHASE19_1_ACCEPTANCE.md) · [19.2](PHASE19_2_ACCEPTANCE.md) · [Audit 4.0H-A](AUDIT4_HA_ACCEPTANCE.md) · [H-B](AUDIT4_HB_ACCEPTANCE.md) · [H-C](AUDIT4_HC_ACCEPTANCE.md) · [H-D](AUDIT4_HD_ACCEPTANCE.md)

## Implementation crosswalk

| Approach | Owner | Phase 19.3 behavior |
| --- | --- | --- |
| Reuse | `research_replay/models.py`, `validation.py`, `provenance.py` | Phase 16.1A/B canonical dataset byte encoding, strict source/observation/gap validation and existing fingerprints. The 16 MiB JSON, 5,000-observation and 1,024-gap limits still apply. |
| Reuse | `adapter.py`, `runner.py`, comparison and simulation contracts, existing shared worker | Replay reads the same dataset object and preserves receipt versus source clocks, gaps, observer generations, independent capital resets and PAPER economics. |
| Enhance | `storage.py`, `importers.py` | Owner-only pinned-directory vault, bounded `flock`, no-clobber hard links and fsync. Reads also verify private file ownership/mode and check for inode substitution. Admission commits the versioned requirement and manifest. |
| Add | `integrity.py` | Frozen local manifest and bounded wire validation. Catalog integrity and the embedded Phase 16 result provenance have distinct contracts. |
| Enhance | `summary.py`, `runner.py`, `api/historical_replay.py`, existing Replay components | Add read-only integrity fields and fixed diagnostics. Summaries are produced in one locked scan. |
| Reuse | `local_directory.py`, `recovery/*`, `simulation/executor.py`, `main.py`, `config.py` | Existing local directory traversal, store roots, journal schemas and authority boundaries. Historical inspection requires no venue account. |

## Dataset and manifest contracts

`phase16-replay-v1` remains the dataset schema. A Phase 19.3 manifest uses `phase193-integrity-v1` and canonical sorted UTF-8 JSON. It binds the dataset ID, canonical body SHA-256, existing dataset, source, observation and gap fingerprints, dataset schema version, market and the validated `HistoricalSource`. That source carries its existing provider, source kind and ID, collection method, use assertion and optional original dataset lineage. The manifest also binds the observation and gap counts, receipt coverage endpoints and status, UTC/RFC3339 convention, the established source event-time policy, verified L2 event-time count and manifest creation time. It carries `read_only: true` and `authority: NONE`.

Recorded labels and permitted use remain operator assertions. Synthetic fixtures retain their distinct source kind and use declaration. The L2 event-time policy reflects existing observations and their verification flags. Perpetual context retains receipt time only. A hash provides local integrity evidence. Source authentication, independent licensing and continuous coverage flags remain false. Actual venue fills, queue position and market completeness require independent evidence. Keep credentials and raw SDK context outside source IDs and vault artifacts.

## Publication and verification

An in-root layout uses one pinned owner-only directory and one exclusive writer lock across all files. The digest basename and `.json` path are the original Phase 16 lookup. Only the exact `<digest>.required`, `<digest>.manifest` and the existing bounded stage namespace are recognized in addition. A pre-19.3 reader can open a legacy-only vault. Its strict enumerator rejects a directory containing Phase 19.3 artifacts.

1. Canonicalize and strictly validate the complete dataset. Validate existing identities and check capacity under the exclusive lock.
2. Derive and validate the manifest from the canonical body. Publish its exact canonical bytes as the immutable `.required` commitment **before** publishing a new body.
3. Publish the unchanged `.json` body and then the matching `.manifest`. Each file uses an exclusive private stage, a full write and file fsync, staged readback, no-clobber link, stage unlink and directory fsync.
4. Reopen from the pinned descriptor, check the complete Phase 16 body and recompute all manifest bindings. The manifest must exactly match the requirement. Recheck file state and the configured directory inode before returning.

The requirement preserves the expected manifest, including its creation timestamp, across interrupted publication. A complete body and matching manifest are both necessary when a requirement exists. A final manifest alone confers no integrity status. If a caught write error requires rollback, only new provisional inodes are removed. The requirement can be removed during a failed new admission only after the body and manifest are durably absent. Existing Phase 16 bodies stay published during an upgrade.

| Observed target evidence | Disposition |
| --- | --- |
| Valid canonical body without either metadata file | `LEGACY_VALIDATED`. The established local Replay workflow is available. |
| Exact body, requirement and supported matching manifest | `VERIFIED_MANIFEST`. The established local Replay workflow is available. |
| Valid requirement and body with absent manifest | `MANIFEST_MISSING`. The run is rejected. An explicit upgrade may complete it. |
| Missing body | `DATASET_MISSING`. A retained requirement and final manifest also make the catalog fail closed. |
| Incompatible manifest version | `UNSUPPORTED_VERSION`. Preserve the files and reject Replay. |
| Malformed, mismatched or unsafe evidence | `UNVERIFIABLE`. Preserve the files and reject Replay. |
| Reserved requirement without body or final manifest | Inert reservation. An exact matching import can retry if the requirement is readable. Targeted reads report a missing dataset. |
| Recognized orphan manifest filename without a requirement or body | Excluded from catalog and cannot admit a dataset. A matching new save refuses to overwrite it. Foreign filenames fail the catalog and admission scan. |

An inode change, loose permissions, wrong owner, extra link, symlink or nonregular file fails a targeted read. The root and ancestors must be controlled by the operator and support local POSIX locking and durability. A coordinated replacement or loss of both the manifest and its requirement can evade local history detection. A valid body with neither artifact is indistinguishable from a legacy body. Phase 19.4 owns consistent backup and rollback procedures. Physical power-loss certification remains open.

## Operator upgrade and retention

A legacy dataset can be upgraded explicitly on the backend with the same effective UID and root used for local import. Reads and startup leave legacy bodies in place. Use the existing project environment from `backend/`:

```python
import os

from app.research_replay.storage import HistoricalStorage

vault = HistoricalStorage(os.environ["HISTORICAL_REPLAY_ROOT"])
status = vault.upgrade_manifest("operator-dataset-id")
print(status.model_dump_json())
```

The supported conversion is from a canonical `phase16-replay-v1` body to metadata version `phase193-integrity-v1` around the same body. The original ID, inode, bytes and fingerprints remain available. Repeating a verified upgrade returns the existing result. A valid pending requirement can resume with the same manifest bytes. Unsupported or inconsistent data stays on disk for inspection. The phase has no dataset-body schema conversion and defines no invented clock, rights, precision or lineage.

On an interrupted publish, inspect the vault after quiescing its writers and retain the original evidence. A complete body and matching requirement with a missing final manifest can use the explicit upgrade. A reservation without a body permits retry with the exact validated source import. When a stage and final name still share an inode or either commitment is invalid, preserve the entire directory and investigate offline. Previously committed Phase 19.1 receipts are still independently readable. Keep a compatible reader for versioned vaults until a tested Phase 19.4 backup and rollback procedure is available.

The admission key is the opaque dataset ID. The capture uniqueness key is `(market, source_kind, source_id)`. Exact resubmission is a duplicate, different canonical bytes under an admitted ID are a conflict, and source-ID reuse within the same market and kind is rejected even when clocks, observers, gaps or other provenance differ. Distinct captures must use distinct declared source IDs within that scope. Identical observations under different validated source identities remain distinct. The same textual source ID may be reused for another market or source kind. Catalog and admission scans enforce stored uniqueness. Targeted reads check their own three identities and bytes.

Keep a maximum of 256 bodies, 256 requirements, 256 manifests and 16 abandoned stages. Each metadata artifact is at most 4 KiB. Each body and each stage is bounded by 16 MiB. At most 784 recognized names are scanned, plus the excess entry used to reject an over-capacity root. Lock acquisition is capped at 30 seconds. Verification work is bounded by the stored byte and model limits, with one dataset retained at a time during scans. Actual I/O time depends on the filesystem. Admission stops at capacity and preserves committed files, results and older sources. There is no automatic age-based eviction, cleanup of abandoned stages, archive/restore feature or delete API.

With one generated 5,000-observation dataset (1,939,601 bytes) from `phase165d_fixtures.bounded_dataset(4999)` and other local regressions active, the median of three candidate reads was 3.425 seconds and the one-entry summary scan median was 3.373 seconds. The catalog uses one locked pass over the bodies and their required manifests.

## Process death and independent stores

The focused tests kill a real local process at each boundary, then use a separate interpreter to read or upgrade the same vault. Offline file mutation and fresh-process reads exercise missing and unsupported schema states, unknown entries and content corruption. Filesystem tests also cover inode and directory substitution, duplicate keys, race-free no-clobber publication, concurrent readership, two writers, POSIX links and file type/mode, stage and dataset limits, and failed fsync and unlink.

| Boundary | Expected disposition on process restart |
| --- | --- |
| Requirement synced, dataset staged before link | Missing dataset. The previous legacy body remains usable. |
| Dataset synced before manifest staging | Manifest missing. The explicit upgrade preserves and verifies the same body. |
| Manifest staged before final link | Manifest missing. An abandoned stage is inert. |
| Final manifest linked before stage unlink | Unverifiable due to multiple links. |
| Final manifest directory fsync completed before writer readback | The next process reopens and independently verifies the complete bundle. |
| Upgrade stopped after the requirement and before final link | The original body remains byte-identical. An explicit retry completes the same commitment and is idempotent. |

`HISTORICAL_REPLAY_ROOT`, `RESEARCH_STORE_ROOT`, and `VENUE_INTENT_STORE_ROOT` retain their distinct owners. The research restart test takes the historical source body offline, restores the exact completed Replay result via the immutable receipt, and exercises rejection of a fresh run. The unsigned venue fixture regressions separately open retained uncertainty, check the inventory quarantine and assert the absence of signed transport effects. Emergency Kill and the TESTNET source gate remain owned by the existing operational path. [Research tests](../backend/tests/test_phase191_journal.py) · [Venue tests](../backend/tests/test_phase192_intent_journal.py)

## Local API and browser

The loopback endpoints retain their routes, owner boundary and `Cache-Control: no-store`. The dataset ID list and Replay result keep their prior shapes. Dataset summaries and provenance add `integrity` with status, optional manifest version and canonical body hash. Locked validation precedes a successful diagnostic. Integrity failures use bounded HTTP 422 codes and omit local paths, raw bodies and provider details. The Replay selector exposes validated legacy or manifest status and accessible failure diagnostics. The same selector is reused in Scenario vs Historical Replay. Source rights and execution authority are unchanged.

## Reproducibility and verification

The two checked-in legacy bodies were produced with the Phase 16 writer on frozen main, before implementation. The candidate tests reopen, upgrade and reread each byte for byte. For each, the test compares the original dataset and component fingerprints against the resulting manifest.

| Frozen dataset | Canonical body SHA-256 | Dataset fingerprint |
| --- | --- | --- |
| `btc-capture`, recorded fixture | `f5b6a9c52deec6f45565b1d79628ec445670b449f2d5a2977d258728f42cae47` | `fa573ba98acbe2c28b26eed346896e260eff17a7b32e851ffe6d5f9f51a4c990` |
| `BTC-gap-fixture`, explicit gap | `f8581b8d879ab08f1e53759781c2432b3dab2128ebd3b8d446c4d010ace43e2c` | `dd84e15c204e2208d3a8dd8a52474f38a6e4d9692c54fbf354400ece498c3b97` |

The standard, asset-aware, native and Replay probes ran against separate frozen and candidate processes. Complete probe output matched byte for byte.

| Controlled check | Digest |
| --- | --- |
| 38 standard PAPER admission/result pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| 18 asset-aware PAPER admission/result pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| 39 native datasets and BTC/ETH/SOL portfolio evidence | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |
| 16 Replay, modeled-crossing and comparison evidence cases, complete probe file SHA-256 | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

[Controlled PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native probe](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Historical Replay parity](../backend/tests/phase166a_parity.py)

The frozen Phase 16 import, storage, Replay and catalog run passed 193 tests with one Starlette deprecation warning. Verification used Python 3.12.14, SQLite 3.53.1, pytest 9.1.1, Node 24.22.3, Chromium 156.0.8078.79 and Playwright 1.66.1 on the local Cloud Linux workspace.

| Check | Result |
| --- | --- |
| Phase 19.3 and Phase 16.6C.2 loopback integration | 83 passed, including 74 manifest and vault cases. Zero failures or skips and one Starlette TestClient/httpx deprecation. |
| Frontend build and tests | Dependency install, TypeScript check, 969 unit tests and Vite build passed. npm reported the esbuild install-script notice. The build emitted the existing dependency directive and bundle size warnings. |
| Chromium Historical Replay | 17 workflows passed at 390, 768, 1024, 1440 and 1920 px, including keyboard refresh, accessible integrity diagnostics, local corruption rejection, recovery with the original receipt, and process restart. The deliberate server stop produced the expected socket handshake interruption. |
| Chromium Scenario vs Historical Replay | 15 real local workflows passed, including admission and provenance, segmented comparisons, paper modeling and responsive layouts. |
| Chromium Phase 19.1 receipt restore | Restored scenario, optimization, both comparisons, Replay and native portfolio receipts after restart. Checked 390, 768 and 1440 px and actual 200% zoom. The invalid receipt was withdrawn and fresh admission still required. |
| Full backend | 4,359 passed in 26m 39.05s. Zero failures or skips and six warnings. The suite included Phase 16–19, Audit 4.0H-A–D, PAPER execution and authority, accounting and all three persistence domains. |

Development checks caught three gaps on frozen main. It published no integrity manifest, treated canonical bodies without metadata alike, and accepted permissive stored file modes. The pre-correction candidate backend run passed 4,358 tests with six warnings and one failure. The failed loopback integration assertion expected an empty catalog after a committed body was removed. The corrected test requires the explicit missing-dataset error and checks that restoring the original bytes re-enables Replay.

The full backend warnings were the Starlette TestClient/httpx deprecation, the scikit-learn logistic regression `C` deprecation, one Pydantic serialization warning in the tampered portfolio selection fixture, and three Pydantic instance `model_fields` deprecations in the advisory contract tests. Python compilation and `git diff --check` passed.

From `backend/`, use the project environment with the test, Redis, ML and Yahoo extras:

```sh
python -m pytest -q -rs --tb=short tests/test_phase193_vault_integrity.py
python -m pytest -q -rs --tb=short tests/test_phase16*.py tests/test_phase19*.py tests/test_audit4_hb.py
python -m pytest -q -rs --tb=short
PYTHONPATH=.:tests python tests/phase187_paper_compatibility.py standard
PYTHONPATH=.:tests python tests/phase187_paper_compatibility.py asset
PYTHONPATH=.:tests python tests/phase166a_parity.py --output /path/to/replay-parity.json
```

From `frontend/`, run `npm ci`, `npm run typecheck`, `npm test` and `npm run build`. Run the browser scripts from the repository root in an environment with Playwright installed. Set `PYTHON` to the backend interpreter and `OUT` to a private output root outside the checkout.

```sh
python frontend/tests/browser-phase1641.py --python "$PYTHON" --output "$OUT/replay"
python frontend/tests/browser-phase165c2.py --python "$PYTHON" --output "$OUT/comparison"
python frontend/tests/browser-phase182.py --receipts --python "$PYTHON" --output "$OUT/receipts"
```

## Remaining gates

Phase 19.4 owns deployment, coordinated backups, restore, rollback and operator recovery UX. Phase 19.5 owns independent system-wide failure acceptance. The manifest establishes local reproducibility. Source licenses, exchange authenticity, physical power-loss testing and separately authorized signed venue integration remain outside this acceptance.
