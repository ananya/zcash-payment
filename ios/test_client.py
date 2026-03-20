import unittest


class IOSClientTests(unittest.TestCase):
    def test_handle_incoming_payment_link_creates_received_draft(self):
        from ios.client import handle_incoming_payment_link
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "welcome",
                "sender_wallet_account_id": "alice",
            },
        ).json

        draft = handle_incoming_payment_link(created["zip324_uri"])

        self.assertEqual("received_link", draft.status)
        self.assertEqual(created["funding_note_commitment"], draft.derived_note_commitment)

    def test_malformed_links_raise_safe_error(self):
        from ios.client import PaymentClaimError, handle_incoming_payment_link

        with self.assertRaises(PaymentClaimError):
            handle_incoming_payment_link("https://example.com/not-a-valid-link")

    def test_verify_shows_claimable_not_received(self):
        from ios.client import handle_incoming_payment_link, verify_inbound_claim
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "welcome",
                "sender_wallet_account_id": "alice",
            },
        ).json

        draft = handle_incoming_payment_link(created["zip324_uri"])
        verified = verify_inbound_claim(draft, client)

        self.assertEqual("claimable", verified.status)

    def test_finalize_waits_for_confirmation_threshold(self):
        from ios.client import (
            finalize_inbound_claim,
            handle_incoming_payment_link,
            verify_inbound_claim,
        )
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "welcome",
                "sender_wallet_account_id": "alice",
            },
        ).json
        draft = handle_incoming_payment_link(created["zip324_uri"])
        verified = verify_inbound_claim(draft, client)

        finalizing = finalize_inbound_claim(verified, client, recipient_wallet_account_id="bob", confirmations=0)
        finalized = finalize_inbound_claim(
            verified, client, recipient_wallet_account_id="bob", confirmations=10
        )

        self.assertEqual("finalizing", finalizing.status)
        self.assertEqual("finalized", finalized.status)

    def test_sender_cancellation_updates_backend_state(self):
        from ios.client import cancel_outbound_payment
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "welcome",
                "sender_wallet_account_id": "alice",
            },
        ).json

        cancelled = cancel_outbound_payment(created["payment_id"], client)
        payment = client.get_json(f"/v1/payments/{created['payment_id']}").json

        self.assertEqual("cancelled", cancelled["status"])
        self.assertEqual("cancelled", payment["status"])

    def test_finalize_raises_when_backend_rejects_event(self):
        from ios.client import (
            PaymentClaimError,
            cancel_outbound_payment,
            finalize_inbound_claim,
            handle_incoming_payment_link,
            verify_inbound_claim,
        )
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "welcome",
                "sender_wallet_account_id": "alice",
            },
        ).json
        draft = handle_incoming_payment_link(created["zip324_uri"])
        verified = verify_inbound_claim(draft, client)
        cancel_outbound_payment(created["payment_id"], client)

        with self.assertRaises(PaymentClaimError):
            finalize_inbound_claim(verified, client, recipient_wallet_account_id="bob", confirmations=10)

        payment = client.get_json(f"/v1/payments/{created['payment_id']}").json
        self.assertEqual("cancelled", payment["status"])

    def test_cold_start_universal_link_flow(self):
        from ios.client import open_universal_link
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "welcome",
                "sender_wallet_account_id": "alice",
            },
        ).json

        claim = open_universal_link(created["zip324_uri"], client)

        self.assertEqual("claimable", claim.status)


if __name__ == "__main__":
    unittest.main()
