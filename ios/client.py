import hashlib
from dataclasses import replace

from spec.codec import PaymentLinkError, parse_payment_link
from spec.derivation import derive_note_commitment, key_bytes_from_bech32
from spec.domain import InboundClaim


class PaymentClaimError(ValueError):
    pass


def handle_incoming_payment_link(url):
    try:
        payload = parse_payment_link(url)
        key_bytes = key_bytes_from_bech32(payload.key_bech32)
        derived_note_commitment = derive_note_commitment(
            key_bytes=key_bytes,
            amount_zat=payload.amount_zat,
            description=payload.description,
            network=payload.network,
        )
    except PaymentLinkError as error:
        raise PaymentClaimError("invalid payment link") from error
    return InboundClaim(
        claim_id=None,
        network=payload.network,
        source_uri_hash=hashlib.sha256(url.encode("utf-8")).hexdigest(),
        derived_note_commitment=derived_note_commitment,
        discovered_txid=None,
        sweep_txid=None,
        status="received_link",
    )


def verify_inbound_claim(draft, service_client):
    response = service_client.post_json(
        "/v1/inbound/claims/resolve",
        {
            "network": draft.network,
            "derived_note_commitment": draft.derived_note_commitment,
        },
    )
    if response.status_code != 200:
        raise PaymentClaimError("unable to verify claim")
    status = response.json["status"]
    mapped_status = status if status in {"claimable", "finalizing", "finalized", "cancelled"} else "verifying"
    return replace(
        draft,
        claim_id=response.json["claim_id"],
        discovered_txid=response.json["funding_txid"],
        status=mapped_status,
    )


def finalize_inbound_claim(claimable, service_client, recipient_wallet_account_id, confirmations=10):
    if claimable.claim_id is None:
        raise PaymentClaimError("claim must be verified before finalization")
    if claimable.status not in {"claimable", "finalizing"}:
        raise PaymentClaimError("claim is not finalizable")
    sweep_txid = hashlib.sha256(
        f"{claimable.derived_note_commitment}:{recipient_wallet_account_id}".encode("utf-8")
    ).hexdigest()
    start_response = service_client.post_json(
        f"/v1/inbound/claims/{claimable.claim_id}/events",
        {"event_type": "finalize_started", "sweep_txid": sweep_txid},
    )
    if start_response.status_code != 200:
        raise PaymentClaimError("unable to finalize claim")
    status = start_response.json["status"]
    if confirmations >= 10:
        confirmation_response = service_client.post_json(
            f"/v1/inbound/claims/{claimable.claim_id}/events",
            {"event_type": "confirmations_reached", "confirmations": confirmations},
        )
        if confirmation_response.status_code != 200:
            raise PaymentClaimError("unable to finalize claim")
        status = confirmation_response.json["status"]
    return replace(claimable, sweep_txid=sweep_txid, status=status)


def cancel_outbound_payment(payment_id, service_client):
    response = service_client.post_json(f"/v1/payments/{payment_id}/cancel", {})
    if response.status_code != 200:
        raise PaymentClaimError("unable to cancel payment")
    return response.json


def open_universal_link(url, service_client):
    draft = handle_incoming_payment_link(url)
    return verify_inbound_claim(draft, service_client)
