"""Email and password accounts with revocable sessions."""
import hashlib
import hmac
import os
import re
import secrets
import uuid

from fastapi import HTTPException

from app.database import connect, hit_limit

SESSION_DAYS = 30
LOGIN_LIMIT, LOGIN_WINDOW_SECONDS = 10, 15 * 60
SIGNUP_LIMIT, SIGNUP_WINDOW_SECONDS = 200, 24 * 60 * 60
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


# Checked when an email is unknown, so both failures take the same time.
_DUMMY_HASH = _hash_password(secrets.token_hex(16))


def _password_matches(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split(":", 1)[0])
    return hmac.compare_digest(_hash_password(password, salt), stored)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not _EMAIL.fullmatch(email):
        raise HTTPException(422, "Enter a valid email address.")
    return email


def _start_session(conn, user_id, email: str) -> dict:
    token = secrets.token_urlsafe(32)
    conn.execute("delete from sessions where expires_at < now()")
    conn.execute(
        "insert into sessions (token_hash, user_id, expires_at)"
        " values (%s, %s, now() + make_interval(days => %s))",
        (_digest(token), user_id, SESSION_DAYS),
    )
    return {"access_token": token, "user": {"id": str(user_id), "email": email}}


def sign_up(email: str, password: str) -> dict:
    email = _normalize_email(email)
    with connect() as conn:
        if hit_limit(conn, "signup", SIGNUP_LIMIT, SIGNUP_WINDOW_SECONDS):
            raise HTTPException(429, "Too many new accounts today. Please try again tomorrow.")
        user_id = uuid.uuid4()
        created = conn.execute(
            "insert into users (id, email, password_hash) values (%s, %s, %s)"
            " on conflict (email) do nothing returning id",
            (user_id, email, _hash_password(password)),
        ).fetchone()
        if not created:
            raise HTTPException(409, "An account with this email already exists. Sign in instead.")
        return _start_session(conn, user_id, email)


def sign_in(email: str, password: str) -> dict:
    email = _normalize_email(email)
    key = f"login:{_digest(email)}"
    with connect() as conn:
        if hit_limit(conn, key, LOGIN_LIMIT, LOGIN_WINDOW_SECONDS):
            raise HTTPException(429, "Too many attempts. Please try again in 15 minutes.")
        user = conn.execute(
            "select id, password_hash from users where email = %s", (email,)
        ).fetchone()
        matches = _password_matches(password, user["password_hash"] if user else _DUMMY_HASH)
        if not user or not matches:
            raise HTTPException(401, "Email or password is incorrect.")
        conn.execute("delete from rate_limits where key = %s", (key,))
        return _start_session(conn, user["id"], email)


def sign_out(token: str) -> None:
    with connect() as conn:
        conn.execute("delete from sessions where token_hash = %s", (_digest(token),))


def user_for_token(token: str) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "select u.id, u.email from sessions s join users u on u.id = s.user_id"
            " where s.token_hash = %s and s.expires_at > now()",
            (_digest(token),),
        ).fetchone()
