import unittest


class PaymentStateMachineTests(unittest.TestCase):
    def test_outbound_payment_transitions(self):
        from spec.state_machine import advance_outbound_status

        status = "draft"
        status = advance_outbound_status(status, "funded")
        status = advance_outbound_status(status, "recipient_opened")
        status = advance_outbound_status(status, "sweep_broadcast")
        status = advance_outbound_status(status, "confirmations_reached")

        self.assertEqual("finalized", status)

    def test_inbound_claim_transitions(self):
        from spec.state_machine import advance_inbound_status

        status = "received_link"
        status = advance_inbound_status(status, "lookup_started")
        status = advance_inbound_status(status, "lookup_succeeded")
        status = advance_inbound_status(status, "finalize_started")
        status = advance_inbound_status(status, "confirmations_reached")

        self.assertEqual("finalized", status)

    def test_invalid_transition_raises(self):
        from spec.state_machine import InvalidStateTransition, advance_inbound_status

        with self.assertRaises(InvalidStateTransition):
            advance_inbound_status("received_link", "confirmations_reached")

    def test_cancel_and_expire_paths(self):
        from spec.state_machine import advance_inbound_status, advance_outbound_status

        self.assertEqual("cancelled", advance_outbound_status("pending_claim", "cancelled"))
        self.assertEqual("expired", advance_inbound_status("finalizing", "expired"))


if __name__ == "__main__":
    unittest.main()
