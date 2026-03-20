import re
from decimal import Decimal, InvalidOperation
from urllib.parse import quote_plus, unquote_plus, urlsplit

from spec.bech32 import Bech32Error, decode_bech32
from spec.domain import PaymentLinkPayload


NETWORK_HOSTS = {
    "testnet": "pay.testzcash.com",
    "mainnet": "pay.withzcash.com",
}
CANONICAL_PATH = "/payment/v1"
CANONICAL_PORT = "65536"
AMOUNT_PATTERN = re.compile(r"^\d+(?:\.\d{1,8})?$")


class PaymentLinkError(ValueError):
    pass


def normalize_amount(amount_string):
    amount_zat = amount_to_zat(amount_string)
    return format_amount_zat(amount_zat)


def amount_to_zat(amount_string):
    if not isinstance(amount_string, str) or not AMOUNT_PATTERN.match(amount_string):
        raise PaymentLinkError("amount must be a decimal with up to 8 places")
    if "," in amount_string:
        raise PaymentLinkError("amount must not contain grouping separators")
    try:
        decimal_amount = Decimal(amount_string)
    except InvalidOperation as error:
        raise PaymentLinkError("amount is invalid") from error
    return int(decimal_amount * Decimal("100000000"))


def format_amount_zat(amount_zat):
    if amount_zat < 0:
        raise PaymentLinkError("amount must be non-negative")
    whole, fractional = divmod(amount_zat, 100000000)
    if fractional == 0:
        return str(whole)
    fraction_text = f"{fractional:08d}".rstrip("0")
    return f"{whole}.{fraction_text}"


def _extract_network(parts):
    if parts.scheme != "https":
        raise PaymentLinkError("scheme must be https")
    if parts.path != CANONICAL_PATH:
        raise PaymentLinkError("path must be /payment/v1")
    if "@" in parts.netloc:
        raise PaymentLinkError("user info is not allowed")
    host, separator, port = parts.netloc.partition(":")
    if not separator or port != CANONICAL_PORT:
        raise PaymentLinkError("port must be 65536")
    for network, expected_host in NETWORK_HOSTS.items():
        if host == expected_host:
            return network
    raise PaymentLinkError("host does not match a supported network")


def _parse_fragment(fragment):
    if not fragment:
        raise PaymentLinkError("fragment is required")
    tokens = fragment.split("&")
    names = [token.split("=", 1)[0] for token in tokens]
    if names == ["amount", "key"]:
        expected_names = ["amount", "key"]
    elif names == ["amount", "desc", "key"]:
        expected_names = ["amount", "desc", "key"]
    else:
        raise PaymentLinkError("fragment parameters must be amount, optional desc, then key")
    values = {}
    for token, expected_name in zip(tokens, expected_names):
        name, separator, value = token.partition("=")
        if not separator or name != expected_name or name in values:
            raise PaymentLinkError("fragment is malformed")
        values[name] = value
    return values


def _validate_key(key_bech32):
    try:
        _, key_bytes = decode_bech32(key_bech32)
    except Bech32Error as error:
        raise PaymentLinkError("key must be a valid bech32 value") from error
    if len(key_bytes) != 32:
        raise PaymentLinkError("key must decode to 32 bytes")


def parse_payment_link(uri):
    parts = urlsplit(uri)
    network = _extract_network(parts)
    values = _parse_fragment(parts.fragment)
    amount_display = normalize_amount(values["amount"])
    amount_zat = amount_to_zat(amount_display)
    key_bech32 = values["key"]
    _validate_key(key_bech32)
    description = unquote_plus(values["desc"]) if "desc" in values else None
    return PaymentLinkPayload(
        network=network,
        amount_zat=amount_zat,
        amount_display=amount_display,
        description=description,
        key_bech32=key_bech32,
    )


def render_payment_link(payload):
    if payload.network not in NETWORK_HOSTS:
        raise PaymentLinkError("unsupported network")
    _validate_key(payload.key_bech32)
    amount_display = format_amount_zat(payload.amount_zat)
    fragment_parts = [f"amount={amount_display}"]
    if payload.description:
        fragment_parts.append(f"desc={quote_plus(payload.description)}")
    fragment_parts.append(f"key={payload.key_bech32}")
    return (
        f"https://{NETWORK_HOSTS[payload.network]}:{CANONICAL_PORT}{CANONICAL_PATH}"
        f"#{'&'.join(fragment_parts)}"
    )

