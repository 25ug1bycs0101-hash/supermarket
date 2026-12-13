"""Authentication, password hashing, signed session cookies, and RBAC dependencies."""

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Optional

from fastapi import Depends, HTTPException, Request

from app.db import get_db

SESSION_COOKIE_NAME = "inventory_session"
SESSION_TTL_SECONDS = 8 * 60 * 60  # 8 hours
SECRET_KEY = os.environ.get("INVENTORY_SECRET_KEY", "supermarket-dbms-session-secret-2026")


class LoginRequiredRedirect(Exception):
    """Raised when an unauthenticated browser request hits a protected route."""


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-SHA256 and a random 16-byte salt."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-SHA256 hash."""
    try:
        scheme, salt_hex, digest_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    salt = bytes.fromhex(salt_hex)
    expected_digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000).hex()
    return hmac.compare_digest(expected_digest, digest_hex)


def create_session_token(user_id: int, username: str, role: str) -> str:
    """Create an HMAC-SHA256 signed session token containing user identity and expiry."""
    payload = {
        "user_id": user_id,
        "username": username,
        "role": role,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def decode_session_token(token: str) -> Optional[dict]:
    """Validate an HMAC-SHA256 signed session token and return its payload if valid."""
    if not token or "." not in token:
        return None
    try:
        encoded, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(
            SECRET_KEY.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


def get_optional_user(request: Request) -> Optional[dict]:
    """Return the logged-in user dict from the session cookie, or None if not logged in."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    payload = decode_session_token(token) if token else None
    if payload is None:
        return None

    with get_db() as conn:
        row = conn.execute(
            """
            -- Verify the session user still exists in the users table
            SELECT id, username, role, created_at
            FROM users
            WHERE id = ?;
            """,
            (payload["user_id"],),
        ).fetchone()
    return dict(row) if row is not None else None


def require_user(request: Request) -> dict:
    """Require an authenticated user; redirect browser requests to /login or return 401."""
    user = get_optional_user(request)
    if user is None:
        accept = request.headers.get("accept", "").lower()
        route = request.scope.get("route")
        route_path = getattr(route, "path", request.url.path)
        if "text/html" in accept or route_path.startswith("/ui") or route_path == "/dashboard":
            raise LoginRequiredRedirect()
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
    return user


def require_admin(user: dict = Depends(require_user)) -> dict:
    """Restrict access to users with the ADMIN role."""
    if user["role"] != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Access denied: ADMIN role is required for this action.",
        )
    return user
