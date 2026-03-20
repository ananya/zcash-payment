import json
import unittest


class PaymentServiceTests(unittest.TestCase):
    def test_create_payment_returns_zip324_uri_and_redacts_logs(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        response = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "Welcome gift",
                "sender_wallet_account_id": "alice",
            },
        )

        self.assertEqual(201, response.status_code)
        self.assertIn("https://pay.testzcash.com:65536/payment/v1#", response.json["zip324_uri"])
        self.assertEqual("pending_claim", response.json["status"])
        log_dump = json.dumps(app.audit_log.entries)
        self.assertNotIn("key=", log_dump)
        self.assertNotIn(response.json["zip324_uri"], log_dump)

    def test_get_payment_reflects_lifecycle_transitions(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "Welcome gift",
                "sender_wallet_account_id": "alice",
            },
        ).json
        payment_id = created["payment_id"]
        claim_draft = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        ).json

        client.post_json(
            f"/v1/inbound/claims/{claim_draft['claim_id']}/events",
            {"event_type": "finalize_started", "sweep_txid": "sweep123"},
        )
        client.post_json(
            f"/v1/inbound/claims/{claim_draft['claim_id']}/events",
            {"event_type": "confirmations_reached", "confirmations": 10},
        )

        response = client.get_json(f"/v1/payments/{payment_id}")

        self.assertEqual(200, response.status_code)
        self.assertEqual("finalized", response.json["status"])
        self.assertEqual("sweep123", response.json["sweep_txid"])

    def test_cancel_handles_finalized_and_concurrent_claim_safely(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "Welcome gift",
                "sender_wallet_account_id": "alice",
            },
        ).json
        payment_id = created["payment_id"]
        claim_draft = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        ).json

        client.post_json(
            f"/v1/inbound/claims/{claim_draft['claim_id']}/events",
            {"event_type": "finalize_started", "sweep_txid": "race-tx"},
        )
        racing_cancel = client.post_json(f"/v1/payments/{payment_id}/cancel", {})
        client.post_json(
            f"/v1/inbound/claims/{claim_draft['claim_id']}/events",
            {"event_type": "confirmations_reached", "confirmations": 10},
        )
        finalized_cancel = client.post_json(f"/v1/payments/{payment_id}/cancel", {})

        self.assertEqual("finalizing", racing_cancel.json["status"])
        self.assertEqual("finalized", finalized_cancel.json["status"])

    def test_rejected_finalize_does_not_mutate_losing_claim(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "Welcome gift",
                "sender_wallet_account_id": "alice",
            },
        ).json
        payment_id = created["payment_id"]
        first_claim = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        ).json
        second_claim = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        ).json

        first_finalize = client.post_json(
            f"/v1/inbound/claims/{first_claim['claim_id']}/events",
            {"event_type": "finalize_started", "sweep_txid": "winner-sweep"},
        )
        second_finalize = client.post_json(
            f"/v1/inbound/claims/{second_claim['claim_id']}/events",
            {"event_type": "finalize_started", "sweep_txid": "loser-sweep"},
        )
        second_confirm = client.post_json(
            f"/v1/inbound/claims/{second_claim['claim_id']}/events",
            {"event_type": "confirmations_reached", "confirmations": 10},
        )

        self.assertEqual(200, first_finalize.status_code)
        self.assertEqual(400, second_finalize.status_code)
        self.assertEqual(400, second_confirm.status_code)
        self.assertEqual("claimable", app.service.claims[second_claim["claim_id"]]["status"])
        self.assertIsNone(app.service.claims[second_claim["claim_id"]]["sweep_txid"])
        self.assertEqual("finalizing", app.service.payments[payment_id].status)
        self.assertEqual("winner-sweep", app.service.payments[payment_id].sweep_txid)

    def test_stale_claim_cancel_keeps_payment_finalizing(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "Welcome gift",
                "sender_wallet_account_id": "alice",
            },
        ).json
        first_claim = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        ).json
        second_claim = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        ).json

        client.post_json(
            f"/v1/inbound/claims/{first_claim['claim_id']}/events",
            {"event_type": "finalize_started", "sweep_txid": "winner-sweep"},
        )
        stale_cancel = client.post_json(
            f"/v1/inbound/claims/{second_claim['claim_id']}/events",
            {"event_type": "cancelled"},
        )

        self.assertEqual(200, stale_cancel.status_code)
        self.assertEqual("cancelled", stale_cancel.json["status"])
        self.assertEqual("finalizing", stale_cancel.json["payment_status"])
        self.assertEqual("finalizing", app.service.payments[created["payment_id"]].status)

    def test_resolve_claim_preserves_large_amount_precision(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 9007199254740993,
                "description": "Large gift",
                "sender_wallet_account_id": "alice",
            },
        ).json

        resolved = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": created["funding_note_commitment"],
            },
        )

        self.assertEqual(200, resolved.status_code)
        self.assertEqual(9007199254740993, resolved.json["amount_zat"])

    def test_resolve_claim_rejects_secret_material(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        response = client.post_json(
            "/v1/inbound/claims/resolve",
            {
                "network": "testnet",
                "derived_note_commitment": "abc123",
                "key": "should-not-be-here",
            },
        )

        self.assertEqual(400, response.status_code)
        self.assertIn("secret", response.json["error"])

    def test_install_page_is_static_and_fragment_safe(self):
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        response = client.get_text("/install")

        self.assertEqual(200, response.status_code)
        self.assertIn("Install Zodl", response.text)
        self.assertNotIn("location.hash", response.text)
        self.assertNotIn("window.location", response.text)


if __name__ == "__main__":
    unittest.main()
