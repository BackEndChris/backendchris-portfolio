"""The single admin account: password, one-time codes, sessions and login throttling.

See docs/decisions/0007-admin-authentication.md.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import threading
import time
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models import AdminRecoveryCode, AdminSession, AdminUser, LoginAttempt

ACCOUNT_ID = 1
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 200
TOTP_PERIOD_SECONDS = 30
RECOVERY_CODE_COUNT = 10
ATTEMPT_LIMIT = 5
ATTEMPT_WINDOW = timedelta(minutes=15)
# How often the app deletes attempts that left the window: an address is kept for 75 minutes at most.
PURGE_INTERVAL = timedelta(hours=1)
PURGE_RETRY = timedelta(minutes=1)  # after a failure, such as a database still starting
SESSION_LIFETIME = timedelta(hours=12)
SESSION_IDLE_LIMIT = timedelta(hours=1)

# OWASP's argon2id minimum (19 MiB, 2 passes). With the semaphore, hashing never needs more than 38 MiB
# of the container's 256 MB, however many requests arrive at once.
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_hashing = threading.BoundedSemaphore(2)


def _now() -> datetime:
    return datetime.now(UTC)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# --- one-time codes (RFC 6238, SHA-1, 6 digits: what authenticator apps expect)


def totp_secret(secret_key: str, salt: str) -> bytes:
    """Derived, never stored: a database dump alone cannot produce codes."""
    return hmac.new(secret_key.encode(), b"totp:" + salt.encode(), hashlib.sha256).digest()[:20]


def totp_code(secret: bytes, step: int, digits: int = 6) -> str:
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**digits).zfill(digits)


def matching_step(secret: bytes, code: str, now: float | None = None) -> int | None:
    """The time step the code belongs to, allowing one step of clock drift either way."""
    current = int((time.time() if now is None else now) // TOTP_PERIOD_SECONDS)
    for step in (current, current - 1, current + 1):
        if hmac.compare_digest(totp_code(secret, step).encode(), code.encode()):
            return step
    return None


def base32_secret(secret: bytes) -> str:
    return base64.b32encode(secret).decode().rstrip("=")


# --- account


def get_account(db: Session) -> AdminUser | None:
    return db.get(AdminUser, ACCOUNT_ID)


def _normalize_recovery_code(code: str) -> str:
    return code.replace("-", "").replace(" ", "").lower()


def delete_account(db: Session) -> None:
    """Also ends every session. The caller commits."""
    for model in (AdminSession, AdminRecoveryCode, LoginAttempt, AdminUser):
        db.execute(delete(model))


def create_account(db: Session, *, email: str, password: str, totp_salt: str, used_step: int) -> list[str]:
    """Replace any existing account and return the new recovery codes, which are shown only once."""
    delete_account(db)
    db.add(
        AdminUser(
            id=ACCOUNT_ID,
            email=email,
            password_hash=_hasher.hash(password),
            totp_salt=totp_salt,
            totp_last_step=used_step,
        )
    )
    codes = [secrets.token_hex(8) for _ in range(RECOVERY_CODE_COUNT)]
    db.add_all(AdminRecoveryCode(code_hash=_sha256(code)) for code in codes)
    db.commit()
    return ["-".join(code[i : i + 4] for i in range(0, 16, 4)) for code in codes]


def _password_matches(stored_hash: str, password: str) -> bool:
    with _hashing:
        try:
            return _hasher.verify(stored_hash, password)
        except (Argon2Error, InvalidHashError):
            return False


def check_login(db: Session, secret_key: str, email: str, password: str, code: str) -> bool:
    """Password and a fresh code, or password and an unused recovery code. A used code is spent."""
    account = get_account(db)
    if account is None or len(password) > MAX_PASSWORD_LENGTH:
        return False
    # The password is always checked, so a wrong email takes the same time as a wrong password.
    password_ok = _password_matches(account.password_hash, password)
    if not password_ok or email.strip().casefold() != account.email.casefold():
        return False
    step = matching_step(totp_secret(secret_key, account.totp_salt), code.strip())
    if step is not None:
        # One statement, so two requests cannot both use the same code.
        statement = (
            update(AdminUser)
            .where(AdminUser.id == ACCOUNT_ID, AdminUser.totp_last_step < step)
            .values(totp_last_step=step)
        )
    else:
        code_hash = _sha256(_normalize_recovery_code(code))
        statement = delete(AdminRecoveryCode).where(AdminRecoveryCode.code_hash == code_hash)
    used = db.execute(statement).rowcount
    db.commit()
    return used == 1


# --- throttling


def _expired_attempts():
    return delete(LoginAttempt).where(LoginAttempt.attempted_at < _now() - ATTEMPT_WINDOW)


def purge_expired_attempts(db: Session) -> None:
    """The retention rule for visitor addresses; it must not depend on anyone trying to log in."""
    db.execute(_expired_attempts())
    db.commit()


def allow_attempt(db: Session, address: str) -> bool:
    """Record a login attempt, unless this address has used up its attempts."""
    # Serialises attempts from one address, so parallel requests cannot all slip under the limit.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(address))))
    db.execute(_expired_attempts())
    used = db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.address == address))
    allowed = used < ATTEMPT_LIMIT
    if allowed:
        db.add(LoginAttempt(address=address, attempted_at=_now()))
    db.commit()
    return allowed


def forget_attempts(db: Session, address: str) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.address == address))
    db.commit()


# --- sessions


def start_session(db: Session) -> str:
    """Returns the cookie value. Only its hash is stored."""
    token, now = secrets.token_urlsafe(32), _now()
    db.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
    db.add(
        AdminSession(
            token_hash=_sha256(token),
            csrf_token=secrets.token_urlsafe(32),
            last_seen_at=now,
            expires_at=now + SESSION_LIFETIME,
        )
    )
    db.commit()
    return token


def find_session(db: Session, token: str) -> AdminSession | None:
    session = db.get(AdminSession, _sha256(token))
    now = _now()
    if session is None or session.expires_at <= now or session.last_seen_at <= now - SESSION_IDLE_LIMIT:
        return None
    session.last_seen_at = now
    db.commit()
    db.refresh(session)
    return session


def end_session(db: Session, session: AdminSession) -> None:
    db.delete(session)
    db.commit()
