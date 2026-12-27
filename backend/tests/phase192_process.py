"""Unsigned fixture controller and disposable process for real crash boundaries."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from decimal import Decimal
import errno
import json
import os
from pathlib import Path
import signal
import sys
from threading import Event, Lock, Thread
from time import sleep

from app.execution.venue_inventory import TESTNET_URL, client_cloid
from app.market_data.models import utcnow as now
from app.recovery import files
from app.recovery.venue_facts import NormalizedIntent, OrderEvidence, account_fingerprint
from app.recovery.venue_journal import VenueIntentJournal, VenueJournalError
from app.recovery.venue_reconciliation import InventoryBinding, reconcile_fixture

ADDRESS = "0x" + "a" * 40
ACCOUNT = account_fingerprint(ADDRESS)
SOURCE = "b" * 64
INTENT = "c" * 32
CLIENT = "hamm-" + "d" * 20


def order(**kwargs):
    fields = dict(market="ETH", asset_index=1, size_decimals=4, client_order_id=CLIENT, cloid=client_cloid(CLIENT),
                  side="BID", price="3000", size="0.01", source_fingerprint=SOURCE)
    return NormalizedIntent(**(fields | kwargs))


def binding(venue, **kwargs):
    # The fixture's independently supplied envelope knows the expected lengths.
    counts = {"": 0, "xyz": 0}
    for entry in venue.read()["open"]:
        counts[entry["coin"].rpartition(":")[0]] += 1
    fields = dict(account_fingerprint=ACCOUNT, source_fingerprint=SOURCE, observed_at=now(), scope_counts=counts,
                  core={"ETH": {"asset_index": 1, "size_decimals": 4}})
    return InventoryBinding(**(fields | kwargs))


def row(**kwargs):
    return dict(oid=12, coin="ETH", side="B", limitPx="3000", origSz="0.01", sz="0.01",
                cloid=client_cloid(CLIENT)) | kwargs


def terminal(raw, *, status="canceled", at=None):
    return {"status": "order", "order": {"order": raw, "status": status,
                                        "statusTimestamp": int((at or now()).timestamp() * 1000)}}


class FixtureVenue:
    base_url = TESTNET_URL

    def __init__(self, path=None):
        self.path = path
        self.data = {"open": [], "terminal": {}, "calls": []}
        self.point_checks = 0

    def read(self):
        return json.loads(self.path.read_text()) if self.path is not None and self.path.exists() else self.data

    def save(self, data):
        self.data = data
        if self.path is not None:
            with self.path.open("w") as out:
                json.dump(data, out)
                out.flush()
                os.fsync(out.fileno())

    def perp_dexs(self):
        return [None, {"name": "xyz"}]

    def frontend_open_orders(self, address, scope):
        assert address == ADDRESS
        return [entry for entry in self.read()["open"] if entry["coin"].rpartition(":")[0] == scope]

    def query_order_by_oid(self, address, oid):
        assert address == ADDRESS
        self.point_checks += 1
        return self.read()["terminal"].get(str(oid))

    def query_order_by_cloid(self, address, cloid):
        assert address == ADDRESS
        self.point_checks += 1
        return next((entry for entry in self.read()["terminal"].values()
                     if entry["order"]["order"]["cloid"] == cloid), None)

    def send(self):
        data = self.read()
        data["calls"].append("submit")
        data["open"].append(row())
        self.save(data)
        return "12", OrderEvidence(observed_at=now(), filled=Decimal(0))

    def cancel(self, oid):
        data = self.read()
        data["calls"].append("cancel")
        raw = data["open"].pop(0)
        assert str(raw["oid"]) == oid
        sleep(.002)
        data["terminal"][oid] = terminal(raw)
        self.save(data)


def submit(journal, transport, *, before_effect=lambda: None, replaces=None):
    if replaces is not None:
        # This fixture has no independent accounting/quote authorization.
        raise PermissionError("replacement account and quote evidence required")
    journal.advance_local(INTENT, "MAY_HAVE_SENT")
    before_effect()
    oid, evidence = transport()
    journal.observe(INTENT, "ACKNOWLEDGED", "SDK_ORDER_RESPONSE", oid, evidence)


def cancel(journal, venue, *, transport=None, before_effect=lambda: None):
    status = reconcile_fixture(journal, venue, ADDRESS, binding(venue))
    owned = next(item for item in journal.snapshot() if item.transition.intent_id == INTENT)
    if not status["reconciliation_fresh"] or owned.transition.state not in {"OPEN", "PARTIALLY_FILLED"}:
        raise PermissionError("fixture cancel requires independently matched active ownership")
    prior = journal.advance_local(INTENT, "CANCEL_PENDING")
    journal.advance_local(INTENT, "CANCEL_MAY_HAVE_SENT")
    before_effect()
    (transport or venue.cancel)(prior.transition.venue_order_id)
    # External cancel acknowledgements do not change the journal.


class FixtureWorker:
    """Test-only holder for one actual unsigned callback, even after waiter timeout."""

    def __init__(self, journal):
        self.journal = journal
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.lock = Lock()
        self.active = None
        self.closing = False

    def run(self, action, *args, timeout=15):
        with self.lock:
            if self.closing or (self.active is not None and not self.active.done()):
                raise RuntimeError("fixture callback still owned")
            self.active = active = self.executor.submit(action, *args)
        return active.result(timeout)

    def close(self):
        with self.lock:
            self.closing = True
        self.executor.shutdown(wait=True)
        self.journal.close()


def forbid_private_transport():
    from eth_account import Account
    from hyperliquid.exchange import Exchange
    from hyperliquid.info import Info

    def forbidden(*args, **kwargs):
        os._exit(90)

    Account.from_key = Account.sign_message = Account.create = Account.sign_transaction = forbidden
    Exchange.__new__ = Exchange.__init__ = Exchange.order = Exchange.cancel = forbidden
    Exchange.cancel_by_cloid = Exchange.update_leverage = Exchange._post_action = forbidden
    Info.__init__ = forbidden


def kill(*args):
    os.kill(os.getpid(), signal.SIGKILL)


def fail_write(*args):
    raise OSError(errno.ENOSPC, "fixture")


def main():
    forbid_private_transport()
    boundary, root, provider = sys.argv[1:4]
    journal = VenueIntentJournal(root, "f" * 64 if boundary == "wrong_account" else ACCOUNT)
    venue = FixtureVenue(Path(provider))
    try:
        journal.open(initialize=boundary not in {"restore", "restore_unchecked", "wrong_account", "locked"})
    except VenueJournalError:
        assert boundary in {"restore", "restore_unchecked", "wrong_account", "locked"}
        print(json.dumps(journal.diagnostics()))
        return
    try:
        if boundary in {"restore", "restore_unchecked"}:
            if boundary == "restore":
                reconcile_fixture(journal, venue, ADDRESS, binding(venue))
            print(json.dumps({"status": journal.diagnostics(),
                              "states": [item.transition.state for item in journal.snapshot()],
                              "calls": venue.read()["calls"]}))
            return
        if boundary == "locked":
            print("locked", flush=True)
            sys.stdin.readline()
            return
        if boundary == "empty":
            venue.save({"open": [row(coin="xyz:GOLD", cloid=None)], "terminal": {}, "calls": []})
            kill()
        if boundary == "before_prepare":
            kill()
        journal.prepare(INTENT, order())
        if boundary == "held":
            worker = FixtureWorker(journal)
            entered, release = Event(), Event()

            def held():
                entered.set()
                assert release.wait(15)
                return venue.send()

            try:
                worker.run(submit, journal, held, timeout=.05)
            except TimeoutError:
                assert entered.wait(5)
            else:
                raise AssertionError("callback returned before release")
            stopping = Thread(target=worker.close)
            stopping.start()
            try:
                print("draining", flush=True)
                assert sys.stdin.readline() == "release\n"
            finally:
                release.set()
                stopping.join(10)
            assert not stopping.is_alive() and not journal.ready
            print(json.dumps(venue.read()["calls"]))
            return
        if boundary == "prepared":
            kill()
        if boundary == "full":
            journal._write = fail_write
            try:
                submit(journal, venue.send)
            except VenueJournalError:
                assert not journal.ready and not venue.read()["calls"]
                print(json.dumps(journal.diagnostics()))
                return
            raise AssertionError("effect crossed failed fence")
        if boundary == "before_witness":
            files.publish = kill
            submit(journal, venue.send)
        if boundary == "fence":
            submit(journal, venue.send, before_effect=kill)
        if boundary == "issued":
            def send_then_kill():
                venue.send()
                kill()
            submit(journal, send_then_kill)
        if boundary == "before_ack_commit":
            journal.observe = kill
        submit(journal, venue.send)
        if boundary == "ack":
            kill()
        if boundary == "inventory_read":
            venue.frontend_open_orders = kill
            reconcile_fixture(journal, venue, ADDRESS, binding(venue))
        if boundary == "close_checkpoint":
            journal._checkpoint = kill
            return
        if boundary == "cancel_pending":
            journal.advance_local(INTENT, "CANCEL_PENDING")
            kill()
        if boundary == "cancel_fence":
            cancel(journal, venue, before_effect=kill)
        if boundary == "cancel_lost":
            def cancel_then_kill(oid):
                venue.cancel(oid)
                kill()
            cancel(journal, venue, transport=cancel_then_kill)
        if boundary in {"partial", "terminal_fill", "before_partial_commit"}:
            venue.save(venue.read() | {"open": [row(sz="0.004")]})
            if boundary == "before_partial_commit":
                journal._write = kill
            reconcile_fixture(journal, venue, ADDRESS, binding(venue))
            if boundary == "terminal_fill":
                sleep(.002)
                venue.save(venue.read() | {"open": [], "terminal": {"12": terminal(row(sz="0"), status="filled")}})
            kill()
        raise AssertionError("unknown boundary")
    finally:
        journal.close()


if __name__ == "__main__":
    main()
