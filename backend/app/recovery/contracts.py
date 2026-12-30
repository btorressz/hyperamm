"""Phase 19.0: passive, versioned research/journal schema and state transitions.

These Pydantic types DO NOT persist state or authorize research, account, venue,
order, execution, or replay activity. H-B signed TESTNET rejection is unchanged.
Store writers and recovery verifiers live outside these passive contracts.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Sequence

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator


class RecoveryContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True,
                              revalidate_instances="always")


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)]
OpaqueId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$", max_length=96)]
CoreMarket = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9._-]{0,63}$", max_length=64)]

JobOperation = Literal[
    "run_scenario", "run_generalized_paper", "optimize", "compare_research_configs",
    "replay_history", "compare_scenario_historical", "run_portfolio_research",
    "analyze_portfolio_research", "stress_portfolio_research", "terminal_portfolio_research",
    "run_generalized_portfolio", "stress_generalized_portfolio",
]
JobState = Literal[
    "PREPARED", "RUNNING", "COMPLETED", "INTERRUPTED", "REPLAYABLE",
    "UNVERIFIABLE", "CANCELED",
]
IntentState = Literal[
    "PREPARED", "MAY_HAVE_SENT", "ACKNOWLEDGED", "OPEN", "PARTIALLY_FILLED",
    "CANCEL_PENDING", "CANCEL_MAY_HAVE_SENT", "FILLED", "CANCELLED", "REJECTED", "UNKNOWN",
]
EvidenceOrigin = Literal[
    "LOCAL", "SDK_ORDER_RESPONSE", "VENUE_ORDER_STATUS", "VENUE_ACCOUNT_INVENTORY",
    "VENUE_FILL_HISTORY",
]

# No implied replay from a canceled request: RUNNING is still executing in the
# shielded SimulationExecutor until the actual worker completes.
JOB_TRANSITIONS: dict[JobState | None, frozenset[JobState]] = {
    None: frozenset({"PREPARED"}),
    "PREPARED": frozenset({"RUNNING", "CANCELED", "UNVERIFIABLE"}),
    "RUNNING": frozenset({"COMPLETED", "INTERRUPTED", "UNVERIFIABLE"}),
    "COMPLETED": frozenset({"UNVERIFIABLE"}),  # subsequent readback corruption
    "INTERRUPTED": frozenset({"REPLAYABLE", "UNVERIFIABLE", "CANCELED"}),
    "REPLAYABLE": frozenset({"UNVERIFIABLE"}),  # replay uses a *new* job ID
    "UNVERIFIABLE": frozenset(),
    "CANCELED": frozenset(),
}

# Conservative and nonexhaustive venue transitions. A writer MUST record a
# MAY_HAVE_SENT or CANCEL_MAY_HAVE_SENT fence durably BEFORE any external call.
# Unknown state never grants fresh order authority.
INTENT_TRANSITIONS: dict[IntentState | None, frozenset[IntentState]] = {
    None: frozenset({"PREPARED"}),
    "PREPARED": frozenset({"MAY_HAVE_SENT", "CANCELLED", "UNKNOWN"}),
    "MAY_HAVE_SENT": frozenset({"ACKNOWLEDGED", "OPEN", "PARTIALLY_FILLED",
                                  "FILLED", "REJECTED", "UNKNOWN"}),
    "ACKNOWLEDGED": frozenset({"OPEN", "PARTIALLY_FILLED", "FILLED", "CANCEL_PENDING", "UNKNOWN"}),
    "OPEN": frozenset({"PARTIALLY_FILLED", "FILLED", "CANCEL_PENDING", "UNKNOWN"}),
    "PARTIALLY_FILLED": frozenset({"PARTIALLY_FILLED", "FILLED", "CANCEL_PENDING", "UNKNOWN"}),
    "CANCEL_PENDING": frozenset({"CANCEL_MAY_HAVE_SENT", "FILLED", "UNKNOWN"}),
    "CANCEL_MAY_HAVE_SENT": frozenset({"CANCELLED", "OPEN", "PARTIALLY_FILLED", "FILLED", "UNKNOWN"}),
    "UNKNOWN": frozenset({"ACKNOWLEDGED", "OPEN", "PARTIALLY_FILLED", "FILLED", "CANCELLED",
                          "REJECTED"}),
    "FILLED": frozenset(),
    "CANCELLED": frozenset(),
    "REJECTED": frozenset(),
}


class ResearchReceiptPointer(RecoveryContract):
    """Metadata for a previously *committed and validated* immutable PAPER receipt.

    This is not the receipt body; the eventual store must revalidate the actual
    result contract and compare canonical bytes/fingerprints at every read.
    """

    contract_version: Literal["phase19-research-receipt-v1"] = "phase19-research-receipt-v1"
    job_id: OpaqueId
    operation: JobOperation
    request_fingerprint: Digest
    result_fingerprint: Digest
    canonical_body_sha256: Digest
    receipt_id: OpaqueId
    receipt_size_bytes: StrictInt = Field(ge=1, le=33_554_432)
    accepted_at: AwareDatetime
    committed_at: AwareDatetime
    catalog_fingerprint: Digest | None = None
    source_fingerprint: Digest | None = None
    read_only: Literal[True] = True
    execution_eligible: Literal[False] = False
    authority: Literal["NONE"] = "NONE"

    @model_validator(mode="after")
    def accepted_before_commit(self):
        if self.committed_at < self.accepted_at:
            raise ValueError("receipt cannot be committed before its accepted result")
        return self


class ResearchJobTransition(RecoveryContract):
    """One ordered research lifecycle fact; no resume or execution behavior."""

    contract_version: Literal["phase19-research-job-v1"] = "phase19-research-job-v1"
    job_id: OpaqueId
    operation: JobOperation
    request_fingerprint: Digest
    revision: StrictInt = Field(ge=1)
    previous_state: JobState | None = None
    state: JobState
    recorded_at: AwareDatetime
    receipt: ResearchReceiptPointer | None = None

    @model_validator(mode="after")
    def legal_transition(self):
        if self.state not in JOB_TRANSITIONS[self.previous_state]:
            raise ValueError("invalid research job lifecycle transition")
        if (self.revision == 1) != (self.previous_state is None):
            raise ValueError("initial research transition requires revision one")
        if (self.state == "COMPLETED") != (self.receipt is not None):
            raise ValueError("only a committed completed job references a receipt")
        if self.receipt is not None and (self.receipt.job_id != self.job_id
                                         or self.receipt.operation != self.operation
                                         or self.receipt.request_fingerprint != self.request_fingerprint
                                         or self.receipt.committed_at > self.recorded_at):
            raise ValueError("committed research receipt does not match job binding")
        return self


def validate_research_history(rows: Sequence[ResearchJobTransition]) -> None:
    """Validate one job's ordered events. A store must independently verify durability."""
    if not rows:
        raise ValueError("empty research history")
    first = ResearchJobTransition.model_validate(rows[0].model_dump())
    if first.revision != 1 or first.previous_state is not None:
        raise ValueError("research history must start at revision one")
    previous = first
    for raw in rows[1:]:
        row = ResearchJobTransition.model_validate(raw.model_dump())
        if (row.job_id != previous.job_id or row.operation != previous.operation
                or row.request_fingerprint != previous.request_fingerprint
                or row.revision != previous.revision + 1 or row.previous_state != previous.state
                or row.recorded_at < previous.recorded_at):
            raise ValueError("research history binding, sequence or time changed")
        previous = row


