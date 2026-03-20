import unittest


class AndroidParityTests(unittest.TestCase):
    def test_android_parity_for_claimable_flow(self):
        from android.client import handle_incoming_payment_link, verify_inbound_claim
        from service.app import create_app
        from service.client import ServiceClient

        app = create_app()
        client = ServiceClient(app)
        created = client.post_json(
            "/v1/payments",
            {
                "network": "testnet",
                "amount_zat": 10000000,
                "description": "hello",
                "sender_wallet_account_id": "alice",
            },
        ).json

        draft = handle_incoming_payment_link(created["zip324_uri"])
        verified = verify_inbound_claim(draft, client)

        self.assertEqual("claimable", verified.status)


if __name__ == "__main__":
    unittest.main()
