"""
auth_service.py
---------------
Core business logic for the signup / login verification flow.

This module is intentionally kept free of FastAPI dependencies so it
can be unit-tested without spinning up an HTTP server.

Flow:
  1. Validate that username key is unique   (usernames node)
  2. Check whether email already exists     (email_index node)
  3a. Existing user  →  verify password, update last_login, return uid
  3b. New user       →  generate uid, write full profile, return uid
"""

import logging
from datetime import timezone, datetime
from typing import Tuple

from firebase_config import get_db_ref
from utils import (
    hash_password,
    verify_password,
    generate_uid,
    normalise_username,
    email_to_firebase_key,
    utc_now_iso,
    utc_now_ms,
)

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────
#  Public entry point
# ──────────────────────────────────────────────────────────────────────────

def verify_or_create_user(
    email:        str,
    password:     str,
    name:         str,
    username:     str,
    profile_url:  str,
    login_method: str,
    device_id:    str | None = None,
) -> Tuple[bool, str, str, str | None]:
    """
    Verify an existing user or create a new one.

    Args:
        email:        Normalised (lowercase) email address.
        password:     Plain-text password from the request (will be hashed).
        name:         Display name.
        username:     Original-cased username (display). Uniqueness uses lowercase.
        profile_url:  URL of the user's avatar/profile picture.
        login_method: "email_password" | "google"
        device_id:    Optional device identifier.

    Returns:
        Tuple of (success, status_key, human_message, uid_or_None)

    Status keys:
        "user_created_complete"  – brand-new user, successfully saved
        "user_already_completed" – user existed, password verified
        "username_taken"         – username index collision
        "wrong_password"         – existing user but wrong password
        "db_error"               – Firebase read/write failure
    """
    username_key = normalise_username(username)   # lowercase index key
    email_key    = email_to_firebase_key(email)   # Firebase-safe email key

    try:
        # ── STEP 1 ─ Check username uniqueness ───────────────────────────
        username_uid = _get_username_uid(username_key)

        # ── STEP 2 ─ Check whether email already exists ──────────────────
        existing_uid = _get_uid_by_email(email_key)

        # ── STEP 3a ─ EXISTING USER ──────────────────────────────────────
        if existing_uid:
            # Username collision: username is taken by a *different* account
            if username_uid and username_uid != existing_uid:
                return (
                    False,
                    "username_taken",
                    "Username is already taken by another account.",
                    None,
                )

            # Verify password for email/password logins
            if login_method == "email_password":
                stored_hash = _get_stored_password_hash(existing_uid)
                if stored_hash and not verify_password(password, stored_hash):
                    return (
                        False,
                        "wrong_password",
                        "Incorrect password.",
                        None,
                    )

            # Update last_login timestamp (best-effort, non-blocking)
            _update_last_login(existing_uid)

            return (
                True,
                "user_already_completed",
                "User already completed.",
                existing_uid,
            )

        # ── STEP 3b ─ NEW USER ───────────────────────────────────────────

        # If username is already mapped to ANY uid → reject
        if username_uid:
            return (
                False,
                "username_taken",
                "Username is already taken.",
                None,
            )

        uid = _create_new_user(
            email        = email,
            email_key    = email_key,
            password     = password,
            name         = name,
            username     = username,
            username_key = username_key,
            profile_url  = profile_url,
            login_method = login_method,
        )

        return (
            True,
            "user_created_complete",
            "User created complete.",
            uid,
        )

    except Exception as exc:
        logger.exception("Unexpected error in verify_or_create_user: %s", exc)
        return (
            False,
            "db_error",
            "A database error occurred. Please try again.",
            None,
        )


# ──────────────────────────────────────────────────────────────────────────
#  Private helpers – Firebase reads
# ──────────────────────────────────────────────────────────────────────────

def _get_username_uid(username_key: str) -> str | None:
    """
    Look up the uid stored under usernames/{username_key}.

    Returns the uid string if found, else None.
    """
    ref = get_db_ref(f"usernames/{username_key}")
    return ref.get()   # returns str or None


def _get_uid_by_email(email_key: str) -> str | None:
    """
    Look up uid stored under email_index/{email_key}.

    Returns uid if the email is registered, else None.
    """
    ref = get_db_ref(f"email_index/{email_key}")
    return ref.get()


def _get_stored_password_hash(uid: str) -> str | None:
    """
    Retrieve the hashed password for a user.

    Stored at: users/{uid}/auth/password_hash
    """
    ref = get_db_ref(f"users/{uid}/auth/password_hash")
    return ref.get()


# ──────────────────────────────────────────────────────────────────────────
#  Private helpers – Firebase writes
# ──────────────────────────────────────────────────────────────────────────

def _create_new_user(
    email:        str,
    email_key:    str,
    password:     str,
    name:         str,
    username:     str,
    username_key: str,
    profile_url:  str,
    login_method: str,
) -> str:
    """
    Atomically write all data for a brand-new user.

    Writes to:
      • users/{uid}/user_data          ← public profile
      • users/{uid}/auth/password_hash ← private, never in user_data
      • users/{uid}/following          ← empty node
      • users/{uid}/contents           ← empty node
      • users/{uid}/watched            ← empty node
      • users/{uid}/status             ← empty node
      • usernames/{username_key}       ← username → uid index
      • email_index/{email_key}        ← email → uid index

    Returns:
        The newly generated uid.
    """
    uid       = generate_uid()
    now_iso   = utc_now_iso()
    now_ms    = utc_now_ms()
    pw_hash   = hash_password(password)

    # ── user_data (public-ish profile, NO password here) ─────────────────
    user_data = {
        "uid":            uid,
        "email":          email,
        "username":       username,          # original casing for display
        "name":           name,
        "profile_url":    profile_url or "",
        "created_at":     now_iso,
        "created_at_ms":  now_ms,
        "login_method":   login_method,
        "account_status": "active",
        "last_login":     now_iso,
        "last_login_ms":  now_ms,
    }

    # ── Build the multi-path update dict ─────────────────────────────────
    # Firebase multi-path update: all paths are written atomically.
    updates = {
        # ── profile ──────────────────────────────────────────────────────
        f"users/{uid}/user_data":           user_data,

        # ── auth – kept separate from user_data (never exposed to client) ─
        f"users/{uid}/auth/password_hash":  pw_hash,

        # ── social / content empty placeholders ──────────────────────────
        # Firebase won't store truly empty nodes; we seed them with a
        # sentinel value that the app can ignore.
        f"users/{uid}/following":           {"_init": True},
        f"users/{uid}/contents":            {"_init": True},
        f"users/{uid}/watched":             {"_init": True},
        f"users/{uid}/status":              {"_init": True},

        # ── lookup indexes ───────────────────────────────────────────────
        f"usernames/{username_key}":        uid,
        f"email_index/{email_key}":         uid,
    }

    root_ref = get_db_ref("/")
    root_ref.update(updates)   # single round-trip, atomic write

    logger.info("New user created: uid=%s email=%s username=%s", uid, email, username)
    return uid


def _update_last_login(uid: str) -> None:
    """
    Update the last_login timestamp for a returning user.

    Best-effort: errors are logged but not re-raised so they never
    break the login response.
    """
    try:
        now_iso = utc_now_iso()
        now_ms  = utc_now_ms()
        ref = get_db_ref(f"users/{uid}/user_data")
        ref.update({
            "last_login":    now_iso,
            "last_login_ms": now_ms,
        })
        logger.info("last_login updated for uid=%s", uid)
    except Exception as exc:
        logger.warning("Could not update last_login for uid=%s: %s", uid, exc)
