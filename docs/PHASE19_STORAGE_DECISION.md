# ADR-19.0 — Proposed Local Journal and Immutable Evidence Storage

> **Phase 19.5 review.** The existing SQLite WAL and immutable file layouts passed local process-death and sealed-copy verification on the measured Linux overlay mount. The acceptance matrix tracks outstanding hardware, filesystem and platform qualification. [Acceptance](PHASE19_ACCEPTANCE.md)

> **Phase 19.4 implementation.** Backup accepts checkpointed SQLite databases with exact matching witnesses and independently verifies the historical bundles. Each copy reopens through the existing domain validators. Revision 1 schemas are unchanged and the rehearsal uses a separate private copy. [Operator runbook](PHASE19_RECOVERY_RUNBOOK.md)

> **Phase 19.3 decision.** Use a narrowly recognized in-root layout for historical dataset requirements and manifests. The same pinned directory and lock cover all three historical artifacts. A durable per-dataset requirement precedes new body publication and prevents an interrupted manifest commit from appearing legacy. Both SQLite stores keep their own roots and lifecycles. [Publication protocol and recovery limits](PHASE19_3_ACCEPTANCE.md)

> **December 25, 2026 update.** [Phase 19.1 implementation and acceptance](PHASE19_1_ACCEPTANCE.md) covers the opt-in local research journal and historical receipt reader. The [Phase 19.2 review candidate](PHASE19_2_ACCEPTANCE.md) adds a separate venue-intent store and unsigned reconciliation. The original Phase 19.0 design record follows.

**Status:** PROPOSED — design-only, requires 19.1/19.2 implementation review.  
**Date:** December 21, 2026  
**System:** HyperAMM, bounded single-owner loopback DEMO/PAPER research, with signed TESTNET disabled.  
**Reference:** [Phase 19 architecture](PHASE19_ARCHITECTURE.md) · [16.1A/B historical vault](../backend/app/research_replay/storage.py) · [Audit 4.0H-B limitations](AUDIT4_HB_ACCEPTANCE.md).

## Decision to validate

Use **SQLite WAL** as the candidate for a small transactional per-run journal and derived lifecycle index; reuse the **existing owner-only POSIX immutable vault primitives** for large validated research datasets/results. SQLite is included with CPython as `sqlite3`; **no dependency, DB connection, migration or runtime feature is added in 19.0**.

| Alternative | Advantages | Risks / disposition |
| --- | --- | --- |
| **SQLite WAL + owner-only content files** | Transactional unique IDs, revisions and append events; small local operational footprint; explicit schema migrations; keep large immutable evidence outside DB | **Preferred, conditional.** WAL/DB files require trusted local POSIX mount, ownership/permissions, synchronous commit policy, exclusive writer, integrity checks and backup staging. Cross-resource file/DB atomicity is impossible; orphan handling required. |
| Append-only JSONL journal + immutable files | Fewer runtime dependencies, easy inspection | Harder atomic multi-entity operations, tail truncation, concurrent revisions, migration and crash replay; reject for authoritative venue intent unless proved superior. |
| All-content SQLite BLOB storage | One transaction for index + BLOB | Large receipt writes, DB growth and backup/retention pressure; conflicts with existing validated vault. Can be a fallback for bounded smaller items if independently proven. |
| PostgreSQL | Mature transactionality | Unnecessary server/container/admin burden for current one-owner offline scope; reserve for future institutional architecture. |
| Redis | Already optional for relay and coordination | Ephemeral/distributed transport, no authoritative local crash guarantees; **not suitable** for financial/order journal. |
| Browser localStorage / terminal history | Convenient UX | Untrusted/ephemeral, not bound to backend risk/account proof; **never authoritative**. |

## Local filesystem acceptance gates

Before any runtime activation in 19.1/19.2, demonstrate all of the following in **real subprocess crash/restart tests**:

