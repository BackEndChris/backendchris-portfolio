"""Create, replace or remove the admin account. Run by the owner on the machine that runs the app.

python -m app.admin setup     # email, password, authenticator app, recovery codes
python -m app.admin disable   # removes the account: /admin answers 404 again
"""

import secrets
import sys
from getpass import getpass
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import create_db_engine
from app.services import auth
from app.web import SITE_NAME, is_email


def _setup(db: Session, key: str) -> int:
    if auth.get_account(db) is not None:
        if input("An account exists. Type 'replace' to replace it: ").strip() != "replace":
            print("Nothing was changed.")
            return 1
    email = input("Email: ").strip()
    if not is_email(email) or len(email) > 254:
        print("That is not an email address.")
        return 1
    password = getpass(f"Password (at least {auth.MIN_PASSWORD_LENGTH} characters): ")
    if not auth.MIN_PASSWORD_LENGTH <= len(password) <= auth.MAX_PASSWORD_LENGTH:
        print("The password is too short or too long.")
        return 1
    if getpass("Password again: ") != password:
        print("The passwords differ.")
        return 1

    salt = secrets.token_hex(16)
    secret = auth.totp_secret(key, salt)
    encoded, issuer = auth.base32_secret(secret), quote(SITE_NAME)
    print("\nAdd this account to your authenticator app (enter the key by hand, or use the link):")
    print(f"  Key:  {encoded}   (time-based, 6 digits)")
    print(f"  Link: otpauth://totp/{issuer}:{quote(email)}?secret={encoded}&issuer={issuer}")
    for _ in range(3):
        step = auth.matching_step(secret, input("Code shown by the app: ").strip())
        if step is not None:
            break
        print("That code is not correct.")
    else:
        print("Nothing was changed.")
        return 1

    codes = auth.create_account(db, email=email, password=password, totp_salt=salt, used_step=step)
    print("\nDone. Recovery codes, each usable once. Store them away from this machine:")
    for code in codes:
        print(f"  {code}")
    return 0


def main(argv: list[str] | None = None) -> int:
    command = (sys.argv[1:] if argv is None else argv)[:1]
    if command not in (["setup"], ["disable"]):
        print(__doc__)
        return 2
    settings = get_settings()
    engine = create_db_engine(settings.database_url.get_secret_value(), settings.db_connect_timeout_seconds)
    try:
        with Session(engine) as db:
            if command == ["disable"]:
                auth.delete_account(db)
                db.commit()
                print("The admin account was removed.")
                return 0
            if settings.admin_secret_key is None:
                print("Set ADMIN_SECRET_KEY first (32 characters or more, e.g. from: openssl rand -hex 32).")
                return 1
            return _setup(db, settings.admin_secret_key.get_secret_value())
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
