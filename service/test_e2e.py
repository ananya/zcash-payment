import unittest


class PaymentLinkEndToEndTests(unittest.TestCase):
    def test_sender_to_recipient_finalize_flow(self):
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
                "description": "Welcome to Zodl",
                "sender_wallet_account_id": "alice",
            },
        ).json

        draft = handle_incoming_payment_link(created["zip324_uri"])
        verified = verify_inbound_claim(draft, client)
        finalized = finalize_inbound_claim(
            verified,
            client,
            recipient_wallet_account_id="bob",
            confirmations=10,
        )
        payment = client.get_json(f"/v1/payments/{created['payment_id']}").json

        self.assertIn("Welcome to Zodl! Click this link in Zodl", created["share_message"])
        self.assertEqual("finalized", finalized.status)
        self.assertEqual("finalized", payment["status"])

    def test_sender_can_cancel_before_claim(self):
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
                "description": "Welcome to Zodl",
                "sender_wallet_account_id": "alice",
            },
        ).json

        cancelled = cancel_outbound_payment(created["payment_id"], client)

        self.assertEqual("cancelled", cancelled["status"])


if __name__ == "__main__":
    unittest.main()
