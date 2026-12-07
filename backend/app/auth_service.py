"""Local password and opaque-cookie session helpers (no external auth service)."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request, Response

from .database import (
    create_session,
    create_user,
    delete_session,
    get_session_user,
    get_user_by_email,
    user_count,
)


SESSION_COOKIE = "documind_session"
SESSION_DAYS = int(os.getenv("DOCUMIND_SESSION_DAYS", "14"))
_production_mode = os.getenv("DOCUMIND_ENV", "development").strip().lower() == "production"
COOKIE_SECURE = os.getenv("DOCUMIND_COOKIE_SECURE", "true" if _production_mode else "false").lower() == "true"
_attempts: dict[str, list[datetime]] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    result = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return f"pbkdf2_sha256$600000${salt.hex()}${result.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_hex, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256" or int(rounds) < 100_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def _check_rate(request: Request) -> None:
    address = request.client.host if request.client else "unknown"
    now = _now()
    attempts = [moment for moment in _attempts.get(address, []) if now - moment < timedelta(minutes=15)]
    if len(attempts) >= 10:
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Please wait 15 minutes and try again.")
    attempts.append(now)
    _attempts[address] = attempts


def register_user(email: str, password: str, full_name: str, job_title: str = "", organization: str = "") -> dict[str, Any]:
    email = email.strip().lower()
    full_name = full_name.strip()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    if len(password) < 12 or len(password) > 256:
        raise HTTPException(status_code=422, detail="Password must be between 12 and 256 characters.")
    if len(full_name) < 2 or len(full_name) > 100:
        raise HTTPException(status_code=422, detail="Full name must be between 2 and 100 characters.")
    if len(job_title) > 100 or len(organization) > 120:
        raise HTTPException(status_code=422, detail="Profile information is too long.")
    if get_user_by_email(email):
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    now = _now().isoformat()
    user = {
        "id": secrets.token_hex(16), "email": email, "full_name": full_name,
        "job_title": job_title.strip(), "organization": organization.strip(), "password_hash": hash_password(password),
        "preferences_json": '{"strict_citations":true,"auto_scroll":true,"theme":"dark"}',
        "created_at": now, "updated_at": now,
    }
    try:
        create_user(user, claim_legacy_documents=user_count() == 0)
    except Exception as error:
        if get_user_by_email(email):
            raise HTTPException(status_code=409, detail="An account with that email already exists.") from error
        raise
    return {key: user[key] for key in ("id", "email", "full_name", "job_title", "organization")}


def login_user(request: Request, email: str, password: str, remember_me: bool = True) -> tuple[dict[str, Any], str]:
    _check_rate(request)
    account = get_user_by_email(email.strip().lower())
    if not account or not verify_password(password, account["password_hash"]):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    token = secrets.token_urlsafe(32)
    now = _now()
    duration = timedelta(days=SESSION_DAYS) if remember_me else timedelta(hours=12)
    create_session(
        hashlib.sha256(token.encode()).hexdigest(), account["id"],
        now.isoformat(), (now + duration).isoformat(),
    )
    return ({key: account[key] for key in ("id", "email", "full_name", "job_title", "organization")}, token)


def set_session_cookie(response: Response, token: str, remember_me: bool = True) -> None:
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400 if remember_me else None,
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite="strict")


def current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    user = get_session_user(hashlib.sha256(token.encode()).hexdigest(), _now().isoformat())
    if not user:
        raise HTTPException(status_code=401, detail="Your session expired. Sign in again.")
    return user


def logout(request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        delete_session(hashlib.sha256(token.encode()).hexdigest())
    clear_session_cookie(response)
