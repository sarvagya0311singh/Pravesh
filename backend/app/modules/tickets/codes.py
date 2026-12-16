"""Short ticket codes for manual entry (D-048): 8 characters of Crockford base32 (no I, L, O
or U, so nothing is mistaken for 1, 0 or a rude word), from a cryptographic random source.
40 bits each: about a trillion possibilities, and the database's unique index catches the
rare repeat."""

import secrets

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LENGTH = 8


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def display(code: str) -> str:
    """ABCD1234 -> ABCD-1234, the way people read and type it."""
    return f"{code[:4]}-{code[4:]}"


def normalise(typed: str) -> str:
    """What a person typed -> the stored form: dashes and spaces dropped, upper case, and the
    look-alikes Crockford allows (O -> 0, I and L -> 1)."""
    cleaned = typed.upper().replace("-", "").replace(" ", "")
    return cleaned.translate(str.maketrans("OIL", "011"))
