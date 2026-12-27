"""Bounded, normalized facts for the local Phase 19.2 store."""
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictInt, model_validator

from app.execution.venue_inventory import ACCOUNT, MAX_OPEN_ORDERS, client_cloid
from app.risk.authorization import fingerprint
from .contracts import Digest, IntentJournalTransition, RecoveryContract

Token = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$", min_length=32, max_length=32)]
ClientId = Annotated[str, Field(pattern=r"^hamm-[0-9a-f]{20,32}$", max_length=37)]
Cloid = Annotated[str, Field(pattern=r"^0x[0-9a-f]{32}$", max_length=34)]
Quantity = Annotated[Decimal, Field(ge=0, le=10**18, decimal_places=8, allow_inf_nan=False)]
FINAL = frozenset({"CANCELLED", "FILLED", "REJECTED"})
MAX_INTENTS = 512
MAX_EVENTS = 4096


def account_fingerprint(address):
    if not isinstance(address, str) or not ACCOUNT.fullmatch(address):
        raise ValueError("invalid venue account binding")
    return fingerprint(("HYPERLIQUID", "TESTNET", address.lower()))


class NormalizedIntent(RecoveryContract):
    mode: Literal["TESTNET"] = "TESTNET"
    network: Literal["TESTNET"] = "TESTNET"
    venue: Literal["HYPERLIQUID"] = "HYPERLIQUID"
    market: Literal["BTC", "ETH", "SOL"]
    asset_index: StrictInt = Field(ge=0, lt=10_000)
    size_decimals: StrictInt = Field(ge=0, le=6)
    client_order_id: ClientId
    cloid: Cloid
    side: Literal["BID", "ASK"]
    price: Quantity = Field(gt=0)
    size: Quantity = Field(gt=0)
    source_fingerprint: Digest | None = None

    @model_validator(mode="after")
    def normalized(self):
        if self.cloid != client_cloid(self.client_order_id):
            raise ValueError("intent client identity mismatch")
        if self.size != self.size.quantize(Decimal(1).scaleb(-self.size_decimals)):
            raise ValueError("intent size is not normalized")
        if self.price != self.price.to_integral_value():
            exponent = max(self.size_decimals - 6, min(0, self.price.adjusted() - 4))
            if self.price != self.price.quantize(Decimal(1).scaleb(exponent)):
                raise ValueError("intent price is not normalized")
        return self


class OrderEvidence(RecoveryContract):
    # For open inventory this is the independent observation clock. For point
    # status it is the exchange status clock, as in H-B.
    observed_at: AwareDatetime
    filled: Quantity


class IntentFact(RecoveryContract):
    kind: Literal["intent"] = "intent"
    generation: Token
    transition: IntentJournalTransition
    order: NormalizedIntent
    evidence: OrderEvidence | None = None


class InventoryFact(RecoveryContract):
    kind: Literal["inventory"] = "inventory"
    generation: Token
    observed_at: AwareDatetime
    account_fingerprint: Digest
    source_fingerprint: Digest
    scope_fingerprint: Digest
    inventory_fingerprint: Digest
    unmanaged_fingerprint: Digest
    unmanaged_count: StrictInt = Field(ge=0, lt=MAX_OPEN_ORDERS)
    matched_open_count: StrictInt = Field(ge=0, le=MAX_INTENTS)
    missing_count: StrictInt = Field(ge=0, le=MAX_INTENTS)
    source_compatible: Literal[True] = True
    # Phase 22 supplies a qualified account/fill ledger and consumption proof.
    account_economics_verified: Literal[False] = False


class VenueRecord(RecoveryContract):
    record_version: Literal["phase19-venue-record-v1"] = "phase19-venue-record-v1"
    sequence: StrictInt = Field(ge=1, le=MAX_EVENTS)
    previous: Digest
    recorded_at: AwareDatetime
    fact: Annotated[IntentFact | InventoryFact, Field(discriminator="kind")]
