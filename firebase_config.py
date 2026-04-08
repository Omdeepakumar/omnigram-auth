"""
firebase_config.py
------------------
Initialises the Firebase Admin SDK exactly once using the service-account
credentials pointed to by FIREBASE_CREDENTIALS_PATH in .env.

Import `db` from here to get a reference to the Realtime Database root.
"""

import os
import json
import logging

import firebase_admin
from firebase_admin import credentials, db as rtdb
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


def _init_firebase() -> None:
    """
    Initialise Firebase Admin SDK from environment variables.

    Supports two credential sources:
      1. FIREBASE_CREDENTIALS_PATH  →  path to serviceAccount.json file
      2. FIREBASE_CREDENTIALS_JSON  →  raw JSON string (useful for hosting
                                       platforms like Render / Railway)
    """
    if firebase_admin._apps:
        # already initialised — skip
        return

    database_url: str = os.getenv("FIREBASE_DATABASE_URL", "")
    if not database_url:
        raise EnvironmentError(
            "FIREBASE_DATABASE_URL is not set in the environment."
        )

    cred_path: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    cred_json: str = os.getenv("FIREBASE_CREDENTIALS_JSON", "")

    if cred_path:
        if not os.path.exists(cred_path):
            raise FileNotFoundError(
                f"Firebase credentials file not found: {cred_path}"
            )
        cred = credentials.Certificate(cred_path)
        logger.info("Firebase initialised from credentials file.")
    elif cred_json:
        cred_dict = json.loads(cred_json)
        cred = credentials.Certificate(cred_dict)
        logger.info("Firebase initialised from JSON environment variable.")
    else:
        raise EnvironmentError(
            "Provide either FIREBASE_CREDENTIALS_PATH or "
            "FIREBASE_CREDENTIALS_JSON in the environment."
        )

    firebase_admin.initialize_app(cred, {"databaseURL": database_url})


# ── Initialise on module import ───────────────────────────────────────────
_init_firebase()

# ── Public helper – returns the Realtime Database root reference ──────────
def get_db_ref(path: str = "/"):
    """
    Return a Firebase Realtime Database reference for the given path.

    Usage:
        from firebase_config import get_db_ref
        ref = get_db_ref("users/uid123/user_data")
        data = ref.get()
    """
    return rtdb.reference(path)
