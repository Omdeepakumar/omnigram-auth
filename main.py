"""
main.py
-------
OmniGram Auth Backend – FastAPI application entry point.

Endpoints:
  POST /auth/verify_user   ← main signup / login endpoint
  GET  /health             ← uptime / readiness probe
  GET  /                   ← root info

Run locally:
  uvicorn main:app --reload --port 8000

Run in production:
  uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
"""

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from models import AuthResponse, VerifyUserRequest
from auth_service import verify_or_create_user

# ──────────────────────────────────────────────────────────────────────────
#  Logging setup
# ──────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("omnigram.auth")


# ──────────────────────────────────────────────────────────────────────────
#  Rate limiter  (slowapi – wraps limits-per-IP)
# ──────────────────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)


# ──────────────────────────────────────────────────────────────────────────
#  App lifespan (startup / shutdown hooks)
# ──────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Import firebase_config on startup to trigger SDK initialisation."""
    logger.info("🔥 Initialising Firebase Admin SDK …")
    import firebase_config  # noqa: F401 – triggers _init_firebase()
    logger.info("✅ Firebase ready.")
    yield
    logger.info("👋 Shutting down OmniGram Auth backend.")


# ──────────────────────────────────────────────────────────────────────────
#  FastAPI app
# ──────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title        = "OmniGram Auth Backend",
    description  = "Signup / login verification service for OmniGram Android app.",
    version      = "1.0.0",
    lifespan     = lifespan,
    docs_url     = "/docs",
    redoc_url    = "/redoc",
)

# Attach rate limiter state
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── CORS – restrict to your app domain in production ─────────────────────
allowed_origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins     = [o.strip() for o in allowed_origins],
    allow_credentials = True,
    allow_methods     = ["GET", "POST"],
    allow_headers     = ["*"],
)


# ──────────────────────────────────────────────────────────────────────────
#  Request timing middleware (for logging)
# ──────────────────────────────────────────────────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s → %d  (%.1fms)",
        request.method, request.url.path,
        response.status_code, elapsed_ms,
    )
    return response


# ──────────────────────────────────────────────────────────────────────────
#  Global validation error handler (Pydantic)
# ──────────────────────────────────────────────────────────────────────────
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Convert Pydantic validation errors into our standard error JSON."""
    # Collect the first meaningful error message
    first_error = exc.errors()[0] if exc.errors() else {}
    field   = " → ".join(str(loc) for loc in first_error.get("loc", []))
    message = first_error.get("msg", "Invalid input.")
    detail  = f"{field}: {message}" if field else message

    return JSONResponse(
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY,
        content     = AuthResponse(
            success = False,
            status  = "invalid_input",
            message = detail,
        ).model_dump(),
    )


# ──────────────────────────────────────────────────────────────────────────
#  Routes
# ──────────────────────────────────────────────────────────────────────────

@app.get("/", tags=["Info"])
async def root():
    """Basic info – confirms the service is running."""
    return {
        "service": "OmniGram Auth Backend",
        "version": "1.0.0",
        "status":  "running",
    }


@app.get("/health", tags=["Info"])
async def health():
    """
    Health / readiness probe endpoint.
    Used by Render, Railway, or any load-balancer to check uptime.
    """
    return {"healthy": True, "timestamp": time.time()}


@app.post(
    "/auth/verify_user",
    response_model = AuthResponse,
    tags           = ["Auth"],
    summary        = "Register a new user or verify an existing one",
    responses      = {
        200: {"description": "User created or already exists"},
        400: {"description": "Username taken / wrong password"},
        422: {"description": "Invalid request body"},
        429: {"description": "Rate limit exceeded"},
        500: {"description": "Internal server / database error"},
    },
)
@limiter.limit("10/minute")   # max 10 requests per IP per minute
async def verify_user(request: Request, body: VerifyUserRequest):
    """
    ## Main auth endpoint

    Called by the OmniGram Android app on every signup and login attempt.

    ### Logic summary
    1. Validate all input fields (done by Pydantic automatically).
    2. Check username uniqueness.
    3. Check if email already exists.
    4. If existing user → verify password → return `user_already_completed`.
    5. If new user → create UID, save profile → return `user_created_complete`.

    ### Request body
    ```json
    {
      "email":        "user@example.com",
      "password":     "SecurePass123",
      "name":         "Om Deepak",
      "username":     "om_deepak",
      "profile_url":  "https://cdn.example.com/avatar.jpg",
      "login_method": "email_password"
    }
    ```

    ### Success – new user
    ```json
    {
      "success": true,
      "status":  "user_created_complete",
      "uid":     "a3f1c2d4e5b6789012345678abcdef01",
      "message": "User created complete."
    }
    ```

    ### Success – existing user
    ```json
    {
      "success": true,
      "status":  "user_already_completed",
      "uid":     "a3f1c2d4e5b6789012345678abcdef01",
      "message": "User already completed."
    }
    ```
    """
    success, status_key, message, uid = verify_or_create_user(
        email        = body.email,
        password     = body.password,
        name         = body.name,
        username     = body.username,
        profile_url  = body.profile_url or "",
        login_method = body.login_method,
        device_id    = body.device_id,
    )

    # ── Map status to HTTP code ───────────────────────────────────────────
    if status_key == "db_error":
        http_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    elif status_key in ("username_taken", "wrong_password"):
        http_code = status.HTTP_400_BAD_REQUEST
    else:
        http_code = status.HTTP_200_OK

    return JSONResponse(
        status_code = http_code,
        content     = AuthResponse(
            success = success,
            status  = status_key,
            message = message,
            uid     = uid,
        ).model_dump(),
    )


# ──────────────────────────────────────────────────────────────────────────
#  Dev entry point
# ──────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host    = "0.0.0.0",
        port    = int(os.getenv("PORT", 8000)),
        reload  = True,
        workers = 1,   # use 1 worker with reload=True
    )
