import hashlib
import hmac
import json
import uuid
from dataclasses import asdict
from datetime import datetime, timezone

from spec.bech32 import encode_bech32
from spec.codec import format_amount_zat, parse_payment_link, render_payment_link
from spec.derivation import derive_note_commitment
from spec.domain import OutboundPayment, PaymentLinkPayload
from spec.state_machine import advance_inbound_status, advance_outbound_status


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class AuditLog:
    def __init__(self):
        self.entries = []

    def record(self, message, payload=None):
        entry = {"message": message}
        if payload is not None:
            entry["payload"] = self._sanitize(payload)
        self.entries.append(entry)

    def _sanitize(self, value):
        if isinstance(value, dict):
            sanitized = {}
            for key, item in value.items():
                lowered = key.lower()
                if lowered in {"key", "zip324_uri", "uri", "share_message"}:
                    sanitized[key] = "[REDACTED]"
                else:
                    sanitized[key] = self._sanitize(item)
            return sanitized
        if isinstance(value, list):
            return [self._sanitize(item) for item in value]
        if isinstance(value, str) and "#amount=" in value and "&key=" in value:
            return "[REDACTED]"
        return value


class ReferenceWalletEngine:
    def __init__(self):
        self.counters = {}

    def create_payment(self, network, amount_zat, description, sender_wallet_account_id):
        counter_key = (network, sender_wallet_account_id)
        payment_index = self.counters.get(counter_key, 0)
        self.counters[counter_key] = payment_index + 1
        seed_material = f"{network}:{sender_wallet_account_id}:{payment_index}".encode("utf-8")
        key_bytes = hmac.new(b"zodl-reference-wallet", seed_material, hashlib.sha256).digest()
        key_bech32 = encode_bech32("paykey", key_bytes)
        payload = PaymentLinkPayload(
            network=network,
            amount_zat=amount_zat,
            amount_display=format_amount_zat(amount_zat),
            description=description,
            key_bech32=key_bech32,
        )
        zip324_uri = render_payment_link(payload)
        commitment = derive_note_commitment(
            key_bytes=key_bytes,
            amount_zat=amount_zat,
            description=description,
            network=network,
        )
        funding_txid = hashlib.sha256(f"funding:{commitment}".encode("utf-8")).hexdigest()
        return {
            "payment_index": payment_index,
            "zip324_uri": zip324_uri,
            "funding_note_commitment": commitment,
            "funding_txid": funding_txid,
            "amount_display": payload.amount_display,
        }


class PaymentLinkService:
    def __init__(self):
        self.audit_log = AuditLog()
        self.wallet = ReferenceWalletEngine()
        self.payments = {}
        self.commitment_index = {}
        self.claims = {}

    def create_payment(self, payload):
        generated = self.wallet.create_payment(
            network=payload["network"],
            amount_zat=payload["amount_zat"],
            description=payload.get("description"),
            sender_wallet_account_id=payload["sender_wallet_account_id"],
        )
        timestamp = utc_now()
        payment_id = str(uuid.uuid4())
        share_message = (
            "Welcome to Zodl! Click this link in Zodl to claim "
            f"{generated['amount_display']}. {generated['zip324_uri']}"
        )
        outbound = OutboundPayment(
            payment_id=payment_id,
            network=payload["network"],
            payment_index=generated["payment_index"],
            zip324_uri=generated["zip324_uri"],
            funding_txid=generated["funding_txid"],
            funding_note_commitment=generated["funding_note_commitment"],
            status="pending_claim",
            created_at=timestamp,
            updated_at=timestamp,
            share_message=share_message,
        )
        self.payments[payment_id] = outbound
        self.commitment_index[outbound.funding_note_commitment] = payment_id
        return outbound

    def get_payment(self, payment_id):
        return self.payments.get(payment_id)

    def cancel_payment(self, payment_id):
        payment = self.payments[payment_id]
        if payment.status in {"pending_claim", "funding", "draft"}:
            payment.status = advance_outbound_status(payment.status, "cancelled")
            payment.updated_at = utc_now()
        return payment

    def resolve_claim(self, payload):
        secret_keys = {"key", "zip324_uri", "uri"}
        if secret_keys.intersection(payload):
            raise ValueError("secret material is not accepted by this endpoint")
        payment_id = self.commitment_index.get(payload["derived_note_commitment"])
        if payment_id is None:
            return None
        payment = self.payments[payment_id]
        claim_id = str(uuid.uuid4())
        claim_status = "claimable"
        if payment.status == "cancelled":
            claim_status = "cancelled"
        elif payment.status in {"finalizing", "finalized"}:
            claim_status = payment.status
        claim = {
            "claim_id": claim_id,
            "payment_id": payment_id,
            "network": payment.network,
            "derived_note_commitment": payment.funding_note_commitment,
            "status": claim_status,
            "discovered_txid": payment.funding_txid,
            "sweep_txid": payment.sweep_txid,
        }
        self.claims[claim_id] = claim
        return {
            "claim_id": claim_id,
            "funding_txid": payment.funding_txid,
            "block_height": 1,
            "status": claim_status,
            "amount_zat": self._amount_from_uri(payment.zip324_uri),
        }

    def record_claim_event(self, claim_id, payload):
        claim = self.claims[claim_id]
        payment = self.payments[claim["payment_id"]]
        event_type = payload["event_type"]
        if event_type == "finalize_started":
            if claim["status"] == "finalizing":
                return {"claim_id": claim_id, "status": claim["status"], "payment_status": payment.status}
            next_claim_status = advance_inbound_status(claim["status"], "finalize_started")
            next_payment_status = advance_outbound_status(payment.status, "sweep_broadcast")
            sweep_txid = payload.get("sweep_txid")
            claim["status"] = next_claim_status
            claim["sweep_txid"] = sweep_txid
            payment.status = next_payment_status
            payment.sweep_txid = sweep_txid
            payment.updated_at = utc_now()
        elif event_type == "confirmations_reached":
            confirmations = payload.get("confirmations", 0)
            if confirmations >= 10:
                next_claim_status = advance_inbound_status(claim["status"], "confirmations_reached")
                next_payment_status = advance_outbound_status(payment.status, "confirmations_reached")
                claim["status"] = next_claim_status
                payment.status = next_payment_status
                payment.updated_at = utc_now()
        elif event_type == "cancelled":
            next_claim_status = advance_inbound_status(claim["status"], "cancelled")
            next_payment_status = advance_outbound_status(payment.status, "cancelled")
            claim["status"] = next_claim_status
            payment.status = next_payment_status
            payment.updated_at = utc_now()
        return {"claim_id": claim_id, "status": claim["status"], "payment_status": payment.status}

    def _amount_from_uri(self, uri):
        return parse_payment_link(uri).amount_zat


