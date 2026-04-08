"""
utils.py
--------
Pure helper functions with no external side-effects.
Every function here is independently testable.
"""

import uuid
import hashlib
import os
import re
import secrets
import string
from datetime import datetime, timezone


# ──────────────────────────────────────────────
#  Password handling
# ──────────────────────────────────────────────

def hash_password(plain: str) -> str:
    """
    Hash a password using PBKDF2-HMAC-SHA256 with a random salt.

    Format stored:   sha256$<hex_salt>$<hex_hash>

    This is NOT reversible. The plain-text password is NEVER stored.

    Args:
        plain: The raw password string from the request.

    Returns:
        A single string containing the algorithm tag, salt, and hash.
    """
    salt: bytes = os.urandom(32)   # 256-bit random salt
    key: bytes = hashlib.pbkdf2_hmac(
        "sha256",
        plain.encode("utf-8"),
        salt,
        iterations=260_000,    # OWASP 2023 recommendation
        dklen=32
    )
    return f"sha256${salt.hex()}${key.hex()}"


def verify_password(plain: str, stored_hash: str) -> bool:
    """
    Verify a plain-text password against a stored hash produced by
    hash_password().

    Args:
        plain:       The raw password from the login request.
        stored_hash: The hash string retrieved from the database.

    Returns:
        True if the password matches, False otherwise.
    """
    try:
        algo, salt_hex, hash_hex = stored_hash.split("$")
        if algo != "sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        key = hashlib.pbkdf2_hmac(
            "sha256",
            plain.encode("utf-8"),
            salt,
            iterations=260_000,
            dklen=32
        )
        # constant-time comparison to prevent timing attacks
        return secrets.compare_digest(key.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


# ──────────────────────────────────────────────
#  UID generation
# ──────────────────────────────────────────────

def generate_uid() -> str:
    """
    Generate a cryptographically unique user identifier.

    Format: 32 random hex characters (128-bit UUID4), no hyphens.
    Example: "a3f1c2d4e5b6789012345678abcdef01"

    Returns:
        A unique 32-character hex string.
    """
    return uuid.uuid4().hex   # e.g. "a3f1c2d4e5b6789012345678abcdef01"


# ──────────────────────────────────────────────
#  Timestamps
# ──────────────────────────────────────────────

def utc_now_iso() -> str:
    """
    Return the current UTC time as an ISO 8601 string.

    Example: "2024-07-15T10:30:00.000000+00:00"
    """
    return datetime.now(tz=timezone.utc).isoformat()


def utc_now_ms() -> int:
    """
    Return the current UTC time as a Unix millisecond timestamp.
    Useful for ordering / sorting in Firebase queries.

    Example: 1721039400000
    """
    return int(datetime.now(tz=timezone.utc).timestamp() * 1000)


# ──────────────────────────────────────────────
#  Username helpers
# ──────────────────────────────────────────────

def normalise_username(username: str) -> str:
    """
    Convert username to lowercase for uniqueness index lookups.

    Args:
        username: The original username string.

    Returns:
        Lowercase version of the username.
    """
    return username.lower()


# ──────────────────────────────────────────────
#  Firebase path key sanitisation
# ──────────────────────────────────────────────

# Firebase forbids these characters in node keys
_FIREBASE_FORBIDDEN = re.compile(r"[.$#\[\]/]")

def sanitise_firebase_key(key: str) -> str:
    """
    Replace characters forbidden in Firebase Realtime Database keys
    with underscores.

    Firebase forbidden chars: . $ # [ ] /

    Args:
        key: Raw string intended to be used as a Firebase key.

    Returns:
        Sanitised string safe for use as a Firebase database key.
    """
    return _FIREBASE_FORBIDDEN.sub("_", key)


def email_to_firebase_key(email: str) -> str:
    """
    Convert an email address into a Firebase-safe key by replacing
    the '.' and '@' characters.

    Example: "john.doe@example.com" → "john_doe_example_com"

    Args:
        email: A valid email address string.

    Returns:
        Firebase-safe key derived from the email.
    """
    return sanitise_firebase_key(email)
