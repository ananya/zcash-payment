import unittest


def _bech32_polymod(values):
    generators = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for index, generator in enumerate(generators):
            if (top >> index) & 1:
                chk ^= generator
    return chk


def _bech32_hrp_expand(hrp):
    return [ord(char) >> 5 for char in hrp] + [0] + [ord(char) & 31 for char in hrp]


def _bech32_create_checksum(hrp, data):
    values = _bech32_hrp_expand(hrp) + data
    polymod = _bech32_polymod(values + [0, 0, 0, 0, 0, 0]) ^ 1
    return [(polymod >> 5 * (5 - index)) & 31 for index in range(6)]


def _convertbits(data, frombits, tobits, pad=True):
    acc = 0
    bits = 0
    result = []
    maxv = (1 << tobits) - 1
    max_acc = (1 << (frombits + tobits - 1)) - 1
    for value in data:
        if value < 0 or value >> frombits:
            raise ValueError("invalid data")
        acc = ((acc << frombits) | value) & max_acc
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            result.append((acc >> bits) & maxv)
    if pad:
        if bits:
            result.append((acc << (tobits - bits)) & maxv)
    elif bits >= frombits or ((acc << (tobits - bits)) & maxv):
        raise ValueError("invalid padding")
    return result


def fixture_key():
    charset = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
    hrp = "paykey"
    raw = bytes(range(32))
    data = _convertbits(raw, 8, 5)
    combined = data + _bech32_create_checksum(hrp, data)
    return hrp + "1" + "".join(charset[value] for value in combined)


class PaymentLinkCodecTests(unittest.TestCase):
    def test_round_trip_testnet_uri(self):
        from spec.codec import parse_payment_link, render_payment_link
        from spec.domain import PaymentLinkPayload

        payload = PaymentLinkPayload(
            network="testnet",
            amount_zat=123000000,
            amount_display="1.23",
            description="Payment for lunch",
            key_bech32=fixture_key(),
        )

        uri = render_payment_link(payload)
        parsed = parse_payment_link(uri)

        self.assertEqual(
            "https://pay.testzcash.com:65536/payment/v1#amount=1.23&desc=Payment+for+lunch&key="
            + fixture_key(),
            uri,
        )
        self.assertEqual(payload, parsed)

    def test_round_trip_mainnet_uri(self):
        from spec.codec import parse_payment_link, render_payment_link
        from spec.domain import PaymentLinkPayload

        payload = PaymentLinkPayload(
            network="mainnet",
            amount_zat=10000000,
            amount_display="0.1",
            description=None,
            key_bech32=fixture_key(),
        )

        uri = render_payment_link(payload)
        parsed = parse_payment_link(uri)

        self.assertEqual(
            "https://pay.withzcash.com:65536/payment/v1#amount=0.1&key=" + fixture_key(),
            uri,
        )
        self.assertEqual(payload, parsed)

    def test_rejects_wrong_host(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://example.com:65536/payment/v1#amount=1&key=" + fixture_key()
            )

    def test_rejects_wrong_port(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.withzcash.com:443/payment/v1#amount=1&key=" + fixture_key()
            )

    def test_rejects_wrong_path(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.withzcash.com:65536/v1#amount=1&key=" + fixture_key()
            )

    def test_rejects_wrong_parameter_order(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.testzcash.com:65536/payment/v1#key="
                + fixture_key()
                + "&amount=1"
            )

    def test_rejects_missing_key(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link("https://pay.testzcash.com:65536/payment/v1#amount=1")

    def test_rejects_unknown_parameter(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.testzcash.com:65536/payment/v1#amount=1&key="
                + fixture_key()
                + "&cmu=abc"
            )

    def test_rejects_malformed_bech32_key(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.testzcash.com:65536/payment/v1#amount=1&key=notabech32"
            )

    def test_rejects_amount_with_too_many_decimals(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.testzcash.com:65536/payment/v1#amount=0.123456789&key="
                + fixture_key()
            )

    def test_rejects_grouping_separators(self):
        from spec.codec import PaymentLinkError, parse_payment_link

        with self.assertRaises(PaymentLinkError):
            parse_payment_link(
                "https://pay.testzcash.com:65536/payment/v1#amount=1,000&key="
                + fixture_key()
            )

    def test_normalizes_amount_display(self):
        from spec.codec import normalize_amount

        self.assertEqual("1.23", normalize_amount("001.23000000"))
        self.assertEqual("0", normalize_amount("0"))
        self.assertEqual("0.1", normalize_amount("0.10000000"))

    def test_encodes_and_decodes_description(self):
        from spec.codec import parse_payment_link, render_payment_link
        from spec.domain import PaymentLinkPayload

        payload = PaymentLinkPayload(
            network="testnet",
            amount_zat=100000,
            amount_display="0.001",
            description="coffee & bagel",
            key_bech32=fixture_key(),
        )

        uri = render_payment_link(payload)
        parsed = parse_payment_link(uri)

        self.assertIn("desc=coffee+%26+bagel", uri)
        self.assertEqual("coffee & bagel", parsed.description)

    def test_derives_reference_note_commitment(self):
        from spec.derivation import derive_note_commitment, key_bytes_from_bech32

        key_bytes = key_bytes_from_bech32(fixture_key())
        note_commitment = derive_note_commitment(
            key_bytes=key_bytes,
            amount_zat=100001,
            description="gift",
            network="testnet",
        )

        self.assertEqual(64, len(note_commitment))
        self.assertNotEqual(
            note_commitment,
            derive_note_commitment(
                key_bytes=key_bytes,
                amount_zat=100002,
                description="gift",
                network="testnet",
            ),
        )


if __name__ == "__main__":
    unittest.main()
