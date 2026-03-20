CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
CHARSET_MAP = {char: index for index, char in enumerate(CHARSET)}


class Bech32Error(ValueError):
    pass


def _polymod(values):
    generators = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    checksum = 1
    for value in values:
        top = checksum >> 25
        checksum = ((checksum & 0x1FFFFFF) << 5) ^ value
        for index, generator in enumerate(generators):
            if (top >> index) & 1:
                checksum ^= generator
    return checksum


def _hrp_expand(hrp):
    return [ord(char) >> 5 for char in hrp] + [0] + [ord(char) & 31 for char in hrp]


def _verify_checksum(hrp, data):
    return _polymod(_hrp_expand(hrp) + data) == 1


def _create_checksum(hrp, data):
    values = _hrp_expand(hrp) + data
    polymod = _polymod(values + [0, 0, 0, 0, 0, 0]) ^ 1
    return [(polymod >> 5 * (5 - index)) & 31 for index in range(6)]


def convertbits(data, from_bits, to_bits, pad=True):
    accumulator = 0
    bits = 0
    result = []
    max_value = (1 << to_bits) - 1
    max_accumulator = (1 << (from_bits + to_bits - 1)) - 1
    for value in data:
        if value < 0 or value >> from_bits:
            raise Bech32Error("invalid data range")
        accumulator = ((accumulator << from_bits) | value) & max_accumulator
        bits += from_bits
        while bits >= to_bits:
            bits -= to_bits
            result.append((accumulator >> bits) & max_value)
    if pad:
        if bits:
            result.append((accumulator << (to_bits - bits)) & max_value)
    elif bits >= from_bits or ((accumulator << (to_bits - bits)) & max_value):
        raise Bech32Error("invalid padding")
    return result


def encode_bech32(hrp, raw_bytes):
    if not hrp or hrp.lower() != hrp:
        raise Bech32Error("hrp must be lowercase")
    data = convertbits(raw_bytes, 8, 5)
    combined = data + _create_checksum(hrp, data)
    return hrp + "1" + "".join(CHARSET[value] for value in combined)


def decode_bech32(value):
    if not value or value.lower() != value or value.upper() == value:
        raise Bech32Error("bech32 string must be lowercase")
    separator = value.rfind("1")
    if separator <= 0 or separator + 7 > len(value):
        raise Bech32Error("invalid bech32 separator")
    hrp = value[:separator]
    data = []
    for char in value[separator + 1 :]:
        if char not in CHARSET_MAP:
            raise Bech32Error("invalid bech32 character")
        data.append(CHARSET_MAP[char])
    if not _verify_checksum(hrp, data):
        raise Bech32Error("invalid bech32 checksum")
    decoded = convertbits(data[:-6], 5, 8, pad=False)
    return hrp, bytes(decoded)

