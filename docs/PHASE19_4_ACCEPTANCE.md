# Phase 19.4 local acceptance

Frozen main was `2e4b7abcbc3ce7d9734539b4475028c0c17ad02d`, the merge of Phase 19.3 PR #113. GitHub reported #110, #111, #112 and #113 merged. Their merge commits are on the frozen first-parent chain. The preflight reviewed those changes and their acceptance records, the Phase 19 architecture and storage decision, the Phase 18 release runbook and Audit H-A–D, and the running storage, execution and shutdown owners. The frozen service returned HTTP 200 for health and 404 for `GET /api/v1/recovery/status`. It had no coordinated maintenance publisher or restore workflow. [PR #110](https://github.com/btorressz/hyperamm/pull/110) · [PR #111](https://github.com/btorressz/hyperamm/pull/111) · [PR #112](https://github.com/btorressz/hyperamm/pull/112) · [PR #113](https://github.com/btorressz/hyperamm/pull/113)

Phase 19.4 delivers **coordinated backup and independently verified offline staging**. **Promotion and global rollback are not implemented.** Rollback review stages an older copy separately and compares the current locally witnessed venue head when it is independently readable. All outcomes preserve venue quarantine. [Operator runbook](PHASE19_RECOVERY_RUNBOOK.md)

## Implementation inventory

| Scope | Implementation |
| --- | --- |
| Reuse · target 60% | Single local executor and its actual completion, existing Redis relay and admission, existing local HTTP boundary, directory leases, SQLite schema and projection validators, receipt readback, Historical Replay identity and integrity validation, Terminal UI primitives and accessible Settings. |
| Enhance · target 30% | `main.py`, `research_jobs.py`, `runtime.py` and `config.py` retain owners across actual drain, add optional maintenance and recovered settings, block mutation in recovered mode and preserve emergency Kill. `files.py`, `journal.py`, `venue_journal.py` and the vault recovery facade reuse the authoritative readers for read-only verification. Startup script pins loopback, one worker and no proxy headers. |
| Add · target 10% | `app/recovery/backup_contract.py`, `backup.py` and `__main__.py` add the canonical seal, offline generations, staging and CLI. `app/recovery/status.py` and `api/recovery.py` expose redacted categorization and one bounded concurrent diagnostic. Settings presents it and Logs/Risk link to it. Focused subprocess and Chromium drivers cover the added paths. |

The percentage targets describe intent rather than measured line counts. Operational market-source selection, financial models, execution quote authority, provider-budget logic and research admission rules retain their original owners.

## Barrier and schema checks

- A shared deployment lease remains held through worker, read, runtime and transport shutdown. Offline capture takes the exclusive deployment lease, then the research, venue and historical directory leases **together**. This gives one common local quiescence interval for all configured roots. It does not attest to an instantaneous exchange, provider, Redis or filesystem-wide snapshot.
- Research SQLite uses application ID `0x48524A31`, v1 strict schema, a contiguous committed event chain, exact witness, indexed receipts and full original domain validators for accepted result fingerprints. The snapshot reader refuses witness repair, job transitions and writes.
- Venue SQLite uses application ID `0x48564A31`, v1 strict schema, foreign keys, append-only contiguous global sequence, projection replay, exact witness, pinned local account and journal identity, and TESTNET network facts. Restored rows carry only retained uncertainty and accounting evidence.
- Historical Replay retains `phase16-replay-v1` bodies and `phase193-integrity-v1` requirements/manifests. A complete bundle binds the original body and source metadata. Accepted legacy datasets keep their original bytes and legacy classification.
- The CLI verifies the checkpointed main files against their independently validated heads. Nonempty WAL blocks capture. Remaining zero-length WAL and SHM are original SQLite infrastructure and are excluded from sealed copies. The backup inventory is exact, canonical, bounded, mode-checked, and rejects unknown files and directory escapes. Destination publication follows copying, fsync, and a full staged readback. Restores and rehearsals use a separate empty private parent and never rewrite the active roots.

## Subprocess evidence

