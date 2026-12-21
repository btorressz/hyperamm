"""Phase 19.0: passive design contracts; no storage, runtime, or SDK tests."""
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.recovery.contracts import (
    IntentJournalTransition, JournalManifest, ResearchJobTransition, ResearchReceiptPointer,
    validate_intent_history, validate_research_history,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
A, B = 'a' * 64, 'b' * 64


def receipt(**changes):
    data = dict(job_id='research-1', operation='run_generalized_paper',
                request_fingerprint=A, result_fingerprint=B,
                canonical_body_sha256=B, receipt_id='receipt-1', receipt_size_bytes=4096,
                accepted_at=NOW, committed_at=NOW + timedelta(seconds=2))
    data.update(changes)
    return ResearchReceiptPointer(**data)


def research(**changes):
    data = dict(job_id='research-1', operation='run_generalized_paper', request_fingerprint=A,
                revision=1, previous_state=None, state='PREPARED', recorded_at=NOW)
    data.update(changes)
    return ResearchJobTransition(**data)


def intent(**changes):
    data = dict(journal_id='journal-1', journal_sequence=1,
                previous_journal_fingerprint='0' * 64, intent_id='intent-1',
                revision=1, previous_state=None, state='PREPARED',
                recorded_at=NOW, market='BTC', account_fingerprint=A,
                client_order_id='cid-1', request_fingerprint=B)
    data.update(changes)
    return IntentJournalTransition(**data)


def test_research_happy_path_and_immutable_binding():
    p = research()
    running = research(revision=2, previous_state='PREPARED', state='RUNNING',
                       recorded_at=NOW + timedelta(seconds=1))
    completed = research(revision=3, previous_state='RUNNING', state='COMPLETED',
                         recorded_at=NOW + timedelta(seconds=3), receipt=receipt())
    validate_research_history([p, running, completed])
    assert completed.receipt.authority == 'NONE'
    assert completed.receipt.execution_eligible is False
    with pytest.raises((TypeError, ValidationError)):
        completed.state = 'RUNNING'
    assert ResearchJobTransition.model_validate_json(completed.model_dump_json()) == completed


def test_research_interrupted_requires_explicit_new_job_for_replay():
    rows = [research(), research(revision=2, previous_state='PREPARED', state='RUNNING',
                                 recorded_at=NOW + timedelta(seconds=1)),
            research(revision=3, previous_state='RUNNING', state='INTERRUPTED',
                     recorded_at=NOW + timedelta(seconds=2)),
            research(revision=4, previous_state='INTERRUPTED', state='REPLAYABLE',
                     recorded_at=NOW + timedelta(seconds=3))]
    validate_research_history(rows)
    with pytest.raises(ValidationError):
        research(revision=5, previous_state='REPLAYABLE', state='RUNNING')
    with pytest.raises(ValidationError):
        research(revision=3, previous_state='RUNNING', state='CANCELED')


@pytest.mark.parametrize('changes', [
    {'revision': 2},
    {'state': 'RUNNING'},
    {'state': 'COMPLETED'},
    {'state': 'RUNNING', 'previous_state': 'COMPLETED', 'revision': 2},
    {'state': 'CANCELED', 'receipt': receipt()},
    {'state': 'COMPLETED', 'revision': 2, 'previous_state': 'RUNNING', 'receipt': receipt(job_id='wrong')},
    {'state': 'COMPLETED', 'revision': 2, 'previous_state': 'RUNNING', 'receipt': receipt(request_fingerprint=B)},
    {'state': 'COMPLETED', 'revision': 2, 'previous_state': 'RUNNING', 'receipt': receipt(), 'recorded_at': NOW},
    {'job_id': '../directory'},
    {'operation': 'historical_catalog'},
    {'request_fingerprint': 'x' * 64},
    {'recorded_at': datetime(2026, 12, 21)},
    {'password': 'private'},
])
def test_invalid_research_fact_fails_closed(changes):
    with pytest.raises(ValidationError):
        research(**changes)


def test_research_history_rejects_reorder_or_changed_job():
    a = research()
    b = research(revision=2, previous_state='PREPARED', state='RUNNING',
                 recorded_at=NOW + timedelta(seconds=1))
    with pytest.raises(ValueError):
        validate_research_history([b, a])
    with pytest.raises(ValueError):
        validate_research_history([a, b.model_copy(update={'job_id': 'other'})])
    with pytest.raises(ValueError):
        validate_research_history([a, b.model_copy(update={'request_fingerprint': B})])
    with pytest.raises(ValueError):
        validate_research_history([a, b.model_copy(update={'recorded_at': NOW - timedelta(seconds=1)})])


@pytest.mark.parametrize('changes', [
    {'receipt_size_bytes': 0}, {'receipt_size_bytes': 33_554_433},
    {'committed_at': NOW - timedelta(seconds=1)},
    {'canonical_body_sha256': 'F' * 64},
    {'read_only': False}, {'execution_eligible': True}, {'authority': 'SIGN'},
    {'receipt_id': '../../secret'}, {'private_key': 'secret'},
])
def test_invalid_receipt_pointer_fails_closed(changes):
    with pytest.raises(ValidationError):
        receipt(**changes)


def test_intent_uncertain_and_authoritative_recovery():
    prepared = intent()
    send_fence = intent(revision=2, journal_sequence=3, previous_state='PREPARED',
                        state='MAY_HAVE_SENT', recorded_at=NOW + timedelta(seconds=1))
    uncertain = intent(revision=3, journal_sequence=4, previous_state='MAY_HAVE_SENT',
                       state='UNKNOWN', recorded_at=NOW + timedelta(seconds=2))
    venue_open = intent(revision=4, journal_sequence=7, previous_state='UNKNOWN',
                        state='OPEN', origin='VENUE_ORDER_STATUS',
                        venue_evidence_fingerprint=A, venue_order_id='91711',
                        recorded_at=NOW + timedelta(seconds=3))
    cancel_pending = intent(revision=5, journal_sequence=10, previous_state='OPEN',
                            state='CANCEL_PENDING', recorded_at=NOW + timedelta(seconds=4))
    cancel_fence = intent(revision=6, journal_sequence=11, previous_state='CANCEL_PENDING',
                          state='CANCEL_MAY_HAVE_SENT', recorded_at=NOW + timedelta(seconds=5))
    cancelled = intent(revision=7, journal_sequence=14, previous_state='CANCEL_MAY_HAVE_SENT',
                       state='CANCELLED', origin='VENUE_ORDER_STATUS', venue_evidence_fingerprint=B,
                       recorded_at=NOW + timedelta(seconds=6))
    validate_intent_history([prepared, send_fence, uncertain, venue_open, cancel_pending, cancel_fence, cancelled])
    assert cancelled.authority == 'NONE' and cancelled.read_only is True
    assert IntentJournalTransition.model_validate_json(cancelled.model_dump_json()) == cancelled


@pytest.mark.parametrize('changes', [
    {'revision': 2},
    {'state': 'MAY_HAVE_SENT'},
    {'state': 'ACKNOWLEDGED'},
    {'state': 'FILLED', 'origin': 'VENUE_FILL_HISTORY', 'venue_evidence_fingerprint': A},
    {'revision': 2, 'previous_state': 'PREPARED', 'state': 'OPEN'},
    {'revision': 2, 'previous_state': 'PREPARED', 'state': 'CANCEL_MAY_HAVE_SENT'},
    {'revision': 2, 'previous_state': 'PREPARED', 'state': 'CANCELLED', 'origin': 'VENUE_ORDER_STATUS'},
    {'origin': 'VENUE_ORDER_STATUS'},
    {'origin': 'LOCAL', 'venue_evidence_fingerprint': A},
    {'network': 'MAINNET'},
    {'market': 'xyz:HOOD'},
    {'journal_sequence': 0},
    {'account_fingerprint': 'z' * 64},
    {'recorded_at': datetime(2026, 12, 21)},
    {'private_key': 'secret'},
])
def test_intent_unknown_or_unsupported_facts_fail_closed(changes):
    with pytest.raises(ValidationError):
        intent(**changes)


def test_intent_history_rejects_account_market_rebinding_and_gaps():
    p = intent()
    s = intent(revision=2, previous_state='PREPARED', state='MAY_HAVE_SENT',
               journal_sequence=2, recorded_at=NOW + timedelta(seconds=1))
    for changed in ({'market': 'ETH'}, {'account_fingerprint': B}, {'revision': 3},
                    {'journal_sequence': 1}, {'recorded_at': NOW - timedelta(seconds=1)}):
        with pytest.raises(ValueError):
            validate_intent_history([p, s.model_copy(update=changed)])


def test_contracts_have_no_storage_or_execution_behaviors():
    assert not hasattr(IntentJournalTransition, 'submit_orders')
    assert not hasattr(ResearchJobTransition, 'restore')
    assert not hasattr(ResearchReceiptPointer, 'save')
    assert set(IntentJournalTransition.model_fields) == {'contract_version', 'journal_id',
        'journal_sequence', 'previous_journal_fingerprint', 'intent_id', 'revision',
        'previous_state', 'state', 'recorded_at', 'network', 'venue', 'market',
        'account_fingerprint', 'client_order_id', 'request_fingerprint',
        'source_fingerprint', 'origin', 'venue_evidence_fingerprint', 'venue_order_id',
        'read_only', 'authority'}


@pytest.mark.parametrize('data', [
    {'last_sequence': -1, 'last_entry_fingerprint': '0' * 64},
    {'last_sequence': 0, 'last_entry_fingerprint': A},
    {'last_sequence': 1, 'last_entry_fingerprint': '0' * 64},
    {'network': 'MAINNET'},
    {'clean_local_shutdown': 'true'},
    {'password': 'secret'},
])
def test_journal_manifest_rejects_untrusted_claims(data):
    kwargs = dict(journal_id='journal-1', account_fingerprint=A, created_at=NOW,
                  last_sequence=0, last_entry_fingerprint='0' * 64)
    kwargs.update(data)
    with pytest.raises(ValidationError):
        JournalManifest(**kwargs)


def test_journal_manifest_genesis_and_nonempty_head():
    genesis = JournalManifest(journal_id='journal-1', account_fingerprint=A,
                              created_at=NOW, last_sequence=0,
                              last_entry_fingerprint='0' * 64)
    assert genesis.authority == 'NONE'
    next_head = genesis.model_copy(update={'last_sequence': 2, 'last_entry_fingerprint': B})
    assert JournalManifest.model_validate_json(next_head.model_dump_json()) == next_head