class JournalManifest(RecoveryContract):
    """A local manifest *claim*, not proof of venue reconciliation or safe start."""

    contract_version: Literal["phase19-journal-manifest-v1"] = "phase19-journal-manifest-v1"
    journal_id: OpaqueId
    schema_revision: Literal[1] = 1
    network: Literal["TESTNET"] = "TESTNET"
    account_fingerprint: Digest
    created_at: AwareDatetime
    last_sequence: StrictInt = Field(ge=0)
    last_entry_fingerprint: Digest
    clean_local_shutdown: StrictBool = False
    authority: Literal["NONE"] = "NONE"

    @model_validator(mode="after")
    def consistent_genesis(self):
        if (self.last_sequence == 0) != (self.last_entry_fingerprint == "0" * 64):
            raise ValueError("journal genesis and chain-head claim disagree")
        return self


# Independent terminal status can discover a cancellation without a local cancel
# fence. An unsent cancel can also race a venue fill or external cancellation.
_INTENT_V2_STATUS_TRANSITIONS = {
    "MAY_HAVE_SENT": {"CANCELLED"},
    "ACKNOWLEDGED": {"CANCELLED"},
    "OPEN": {"CANCELLED", "OPEN"},
    "PARTIALLY_FILLED": {"CANCELLED"},
    "CANCEL_PENDING": {"CANCELLED", "PARTIALLY_FILLED"},
}