The loopback acceptance fixture starts the real application with a recorded historical capture, one untouched legacy dataset, and an unsigned venue journal containing an unresolved send, unresolved cancellation, unmanaged inventory and pending accounting. It completes a normal four-frame PAPER request, records the accepted receipt and shuts the process down. The CLI refuses backup while the process owns its lease. The fixture then captures, verifies and restores to separate roots, starts a fresh recovered service, compares the original complete receipt JSON and both datasets, and checks the venue status and mutation fences. Redis deliberately fails to connect during ordinary startup and the backup remains available after drain. Private SDK construction, signing and mutation raise a subprocess failure in this fixture.

The SHA-256 values below are from one recorded execution. Each source file matched its captured and restored bytes. The seal matched between backup and restore. The journal heads and sequences were re-derived from the copies, and the original file inventory was checked again after the recovered service shut down.

| Evidence | SHA-256 or identity |
| --- | --- |
| Research SQLite | `11965f3d69eb5668b8530e1ca2363cd1c26fcf7d16170c483f2d35d6de31eacf` |
| Research head, sequence 3 | `f4e5dd3a6bc071e30131e0455606af74630f3c5495c7d18c4855cab5b0d54aca` |
| Canonical receipt body | `7d51e17cc6ad1b86b5fcc54586d1dba355600a8bcc781420f86c97aa35eafa6d` |
| Research result fingerprint | `515bd312a5ab9c82fcc20bfe967e54158a93c3d10d43c3e8191b2ca0c9c929fb` |
| Venue SQLite | `791f274a6edba5002edeebf42e5c0089024f0205145fc51b47402bd4b7b90b65` |
| Venue head, sequence 13 | `70f1e0ed58b30845fa1177ec3a9ce1d7d7cfad123e63a8ab1b949412a8c7879b` |
| Venue witness bytes | `6af9bb19aa6db084a44dfcdc133586206cad4be741859648c92bd44f3c487c60` |
| Historical recorded and manifest-upgraded body | `f5b6a9c52deec6f45565b1d79628ec445670b449f2d5a2977d258728f42cae47` |
| Historical requirement and manifest, matching bytes | `748d625d949c1e79e89eb2288fe80536486242058d677634fd3778f64b0f95f4` |
| Historical legacy body | `f8581b8d879ab08f1e53759781c2432b3dab2128ebd3b8d446c4d010ace43e2c` |
| Historical inventory identity | `620dcd007a3e12324608436d5d0c5e4d4f7399416542dbaf766526713fa9d932` |
| Backup seal file | `c5ee3649673675960607dfeee98873542ce07c4178f62c85a0dad4d05fc0c669` |

Actual SIGKILL processes died during backup copy, before backup publication, during restore copy, before restore publication, and during rehearsal publication. The remaining hidden stages failed generation verification, and originals and prior sealed backups remained byte-identical. Error fixtures cover damaged and missing WAL, missing witnesses, application ID and schema drift, wrong venue account and journal identity, missing historical commitment files, aliasing, concurrent writers, malformed/truncated seals, extra data, symlinks, hardlinks, FIFOs, unsafe permissions, secret-bearing extra files, quota, disk-full and fsync errors, and witness changes. A failed checkpoint produced an unconfirmed shutdown log. Recovery status remained responsive to emergency Kill and rejected a remote browser origin and forwarding headers while a scan was held. Earlier Phase 19.1 disconnect and worker-drain fixtures exercise both local and Redis-coordinated admission.

## Financial and authority checks

Separate frozen and candidate processes produced byte-identical results. No expected fingerprint was rebased.

| Controlled comparison | Published SHA-256 |
| --- | --- |
| 38 standard PAPER pairs | `83cfb57fec42efdc9f64114b7891881752da53a904300e7ad4439859445fcf55` |
| 18 asset-aware PAPER pairs | `257c8d7ec9d510544b2d45302e3be10467f486eb4a1d53a4d63e9d06d8bf1ec9` |
| Native BTC/ETH/SOL combined portfolio evidence | `22eed4a5c0d67fa94b0e8780e9cbfd3af50276cab4e2b5e2a22e581b449a34ad` |
| Historical Replay evidence file | `0fac107b545a32b4c05bb32aeb13c29759f04e8d8d32c547e8cbed8b9a2a6e10` |

