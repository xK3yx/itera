"""The recovery code: the one way back in for someone who has forgotten their password.

Only a hash is stored. SHA-256 is enough, as the code is random and about 98 bits long, so it can't
be guessed from the hash the way a password can.
"""
import hashlib
import hmac
import re
import secrets

ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # nothing to misread: no 0 or O, no 1, I or L, no U
GROUPS, GROUP = 4, 5
_GAPS = re.compile(r"[\s\-‐-―−]+")  # spaces, hyphens and the dashes a keyboard may swap in


def make_code() -> str:
    letters = "".join(secrets.choice(ALPHABET) for _ in range(GROUPS * GROUP))
    return "-".join(letters[start:start + GROUP] for start in range(0, len(letters), GROUP))


def code_hash(code: str) -> str:
    """Of the code however it was typed."""
    return hashlib.sha256(_GAPS.sub("", code).upper().encode()).hexdigest()


# Compared against when there is no code, so the answer takes as long.
_NO_CODE_HASH = code_hash(make_code())


def same_code(code: str, stored_hash: str | None) -> bool:
    matches = hmac.compare_digest(code_hash(code), stored_hash or _NO_CODE_HASH)
    return matches and stored_hash is not None