class PaymentLinkApp:
    def __init__(self):
        self.service = PaymentLinkService()
        self.audit_log = self.service.audit_log

    def __call__(self, environ, start_response):
        method = environ["REQUEST_METHOD"]
        path = environ["PATH_INFO"]
        payload = self._load_json(environ)
        self.audit_log.record(f"{method} {path}", payload)

        try:
            if method == "POST" and path == "/v1/payments":
                response, status = self._create_payment(payload)
            elif method == "GET" and path.startswith("/v1/payments/"):
                payment_id = path.rsplit("/", 1)[1]
                response, status = self._get_payment(payment_id)
            elif method == "POST" and path.endswith("/cancel") and path.startswith("/v1/payments/"):
                payment_id = path.split("/")[3]
                response, status = self._cancel_payment(payment_id)
            elif method == "POST" and path == "/v1/inbound/claims/resolve":
                response, status = self._resolve_claim(payload)
            elif method == "POST" and path.startswith("/v1/inbound/claims/") and path.endswith("/events"):
                claim_id = path.split("/")[4]
                response, status = self._record_claim_event(claim_id, payload)
            elif method == "GET" and path == "/.well-known/apple-app-site-association":
                response, status = self._apple_app_site_association(), "200 OK"
            elif method == "GET" and path == "/.well-known/assetlinks.json":
                response, status = self._asset_links(), "200 OK"
            elif method == "GET" and path == "/install":
                response, status = self._install_page(), "200 OK"
                start_response(status, [("Content-Type", "text/html; charset=utf-8")])
                return [response.encode("utf-8")]
            else:
                response, status = {"error": "not found"}, "404 Not Found"
        except KeyError:
            response, status = {"error": "not found"}, "404 Not Found"
        except ValueError as error:
            response, status = {"error": str(error)}, "400 Bad Request"

        start_response(status, [("Content-Type", "application/json")])
        return [json.dumps(response).encode("utf-8")]

    def _load_json(self, environ):
        if environ["REQUEST_METHOD"] != "POST":
            return None
        length = int(environ.get("CONTENT_LENGTH") or "0")
        if length == 0:
            return {}
        raw = environ["wsgi.input"].read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _create_payment(self, payload):
        required = {"network", "amount_zat", "sender_wallet_account_id"}
        if not required.issubset(payload):
            raise ValueError("missing required fields")
        payment = self.service.create_payment(payload)
        return {
            "payment_id": payment.payment_id,
            "zip324_uri": payment.zip324_uri,
            "share_message": payment.share_message,
            "status": payment.status,
            "funding_note_commitment": payment.funding_note_commitment,
        }, "201 Created"

    def _get_payment(self, payment_id):
        payment = self.service.get_payment(payment_id)
        if payment is None:
            raise KeyError(payment_id)
        response = asdict(payment)
        return response, "200 OK"

    def _cancel_payment(self, payment_id):
        payment = self.service.get_payment(payment_id)
        if payment is None:
            raise KeyError(payment_id)
        updated = self.service.cancel_payment(payment_id)
        return {
            "payment_id": updated.payment_id,
            "status": updated.status,
            "sweep_txid": updated.sweep_txid,
        }, "200 OK"

    def _resolve_claim(self, payload):
        if payload is None:
            raise ValueError("missing request body")
        required = {"network", "derived_note_commitment"}
        if not required.issubset(payload):
            raise ValueError("missing required fields")
        claim = self.service.resolve_claim(payload)
        if claim is None:
            return {"error": "claim not found"}, "404 Not Found"
        return claim, "200 OK"

    def _record_claim_event(self, claim_id, payload):
        if payload is None or "event_type" not in payload:
            raise ValueError("event_type is required")
        result = self.service.record_claim_event(claim_id, payload)
        return result, "200 OK"

    def _apple_app_site_association(self):
        return {
            "applinks": {
                "apps": [],
                "details": [
                    {
                        "appID": "TEAMID.co.zcash.zodl",
                        "paths": ["/install", "/payment/*"],
                    }
                ],
            }
        }

    def _asset_links(self):
        return [
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": {
                    "namespace": "android_app",
                    "package_name": "co.zcash.zodl",
                    "sha256_cert_fingerprints": ["00:11:22:33:44:55"],
                },
            }
        ]

    def _install_page(self):
        return (
            "<!doctype html><html><head><title>Install Zodl</title></head>"
            "<body><main><h1>Install Zodl</h1>"
            "<p>Open this page on your phone to install Zodl and claim your payment link.</p>"
            "</main></body></html>"
        )


def create_app():
    return PaymentLinkApp()