The read-only route follows the existing loopback and origin boundary. Its response carries no private filesystem roots, account bindings, raw venue payloads or promotion inputs. Emergency Kill remains available in recovered mode. Signed TESTNET is blocked. [PAPER probe](../backend/tests/phase187_paper_compatibility.py) · [Native reproduction](PHASE18_2G_FINAL_HARDENING_ACCEPTANCE.md#native-btcethsol-compatibility) · [Replay probe](../backend/tests/phase166a_parity.py)

## Verification record

The test environment is Debian 13 Linux x86-64, Python 3.12.14, SQLite 3.53.1, pytest 9.1.1, Node 24.22.3, npm 11.19.1, Chromium 156.0.8078.79 and Playwright 1.66.1. The backend uses the declared test, Redis, ML and Yahoo extras.

| Verification | Result |
| --- | --- |
| Phase 19.0–19.3 plus Phase 16.6C.2 | 246 predecessor cases passed in the development integration run. |
| Phase 19.4 focused recovery | 50 passed, including 49 recovery cases and the existing Phase 16 storage import-boundary test. One Starlette TestClient/httpx deprecation warning. |
| Full backend | 4,408 passed, zero failures or skips, six warnings in 21m 38.12s. Covers Phase 16–19, Audit H-A through H-D, startup/shutdown, Redis, Kill, provider lifecycle, RiskFirewall and FinalQuoteAuthorization. |
| Frontend | npm lockfile installation, TypeScript, 969 tests and Vite production build passed. npm reported the esbuild install-script notice. Vite reported the existing dependency directives and chunk size warnings. |
| Chromium recovery workflow | Eight workflows passed, including real backend shutdown/restart, Redis-independent browser diagnostics, a simulated provider HTTP 429, corrupt evidence, incompatible backup version, verified backup and restored research selection with the exact result fingerprint. No page errors. |

Reproduce from `backend/`:

```sh
python -m pytest -q -rs --tb=short tests/test_phase194_recovery.py
python -m pytest -q -s tests/test_phase194_recovery.py::test_real_server_backup_restore_and_upgrade
python -m pytest -q -rs --tb=short
```

From `frontend/` run `npm ci`, `npm run typecheck`, `npm test` and `npm run build`. From the repository root run `python frontend/tests/browser-phase194.py --output "$OUT/recovery" --axe "$AXE"` with Playwright installed. The browser driver runs against loopback and produces `report.json` and three screenshots in its output directory. The final run measured scroll width equal to viewport width at 390, 768, 1440 and 1920 px. Chromium page zoom changed CSS width from 1440 to 720 and device pixel ratio from 1 to 2. Keyboard refresh retained focus and announced completion. Axe 4.14.1 found zero WCAG 2.0/2.1 A or AA violations in the recovery panel at 200% zoom. The screenshots show the 390 px, 1440 px and zoomed Settings results. Manual screen-reader testing remains open.

The full backend warnings were one Starlette TestClient/httpx deprecation, one scikit-learn logistic regression deprecation, one Pydantic warning for the intentionally tampered portfolio fixture, and three Pydantic instance field-access deprecations in the existing advisory test. Python compilation, startup script syntax and `git diff --check` passed.

An earlier backend run caught the Phase 16 import-boundary test. The final implementation uses a read-only facade owned by the existing historical vault. The browser driver uses a persistent Chromium profile for real browser zoom and a local terminal without the deliberately unavailable Redis fixture used by the backend restart test.

## Remaining gates

Phase 19.5 owns independent fault injection, physical power loss, unsupported filesystems, other operating systems, broader browser and assistive-technology acceptance, and final readiness. No cross-root atomic promotion, incompatible schema migration, provider-authenticity proof, actual venue reconciliation or signed venue operation was exercised. An operator must review an older candidate against current trusted evidence before any separately authorized recovery action.
