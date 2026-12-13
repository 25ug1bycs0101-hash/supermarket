"""
app/routes/auth.py
GET  /login  — render sign-in page with User / Admin role selector
POST /login  — verify credentials AND matching role, set signed session cookie
GET  /signup — render self-registration page with User / Admin role selector
POST /signup — validate, verify Admin Secret Code if Admin, create USER/ADMIN, log audit
GET  /logout — clear session cookie and redirect to /login
POST /logout — clear session cookie and redirect to /login
"""

from collections import defaultdict
import hmac
from pathlib import Path
import re
import sqlite3
import time
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    get_optional_user,
    hash_password,
    verify_password,
)
from app.config import get_admin_secret_code
from app.db import get_db

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
templates = Jinja2Templates(directory=str(FRONTEND_DIR / "templates"))

router = APIRouter(tags=["Authentication"])

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
VALID_ROLES = {"USER", "ADMIN"}
SIGNUP_WINDOW_SECONDS = 600
SIGNUP_MAX_ATTEMPTS = 5
_SIGNUP_ATTEMPTS: defaultdict[str, list[float]] = defaultdict(list)


def _get_client_ip(request: Request) -> str:
    """Return the client IP address for per-IP rate limiting."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _prune_and_check_rate_limit(client_ip: str, now: float) -> bool:
    """Prune expired signup timestamps and return True if the IP is at limit."""
    cutoff = now - SIGNUP_WINDOW_SECONDS
    recent = [ts for ts in _SIGNUP_ATTEMPTS[client_ip] if ts > cutoff]
    _SIGNUP_ATTEMPTS[client_ip] = recent
    return len(recent) >= SIGNUP_MAX_ATTEMPTS


def _record_signup_attempt(client_ip: str, now: float) -> None:
    """Record one signup attempt timestamp for the given IP address."""
    _SIGNUP_ATTEMPTS[client_ip].append(now)


def _render_login(
    request: Request,
    error: Optional[str] = None,
    msg: Optional[str] = None,
    username: str = "",
    selected_role: str = "USER",
    status_code: int = 200,
) -> HTMLResponse:
    """Render the dark-theme Login page with role selector and messages."""
    safe_role = selected_role if selected_role in VALID_ROLES else "USER"
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "error": error,
            "msg": msg,
            "username": username,
            "selected_role": safe_role,
        },
        status_code=status_code,
        media_type="text/html; charset=utf-8",
    )


def _render_signup(
    request: Request,
    error: Optional[str] = None,
    username: str = "",
    selected_role: str = "USER",
    status_code: int = 200,
) -> HTMLResponse:
    """Render the dark-theme Sign Up page with role selector and inline error."""
    safe_role = selected_role if selected_role in VALID_ROLES else "USER"
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={"error": error, "username": username, "selected_role": safe_role},
        status_code=status_code,
        media_type="text/html; charset=utf-8",
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, msg: Optional[str] = Query(None)):
    """Show the sign-in page (or redirect to /dashboard if already logged in)."""
    if get_optional_user(request) is not None:
        return RedirectResponse(url="/dashboard", status_code=303)
    display_msg = msg if msg == "Account created. Please login." else None
    return _render_login(request, msg=display_msg, selected_role="USER")


@router.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    role: str = Form("USER"),
):
    """Verify username, PBKDF2 password hash, and matching role, then issue a session cookie."""
    clean_username = username.strip()
    selected_role = role.strip().upper()
    role_valid = selected_role in VALID_ROLES

    with get_db() as conn:
        user_row = conn.execute(
            """
            -- Look up user account case-insensitively by username for login
            SELECT id, username, password_hash, role
            FROM users
            WHERE LOWER(username) = LOWER(?);
            """,
            (clean_username,),
        ).fetchone()

    if (
        not role_valid
        or user_row is None
        or not verify_password(password, user_row["password_hash"])
        or user_row["role"] != selected_role
    ):
        return _render_login(
            request,
            error="Invalid username, password or role",
            username=clean_username,
            selected_role=selected_role if role_valid else "USER",
            status_code=401,
        )

    token = create_session_token(
        user_id=user_row["id"],
        username=user_row["username"],
        role=user_row["role"],
    )
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=8 * 60 * 60,
    )
    return response


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request):
    """Show the self-registration page (or redirect to /dashboard if already logged in)."""
    if get_optional_user(request) is not None:
        return RedirectResponse(url="/dashboard", status_code=303)
    return _render_signup(request, selected_role="USER")


@router.post("/signup")
async def signup_submit(request: Request):
    """Validate self-registration, verify Admin Secret Code if Admin, create USER/ADMIN, and log audit."""
    now = time.time()
    client_ip = _get_client_ip(request)
    if _prune_and_check_rate_limit(client_ip, now):
        return _render_signup(
            request,
            error="Too many sign-up attempts. Please try again in 10 minutes.",
            status_code=429,
        )
    _record_signup_attempt(client_ip, now)

    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        raw_username = str(payload.get("username") or "")
        password = str(payload.get("password") or "")
        confirm_password = str(payload.get("confirm_password") or "")
        requested_role_raw = str(payload.get("role") or "USER")
        admin_code = str(payload.get("admin_code") or "")
    else:
        form = await request.form()
        raw_username = str(form.get("username") or "")
        password = str(form.get("password") or "")
        confirm_password = str(form.get("confirm_password") or "")
        requested_role_raw = str(form.get("role") or "USER")
        admin_code = str(form.get("admin_code") or "")

    clean_username = raw_username.strip()
    requested_role = requested_role_raw.strip().upper()
    if requested_role not in VALID_ROLES:
        requested_role = "USER"

    if not clean_username:
        return _render_signup(
            request,
            error="Username is required.",
            username="",
            selected_role=requested_role,
            status_code=400,
        )
    if len(clean_username) < 3 or len(clean_username) > 20:
        return _render_signup(
            request,
            error="Username must be between 3 and 20 characters.",
            username=clean_username,
            selected_role=requested_role,
            status_code=400,
        )
    if not USERNAME_RE.fullmatch(clean_username):
        return _render_signup(
            request,
            error="Username may only contain letters, numbers, and underscores.",
            username=clean_username,
            selected_role=requested_role,
            status_code=400,
        )
    if len(password) < 6:
        return _render_signup(
            request,
            error="Password must be at least 6 characters.",
            username=clean_username,
            selected_role=requested_role,
            status_code=400,
        )
    if password != confirm_password:
        return _render_signup(
            request,
            error="Passwords do not match.",
            username=clean_username,
            selected_role=requested_role,
            status_code=400,
        )

    # Backend strictly decides assigned role; ADMIN requires matching Admin Secret Code.
    assigned_role = "USER"
    if requested_role == "ADMIN":
        expected_code = get_admin_secret_code()
        if not hmac.compare_digest(admin_code.strip(), expected_code):
            with get_db() as conn:
                conn.execute(
                    """
                    -- Log failed Admin Secret Code signup attempt without creating an account
                    INSERT INTO audit_log (table_name, record_id, action, new_value, changed_by, changed_at)
                    VALUES ('users', 0, 'FAILED_ADMIN_SIGNUP', ?, ?, datetime('now'));
                    """,
                    (
                        f"username={clean_username},reason=invalid_admin_code",
                        clean_username,
                    ),
                )
            return _render_signup(
                request,
                error="Invalid admin code",
                username=clean_username,
                selected_role="ADMIN",
                status_code=400,
            )
        assigned_role = "ADMIN"

    pw_hash = hash_password(password)
    audit_action = "ADMIN_SIGNUP" if assigned_role == "ADMIN" else "USER_SIGNUP"

    try:
        with get_db() as conn:
            existing = conn.execute(
                """
                -- Check case-insensitively if the username is already taken
                SELECT id
                FROM users
                WHERE LOWER(username) = LOWER(?);
                """,
                (clean_username,),
            ).fetchone()
            if existing is not None:
                return _render_signup(
                    request,
                    error="Username already taken",
                    username=clean_username,
                    selected_role=requested_role,
                    status_code=400,
                )

            cur = conn.execute(
                """
                -- Create a new self-registered USER or ADMIN account with a hashed password
                INSERT INTO users (username, password_hash, role)
                VALUES (?, ?, ?);
                """,
                (clean_username, pw_hash, assigned_role),
            )
            new_user_id = cur.lastrowid
            conn.execute(
                """
                -- Record the USER_SIGNUP or ADMIN_SIGNUP event in the audit log
                INSERT INTO audit_log (table_name, record_id, action, new_value, changed_by, changed_at)
                VALUES ('users', ?, ?, ?, ?, datetime('now'));
                """,
                (new_user_id, audit_action, f"username={clean_username},role={assigned_role}", clean_username),
            )
    except sqlite3.IntegrityError:
        return _render_signup(
            request,
            error="Username already taken",
            username=clean_username,
            selected_role=requested_role,
            status_code=400,
        )

    msg = quote_plus("Account created. Please login.")
    return RedirectResponse(url=f"/login?msg={msg}", status_code=303)


@router.get("/logout")
@router.post("/logout")
def logout():
    """Clear the session cookie and redirect to the login page."""
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key=SESSION_COOKIE_NAME)
    return response
