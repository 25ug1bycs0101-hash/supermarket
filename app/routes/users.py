"""
app/routes/users.py
ADMIN-only CRUD endpoints for managing system user accounts:
  GET    /users
  POST   /users
  PUT    /users/{user_id}
  DELETE /users/{user_id}
"""

import sqlite3
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import hash_password, require_admin
from app.db import get_db

router = APIRouter(tags=["User Management"])


class UserCreate(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=3, max_length=128)
    role: Literal["ADMIN", "USER"] = "USER"


class UserUpdate(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    role: Literal["ADMIN", "USER"]
    password: Optional[str] = Field(None, max_length=128)


@router.get("/users")
def list_users(current_user: dict = Depends(require_admin)):
    """List all users (ADMIN only; omits password hashes)."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- List all users without exposing password hashes
            SELECT id, username, role, created_at
            FROM users
            ORDER BY id ASC;
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, current_user: dict = Depends(require_admin)):
    """Create a new ADMIN or USER account with a salted password hash."""
    clean_username = body.username.strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username is required.")
    if len(body.password) < 3:
        raise HTTPException(status_code=400, detail="Password must be at least 3 characters.")

    with get_db() as conn:
        existing = conn.execute(
            """
            -- Prevent duplicate usernames (case-insensitive)
            SELECT id
            FROM users
            WHERE LOWER(username) = LOWER(?);
            """,
            (clean_username,),
        ).fetchone()
        if existing is not None:
            raise HTTPException(status_code=400, detail=f"Username '{clean_username}' already exists.")

        password_hash = hash_password(body.password)
        try:
            cur = conn.execute(
                """
                -- Insert a new user account with a hashed password and role
                INSERT INTO users (username, password_hash, role, created_at)
                VALUES (?, ?, ?, date('now'));
                """,
                (clean_username, password_hash, body.role),
            )
            user_id = cur.lastrowid
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        created = conn.execute(
            """
            -- Fetch the newly created user record
            SELECT id, username, role, created_at
            FROM users
            WHERE id = ?;
            """,
            (user_id,),
        ).fetchone()
    return dict(created)


@router.put("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, current_user: dict = Depends(require_admin)):
    """Update a user's username, role, and optionally reset their password."""
    clean_username = body.username.strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username is required.")
    if body.password is not None and body.password != "" and len(body.password) < 3:
        raise HTTPException(status_code=400, detail="New password must be at least 3 characters.")

    with get_db() as conn:
        target = conn.execute(
            """
            -- Check that the user to edit exists
            SELECT id, username, role
            FROM users
            WHERE id = ?;
            """,
            (user_id,),
        ).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail=f"User {user_id} not found.")

        duplicate = conn.execute(
            """
            -- Ensure no other account already uses this username
            SELECT id
            FROM users
            WHERE LOWER(username) = LOWER(?)
              AND id != ?;
            """,
            (clean_username, user_id),
        ).fetchone()
        if duplicate is not None:
            raise HTTPException(status_code=400, detail=f"Username '{clean_username}' already exists.")

        if body.password:
            new_hash = hash_password(body.password)
            conn.execute(
                """
                -- Update username, role, and password hash for the user
                UPDATE users
                SET username = ?, role = ?, password_hash = ?
                WHERE id = ?;
                """,
                (clean_username, body.role, new_hash, user_id),
            )
        else:
            conn.execute(
                """
                -- Update username and role while keeping existing password hash
                UPDATE users
                SET username = ?, role = ?
                WHERE id = ?;
                """,
                (clean_username, body.role, user_id),
            )

        updated = conn.execute(
            """
            -- Return updated user details
            SELECT id, username, role, created_at
            FROM users
            WHERE id = ?;
            """,
            (user_id,),
        ).fetchone()
    return dict(updated)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, current_user: dict = Depends(require_admin)):
    """Delete a user account (admins cannot delete their own account)."""
    if user_id == current_user["id"]:
        raise HTTPException(
            status_code=400,
            detail="You cannot delete your own logged-in account.",
        )

    with get_db() as conn:
        target = conn.execute(
            """
            -- Check that the target user exists before deleting
            SELECT id, username
            FROM users
            WHERE id = ?;
            """,
            (user_id,),
        ).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail=f"User {user_id} not found.")

        conn.execute(
            """
            -- Delete the selected user account
            DELETE FROM users
            WHERE id = ?;
            """,
            (user_id,),
        )
    return {"deleted_user_id": user_id, "username": target["username"]}
