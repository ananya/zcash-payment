from dataclasses import dataclass
from typing import Optional


@dataclass(eq=True)
class PaymentLinkPayload:
    network: str
    amount_zat: int
    amount_display: str
    description: Optional[str]
    key_bech32: str


@dataclass(eq=True)
class OutboundPayment:
    payment_id: str
    network: str
    payment_index: int
    zip324_uri: str
    funding_txid: Optional[str]
    funding_note_commitment: Optional[str]
    status: str
    created_at: str
    updated_at: str
    share_message: str
    sweep_txid: Optional[str] = None


@dataclass(eq=True)
class InboundClaim:
    claim_id: Optional[str]
    network: str
    source_uri_hash: str
    derived_note_commitment: str
    discovered_txid: Optional[str]
    sweep_txid: Optional[str]
    status: str

