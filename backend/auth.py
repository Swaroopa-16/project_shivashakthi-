import base64
import hashlib
import hmac
import time
from dataclasses import dataclass

import bcrypt

SESSION_MAX_AGE_SECONDS = 8 * 60 * 60


@dataclass(frozen=True)
class AuthenticatedUser:
    username: str
    role: str
    employee_id: int | None = None
    session_version: int | None = None


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_session_token(
    username: str,
    role: str,
    secret: str,
    now: int | None = None,
    employee_id: int | None = None,
    session_version: int | None = None,
) -> str:
    expires_at = (int(time.time()) if now is None else now) + SESSION_MAX_AGE_SECONDS
    payload = _b64encode(
        f"{username}\0{role}\0{expires_at}\0"
        f"{employee_id if employee_id is not None else ''}\0"
        f"{session_version if session_version is not None else ''}".encode("utf-8")
    )
    signature = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    return f"{payload}.{_b64encode(signature)}"


def read_session_token(token: str | None, secret: str, now: int | None = None) -> AuthenticatedUser | None:
    if not token:
        return None
    try:
        payload, signature = token.split(".", 1)
        expected = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64decode(signature)):
            return None
        fields = _b64decode(payload).decode("utf-8").split("\0")
        if len(fields) == 3:
            username, role, expires_at = fields
            employee_id = session_version = None
        elif len(fields) == 5:
            username, role, expires_at, employee_id_value, session_version_value = fields
            employee_id = int(employee_id_value) if employee_id_value else None
            session_version = int(session_version_value) if session_version_value else None
        else:
            return None
        if role not in {"owner", "employee"}:
            return None
        if (employee_id is None) != (session_version is None):
            return None
        current_time = int(time.time()) if now is None else now
        if int(expires_at) <= current_time:
            return None
    except (ValueError, UnicodeDecodeError):
        return None
    return AuthenticatedUser(
        username=username,
        role=role,
        employee_id=employee_id,
        session_version=session_version,
    )


def credentials_match(
    username: str,
    password: str,
    owner_username: str,
    owner_password: str,
    employee_username: str,
    employee_password: str,
) -> AuthenticatedUser | None:
    submitted_username = username.encode("utf-8")
    submitted_password = password.encode("utf-8")
    owner_username_match = hmac.compare_digest(submitted_username, owner_username.encode("utf-8"))
    owner_password_match = hmac.compare_digest(submitted_password, owner_password.encode("utf-8"))
    employee_username_match = hmac.compare_digest(submitted_username, employee_username.encode("utf-8"))
    employee_password_match = hmac.compare_digest(submitted_password, employee_password.encode("utf-8"))
    owner_match = owner_username_match & owner_password_match
    employee_match = employee_username_match & employee_password_match
    if owner_match:
        return AuthenticatedUser(username=owner_username, role="owner")
    if employee_match:
        return AuthenticatedUser(username=employee_username, role="employee")
    return None


def hash_employee_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_employee_password(password: str, password_hash: str) -> bool:
    if len(password.encode("utf-8")) > 72:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False