1. Root and ancestors are owner-controlled, with 0700 directory and 0600 DB/WAL/SHM/receipt files; symlinks and foreign owners rejected. Missing root is a deliberate provisioning error; no silent unsafe directory creation.
2. Explicit local POSIX filesystem verification; no network, SMB/NFS, cloud sync mount, shared volume or mobile browser storage.
3. Single process writer ownership: exclusive lock at startup, no concurrent DB copy/writer, no false cross-process safety from FastAPI or asyncio locks.
4. WAL mode and `PRAGMA synchronous=FULL`, bounded busy timeout, defined checkpoint policy and `PRAGMA integrity_check` in startup/recovery verification. Verify the deployed OS/filesystem actually honors needed fsync assumptions.
5. `PRAGMA user_version`, SQLite `application_id`, strict schema/version manifest and explicit migration steps; refuse unknown versions, duplicated journal IDs, account/network changes and unsupported rollback. Store account identity by digest only; no keys.
6. DB commit returned before an external request may begin. Commit fence survives kill -9 and restart; loss of receipt means `UNKNOWN`, not automatic retry.
7. A receipt file is written to a non-world-readable temporary inode, `fsync`'d, validated, published without overwrite and directory-synced; only then may journal index reference it. Orphans/partial staging are quarantined, not silently autoaccepted.
8. A completed result's **whole body** is read back and parsed through existing result model, with request/market/result bindings and exact byte/hash verification. A hash by itself is not authenticity.
9. Backup captures a transactionally consistent snapshot using SQLite backup API or safe checkpoint process plus a matching immutable receipt manifest; no naive `cp` of a live WAL DB. Validate a *restored copy* read-only before authority or migrations.
10. Disk-full, I/O error, sudden process termination, corrupted page, truncated WAL, invalid manifest, deleted file, deliberate future schema and foreign journal force blocked/reportable state, never success by truncation.
11. Retention is bounded and documented: immutable research receipts have configurable quota/age; unresolved venue intents, pending accounting/fills and audited uncertainty cannot be purged for storage pressure. Exhaustion causes safe refusal of new work.
12. No secrets, private keys, raw SDK responses, passwords, provider authorization headers or user home directories in journal, logs, backups or browser responses.

## Journal write ordering and consistency

**Research:** commit PREPARED → record actual RUNNING worker → compute → verify domain result → atomically publish immutable receipt bytes → verify readback → transactionally index pointer and set COMPLETED. Any crash before verified index completion is INTERRUPTED or UNVERIFIABLE, **not** COMPLETED. A recovered receipt can be viewed historically but cannot authorize a new PAPER run.

**Venue intent (still unsigned in 19.2):** append PREPARED → commit/fsync MAY_HAVE_SENT fence → make an *optional future authorized* SDK request → append corroborated venue outcome. On absence of response the state is UNKNOWN and blocked. Cancellations analogously commit CANCEL_MAY_HAVE_SENT before request. Ledger and venue external effects **cannot be atomically committed with SQLite**; exact-once network side effects are not guaranteed. Unknown account inventory or terminal fills keep execution blocked until independently checked.

A journal **content hash chain** protects accidental corruption, not malicious owner tampering, external venue identity or licensed source authenticity. Missing/duplicate chain entries invalidate verification, even if a later record is individually well-formed. A manifest's `clean_local_shutdown` does not prove no live venue orders.

## Migration and rollback

- Initial schema revision `1` is **proposed**, not applied. Migrations in 19.3/19.4 must be explicit numbered steps with binary-compatible source/result receipt formats.
- Before a migration: close admissions, drain worker/SDK, confirm store ownership, verify DB/receipt digests and produce a tested consistent backup.
- Migrate a copy, run integrity validation and compare old/new immutable receipt body hashes and intent event invariants; promote atomically only after a successful full readback.
- Never reinterpret unknown/unrecognized states, missing account origin or malformed Decimal/source data as valid. A newer schema opened by older code must stay blocked/read-only.
- Rollback is a verified restoration of an older backup, still blocked for operational execution until full reconciliation; do not erase uncertainty events after the backup's timestamp.

## Why not implement storage in 19.0?

The current code has a working single research executor and an audited secure historical vault but **no integrated durable job or account-intent writer**. Introducing a database without a reviewed crash protocol could create false COMPLETED research or false VERIFIED venue state. Phase 19.0 therefore adds only strict passive schema/contracts and adversarial tests. Real persistence, migrations, operator restoration and chaos acceptance are staged into 19.1–19.5.

**Acceptance required before changing status to ACCEPTED:** independent code review, executed local POSIX crash tests, backup/restore round trips, orphan receipt remediation, failure gates and side-effect-free preservation of existing financial fingerprints and signed TESTNET denial.
