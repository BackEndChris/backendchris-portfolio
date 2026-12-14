# 0007: Admin authentication

**Status:** accepted (merged with L1; retention revised in L3 and L4)

## Context
The PRD requires one admin account, argon2 password hashing, mandatory TOTP, hashed one-time recovery codes, a secure session cookie, CSRF protection and login rate limiting, with admin routes disabled until 2FA is set up.

## Decision
- One account (the table allows only one row), created by `python -m app.admin setup` on the machine that runs the app. No registration, no password reset over the web. Running it again replaces the account and ends every session.
- Admin routes answer 404 until `ADMIN_SECRET_KEY` is set and the account exists. The account is saved only after a code from the authenticator has been verified.
- The TOTP secret is not stored. It is derived as `HMAC-SHA256(ADMIN_SECRET_KEY, salt)`, and the database holds only the salt. A database dump alone cannot produce codes. TOTP (RFC 6238) is implemented with the standard library and tested against the RFC vectors.
- One login step: email, password, and a code or recovery code. There is no half-logged-in state.
- Sessions are rows in the database; the cookie holds a random token, the database its SHA-256. 1 hour idle, 12 hours at most.
- Login attempts are counted per client address (from Caddy's forwarded header only) in the database: 5 per 15 minutes. At most two password hashes are computed at once, so a burst cannot exhaust the container's 256 MB.
- Forms are URL-encoded and read with the standard library.

## Why
No new service or framework is needed for one user. Server-side sessions can be revoked. Deriving the secret avoids an encryption library.

## Alternatives considered
Signed stateless cookies (cannot be revoked); storing the TOTP secret, plain or encrypted (leaks with a dump, or needs another dependency); restricting `/admin` to the owner's address in Caddy (useful extra protection Infra may add, not a substitute).

## Consequences
- A new server variable, `ADMIN_SECRET_KEY`. Losing or changing it means running the setup command again.
- An attacker can use up the attempts of their own address only; someone sharing the owner's address could delay a login by 15 minutes.
- The app keeps the client address of each login attempt for the rate limit. It deletes attempts older than 15 minutes at start, hourly (every minute after a failed cleanup) and at each new attempt, so an address stays at most 75 minutes **while the app and database run**. Nothing is deleted while either is down; it happens at the next start or within a minute of the database returning. A successful login deletes its address's attempts at once. Database dumps leave the table's rows out (`pg_dump --exclude-table-data=login_attempt`). Failed logins are also written to the application log, with the address, and follow log retention (14 days). The app sets a cookie for the owner only. The facts for the privacy notice are in `docs/infra-handoff.md`.
