"""
models.py
---------
Pydantic schemas for request validation and response structure.
All incoming data from the Android app is validated here before
any business logic runs.
"""

from pydantic import BaseModel, EmailStr, field_validator, model_validator
from typing import Optional
import re


# ──────────────────────────────────────────────
#  Login methods accepted by the system
# ──────────────────────────────────────────────
VALID_LOGIN_METHODS = {"email_password", "google"}

# Username: only letters, digits, underscore. 3-30 chars.
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_]{3,30}$")


# ──────────────────────────────────────────────
#  Inbound request from Android app
# ──────────────────────────────────────────────
class VerifyUserRequest(BaseModel):
    """
    Payload sent by the Android app to /auth/verify_user.
    All string fields are stripped of surrounding whitespace.
    """
    email:        str
    password:     str
    name:         str
    username:     str
    profile_url:  Optional[str] = ""
    login_method: str = "email_password"
    device_id:    Optional[str] = None   # optional, for analytics / security
    device_model: Optional[str] = None

    # ── strip whitespace from every string field ──────────────────────────
    @model_validator(mode="before")
    @classmethod
    def strip_strings(cls, values: dict) -> dict:
        for key, val in values.items():
            if isinstance(val, str):
                values[key] = val.strip()
        return values

    # ── email ─────────────────────────────────────────────────────────────
    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        # basic RFC-style check
        pattern = re.compile(
            r"^[a-zA-Z0-9_.+\-]+@[a-zA-Z0-9\-]+\.[a-zA-Z0-9\-.]+$"
        )
        if not pattern.match(v):
            raise ValueError("Invalid email format.")
        return v.lower()   # normalise to lowercase

    # ── password ──────────────────────────────────────────────────────────
    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("Password must be at least 6 characters.")
        if len(v) > 128:
            raise ValueError("Password must not exceed 128 characters.")
        return v

    # ── name ──────────────────────────────────────────────────────────────
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v:
            raise ValueError("Name cannot be empty.")
        if len(v) > 60:
            raise ValueError("Name must not exceed 60 characters.")
        return v

    # ── username ──────────────────────────────────────────────────────────
    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        if not v:
            raise ValueError("Username cannot be empty.")
        if " " in v:
            raise ValueError("Username must not contain spaces.")
        if "@" in v:
            raise ValueError("Username must not contain @.")
        if not USERNAME_REGEX.match(v):
            raise ValueError(
                "Username may only contain letters, numbers, and underscores "
                "(3-30 characters)."
            )
        return v   # keep original casing for display

    # ── login_method ──────────────────────────────────────────────────────
    @field_validator("login_method")
    @classmethod
    def validate_login_method(cls, v: str) -> str:
        if v not in VALID_LOGIN_METHODS:
            raise ValueError(
                f"login_method must be one of: {', '.join(VALID_LOGIN_METHODS)}"
            )
        return v


# ──────────────────────────────────────────────
#  Outbound responses
# ──────────────────────────────────────────────
class AuthResponse(BaseModel):
    """Standard JSON response returned to the Android app."""
    success: bool
    status:  str
    message: str
    uid:     Optional[str] = None
