import hashlib

from spec.bech32 import decode_bech32
from spec.codec import PaymentLinkError


def key_bytes_from_bech32(key_bech32):
    try:
        _, key_bytes = decode_bech32(key_bech32)
    except ValueError as error:
        raise PaymentLinkError("invalid bech32 key") from error
    if len(key_bytes) != 32:
        raise PaymentLinkError("invalid key length")
    return key_bytes


def derive_note_commitment(*, key_bytes, amount_zat, description, network):
    description_value = description or ""
    digest = hashlib.sha256()
    digest.update(b"zodl-zip324-reference-note-v1")
    digest.update(network.encode("utf-8"))
    digest.update(b":")
    digest.update(str(amount_zat).encode("utf-8"))
    digest.update(b":")
    digest.update(description_value.encode("utf-8"))
    digest.update(b":")
    digest.update(key_bytes)
    return digest.hexdigest()