class IntentJournalTransition(RecoveryContract):
    """One passive TESTNET/Core venue-intent transition, not a signing permit.

    journal_sequence is process-store-wide; revision is per intent. A real
    storage layer must verify both chains and atomic commit ordering.
    """

    contract_version: Literal["phase19-intent-journal-v1", "phase19-intent-journal-v2"] = "phase19-intent-journal-v1"
    journal_id: OpaqueId
    journal_sequence: StrictInt = Field(ge=1)
    previous_journal_fingerprint: Digest
    intent_id: OpaqueId
    revision: StrictInt = Field(ge=1)
    previous_state: IntentState | None = None
    state: IntentState
    recorded_at: AwareDatetime
    network: Literal["TESTNET"] = "TESTNET"
    venue: Literal["HYPERLIQUID"] = "HYPERLIQUID"
    market: CoreMarket
    account_fingerprint: Digest
    client_order_id: OpaqueId
    request_fingerprint: Digest
    source_fingerprint: Digest | None = None
    origin: EvidenceOrigin = "LOCAL"
    venue_evidence_fingerprint: Digest | None = None
    venue_order_id: OpaqueId | None = None
    read_only: Literal[True] = True  # contract is evidence, never an order API
    authority: Literal["NONE"] = "NONE"

    @model_validator(mode="after")
    def legal_transition(self):
        independent_status = (
            self.contract_version == "phase19-intent-journal-v2"
            and (self.origin == "VENUE_ORDER_STATUS" or
                 (self.origin == "VENUE_ACCOUNT_INVENTORY" and self.state in {"OPEN", "PARTIALLY_FILLED"}))
            and self.state in _INTENT_V2_STATUS_TRANSITIONS.get(self.previous_state, ())
        )
        if self.state not in INTENT_TRANSITIONS[self.previous_state] and not independent_status:
            raise ValueError("invalid venue intent lifecycle transition")
        if (self.revision == 1) != (self.previous_state is None):
            raise ValueError("initial venue intent transition requires revision one")
        if self.origin == "LOCAL":
            if self.venue_evidence_fingerprint is not None:
                raise ValueError("local intent event cannot claim venue evidence")
            if self.state in {"ACKNOWLEDGED", "OPEN", "PARTIALLY_FILLED", "FILLED", "REJECTED"}:
                raise ValueError("venue-confirmed state requires venue evidence")
            if self.state == "CANCELLED" and self.previous_state != "PREPARED":
                raise ValueError("post-send cancellation requires venue evidence")
        elif self.venue_evidence_fingerprint is None:
            raise ValueError("venue-sourced event requires evidence fingerprint")
        if self.state in {"PREPARED", "MAY_HAVE_SENT", "CANCEL_PENDING", "CANCEL_MAY_HAVE_SENT"} and self.origin != "LOCAL":
            raise ValueError("intent pre-send and cancel fences are local facts")
        if self.venue_order_id is not None and self.origin == "LOCAL" and self.previous_state is None:
            raise ValueError("new local intent cannot invent venue order identity")
        return self


def validate_intent_history(rows: Sequence[IntentJournalTransition]) -> None:
    """Validate one intent's revisions; global journal sequencing is deferred."""
    if not rows:
        raise ValueError("empty venue intent history")
    first = IntentJournalTransition.model_validate(rows[0].model_dump())
    if first.revision != 1 or first.previous_state is not None:
        raise ValueError("venue history must start at revision one")
    previous = first
    for raw in rows[1:]:
        row = IntentJournalTransition.model_validate(raw.model_dump())
        if (row.journal_id != previous.journal_id or row.intent_id != previous.intent_id
                or row.revision != previous.revision + 1
                or row.journal_sequence <= previous.journal_sequence
                or row.previous_state != previous.state or row.recorded_at < previous.recorded_at
                or (row.venue, row.network, row.market, row.account_fingerprint, row.client_order_id,
                    row.request_fingerprint) != (previous.venue, previous.network, previous.market,
                                                 previous.account_fingerprint, previous.client_order_id,
                                                 previous.request_fingerprint)):
            raise ValueError("venue intent history binding, ordering or source changed")
        previous = row
