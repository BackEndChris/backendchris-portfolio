"""Launch acceptance run against the image that ships (compose.smoke.yml + compose.acceptance.yml).

    python scripts/acceptance.py          # exit 1 at the first failure, then removes everything
    python scripts/acceptance.py --keep   # leaves it running on 127.0.0.1:18000 for browser checks

It behaves like the owner: creates the account with the setup command, computes one-time codes from the
otpauth link as an authenticator app does (RFC 6238, written here independently of the app), fills every
form of the panel, and checks the public pages. Standard library only. All content is made up.
"""

import base64
import hashlib
import hmac
import re
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = [
    "docker",
    "compose",
    "-p",
    "portfolio-acceptance",
    "-f",
    "compose.smoke.yml",
    "-f",
    "compose.acceptance.yml",
]
BASE = "http://127.0.0.1:18000"
SITE = "https://smoke.example.test"
EMAIL, PASSWORD = "owner@example.com", "acceptance-only-password"  # throwaway database
COOKIE = "__Secure-admin_session"


def check(condition, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def passed(message: str) -> None:
    print(f"PASS {message}", flush=True)


def compose(*args: str) -> str:
    result = subprocess.run([*COMPOSE, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    check(result.returncode == 0, f"docker compose {' '.join(args[:3])}: {result.stderr[-2000:]}")
    return result.stdout


def sql(statement: str) -> str:
    return compose(
        "exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1", "-U", "portfolio", "-d", "portfolio_smoke",
        "-qtAc", statement,
    ).strip()  # fmt: skip


def release_check() -> tuple[int, str]:
    command = [*COMPOSE, "exec", "-T", "app", "python", "-m", "app.release"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return result.returncode, result.stdout


# --- a small browser ---------------------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Browser:
    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(_NoRedirect)
        self.token = ""  # the session cookie, sent by hand: it is Secure and this is plain HTTP
        self.csrf = ""

    def request(self, path: str, data: bytes | None = None, headers: dict | None = None):
        headers = dict(headers or {})
        if self.token:
            headers["Cookie"] = f"{COOKIE}={self.token}"
        request = urllib.request.Request(BASE + path, data=data, headers=headers)
        try:
            response = self.opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def get(self, path: str) -> tuple[int, str]:
        status, _, body = self.request(path)
        return status, body.decode("utf-8", "replace")

    def post(self, path: str, fields: dict, origin: str = SITE):
        body = urllib.parse.urlencode(fields).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Origin": origin}
        return self.request(path, body, headers)

    def upload(self, which: str, content: bytes):
        edge = "acceptance-boundary"
        body = (
            (
                f'--{edge}\r\nContent-Disposition: form-data; name="csrf_token"\r\n\r\n{self.csrf}\r\n'
                f'--{edge}\r\nContent-Disposition: form-data; name="image"; filename="a.png"\r\n'
                f"Content-Type: image/png\r\n\r\n"
            ).encode()
            + content
            + f"\r\n--{edge}--\r\n".encode()
        )
        headers = {"Content-Type": f"multipart/form-data; boundary={edge}", "Origin": SITE}
        return self.request(f"/admin/images/{which}", body, headers)

    def login(self, code: str, password: str = PASSWORD) -> int:
        status, headers, _ = self.post("/admin/login", {"email": EMAIL, "password": password, "code": code})
        cookie = headers.get("set-cookie", "")
        if status == 303:
            self.token = cookie.split("=", 1)[1].split(";", 1)[0]
            attributes = cookie.lower()
            for wanted in ("httponly", "secure", "samesite=strict", "path=/admin"):
                check(wanted in attributes, f"the session cookie lacks {wanted}")
            found = re.search(r'name="csrf_token" value="([^"]+)"', self.get("/admin")[1])
            check(found, "no CSRF token after login")
            self.csrf = found.group(1)
        return status


class Form(HTMLParser):
    """Field names and input types of the page's editing form."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.fields: dict[str, str] = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        name = attributes.get("name")
        if (
            tag in ("input", "textarea")
            and name
            and name != "csrf_token"
            and attributes.get("type") != "hidden"
        ):
            self.fields[name] = "textarea" if tag == "textarea" else attributes.get("type", "text")


# --- the authenticator app ---------------------------------------------------------------------------------


def authenticator(link: str):
    """What an authenticator app does with an otpauth:// link."""
    parts = urllib.parse.urlsplit(link)
    check(parts.scheme == "otpauth" and parts.netloc == "totp", f"not a TOTP link: {link}")
    secret = urllib.parse.parse_qs(parts.query)["secret"][0]
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))

    def code(step: int) -> str:
        digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
        offset = digest[-1] & 15
        number = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
        return f"{number % 1_000_000:06d}"

    return code


def set_up_account():
    command = [*COMPOSE, "exec", "-T", "app", "python", "-u", "-m", "app.admin", "setup"]
    process = subprocess.Popen(
        command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    process.stdin.write(f"{EMAIL}\n{PASSWORD}\n{PASSWORD}\n".encode())
    process.stdin.flush()
    seen = b""
    while b"Code shown by the app:" not in seen:
        byte = process.stdout.read(1)
        check(byte, f"the setup command stopped early: {seen.decode(errors='replace')}")
        seen += byte
    link = re.search(r"otpauth://\S+", seen.decode()).group(0)
    code = authenticator(link)
    step = int(time.time() // 30)
    rest, _ = process.communicate(f"{code(step)}\n".encode(), timeout=60)
    recovery = re.findall(r"\b[0-9a-f]{4}(?:-[0-9a-f]{4}){3}\b", rest.decode())
    check(process.returncode == 0 and len(recovery) == 10, "setup did not finish with 10 recovery codes")
    return code, step, recovery


# --- content -----------------------------------------------------------------------------------------------


def value_for(prefix: str, name: str, kind: str) -> tuple[str, str]:
    """What to type into a field, and what must then appear on a public page."""
    marker = f"Example {prefix} {name.replace('_', ' ')}"
    slug = f"{prefix}-{name}".replace("_", "-")
    if kind == "email":
        return f"{slug}@example.com", f"{slug}@example.com"
    if kind == "url" and name == "video_url":  # only YouTube addresses are accepted (decision 0011)
        return f"https://www.youtube.com/watch?v={prefix}", f"https://www.youtube.com/watch?v={prefix}"
    if kind == "url":
        return f"https://example.com/{slug}", f"https://example.com/{slug}"
    if kind == "date":
        day = date(2020, 3, 1) if name != "end_date" else date(2024, 11, 1)
        return day.isoformat(), day.strftime("%b %Y")
    if kind == "number":
        return "1", ""
    return marker, marker


def fill(browser: Browser, path: str, prefix: str, extra: dict | None = None) -> tuple[list[str], str]:
    """Fill every field the form offers. Returns what to look for and where the save led."""
    status, html = browser.get(path)
    check(status == 200, f"{path} is {status}")
    fields = Form(html).fields
    check(fields, f"{path} has no fields")
    typed, expected = {}, []
    for name, kind in fields.items():
        typed[name], shown = value_for(prefix, name, kind)
        if name != "slug" and shown:
            expected.append(shown)
    typed |= extra or {}
    status, headers, body = browser.post(path, typed | {"csrf_token": browser.csrf})
    check(
        status == 303, f"saving {path} gave {status}: {re.findall(r'text-red-800\">([^<]+)', body.decode())}"
    )
    return expected, headers["location"].split("?")[0]


def public_html(visitor: Browser) -> str:
    status, sitemap = visitor.get("/sitemap.xml")
    check(status == 200, "no sitemap")
    pages = []
    for url in re.findall(r"<loc>([^<]+)</loc>", sitemap):
        status, html = visitor.get(urllib.parse.urlsplit(url).path)
        check(status == 200 and "set-cookie" not in html.lower(), f"{url} is {status}")
        pages.append(html)
    return "\n".join(pages)


def png(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    row = b"\x00" + bytes(color) * width
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(row * height))
        + chunk(b"IEND", b"")
    )


def wait_ready() -> None:
    for _ in range(60):
        try:
            with urllib.request.urlopen(BASE + "/ready", timeout=3):
                return
        except OSError:
            time.sleep(1)
    check(False, "the app did not become ready")


# --- the run -----------------------------------------------------------------------------------------------


def run() -> str:
    visitor, owner = Browser(), Browser()
    compose("up", "-d", "--build", "--wait", "--wait-timeout", "180")
    compose("exec", "-T", "app", "alembic", "upgrade", "head")
    compose("exec", "-T", "app", "python", "-m", "app.seed", "apply")

    check(
        visitor.get("/admin")[0] == 404 and visitor.get("/admin/login")[0] == 404, "panel exists before setup"
    )
    status, report = release_check()
    check(
        status == 1 and "no admin account" in report and "[PLACEHOLDER]" in report, f"release check: {report}"
    )
    passed("before setup: no admin panel; the release check refuses (no account, placeholders)")

    code, step, recovery = set_up_account()
    passed("account created with the setup command; recovery codes issued")

    pages = ["/admin", "/admin/text", "/admin/seo", "/admin/images", "/admin/projects", "/admin/projects/new",
             "/admin/skills/1", "/admin/skills/1/delete"]  # fmt: skip
    for path in pages:
        status, headers, _ = visitor.request(path)
        check(status == 303 and headers["location"] == "/admin/login", f"{path} without a session: {status}")
    for path in ("/admin/text", "/admin/projects/new", "/admin/images/photo/remove", "/admin/logout"):
        check(visitor.post(path, {"name": "intruder"})[0] == 303, f"POST {path} without a session")
    visitor.token = "guessed-token"
    check(visitor.request("/admin")[0] == 303, "a made-up session cookie was accepted")
    visitor.token = ""
    passed("every admin page and action needs a session")

    check(owner.login(code(step)) == 401, "the code used during setup was accepted again")
    check(owner.login(code(step + 1), password="wrong-password-here") == 401, "a wrong password was accepted")
    check(owner.login(code(step + 1)) == 303, "login with an authenticator code failed")
    status, headers, _ = owner.request("/admin")
    check(headers["cache-control"] == "no-store" and headers["x-robots-tag"] == "noindex", "admin headers")
    check(Browser().login(code(step + 1)) == 401, "a one-time code worked twice")
    passed(
        "login with a TOTP code from the otpauth link; each code works once; cookie and headers are strict"
    )

    body = {"name": "intruder", "csrf_token": owner.csrf}
    check(
        owner.post("/admin/text", body, origin="https://evil.example")[0] == 403,
        "another origin was accepted",
    )
    check(
        owner.post("/admin/text", {"name": "intruder"})[0] == 403, "a request without CSRF token was accepted"
    )
    check(
        owner.post("/admin/text", body | {"csrf_token": "guess"})[0] == 403, "a wrong CSRF token was accepted"
    )
    check("intruder" not in public_html(visitor), "a refused request changed the site")
    passed("changes from another site or without the right CSRF token are refused")

    old = owner.token
    owner.post("/admin/logout", {"csrf_token": owner.csrf})
    owner.token = old
    check(owner.request("/admin")[0] == 303, "the cookie still works after logout")
    check(owner.login(recovery[0]) == 303, "a recovery code did not work")
    check(Browser().login(recovery[0]) == 401, "a recovery code worked twice")
    passed("logout ends the session on the server; a recovery code works once")

    for column, age in (("last_seen_at", "61 minutes"), ("expires_at", "1 second")):
        sql(f"UPDATE admin_session SET {column} = now() - interval '{age}'")
        check(owner.request("/admin")[0] == 303, f"an expired session ({column}) still works")
        check(owner.login(recovery[1 if column == "last_seen_at" else 2]) == 303, "login after expiry failed")
    passed("idle and old sessions end")

    # Every field of every form gets its own text, which must then be public.
    expected, _ = fill(owner, "/admin/text", "text")
    for slug in ("pokemon", "routewise", "larp-finance"):
        expected += fill(owner, f"/admin/projects/{slug}", slug)[0]
    seeded_skill = sql("SELECT id FROM skill LIMIT 1")
    status, _, _ = owner.post(f"/admin/skills/{seeded_skill}/delete", {"csrf_token": owner.csrf})
    check(status == 303, "the placeholder skill could not be deleted")
    for name in ("skills", "experience", "education", "certifications", "projects"):
        created, path = fill(owner, f"/admin/{name}/new", f"new-{name}", {"slug": "example-new"})
        changed, _ = fill(owner, path, f"edited-{name}")
        expected += changed
        html = public_html(visitor)
        for text in created:
            # Dates are the same after the edit, so only texts and addresses must be gone.
            if "xample" in text:
                check(text not in html, f"{name}: the old value '{text}' is still public")
        if name == "projects":
            owner.post(f"{path}/delete", {"csrf_token": owner.csrf})
            check(visitor.get("/projects/example-new")[0] == 404, "a deleted project is still there")
            expected = [t for t in expected if t not in changed]
    expected += fill(owner, "/admin/seo", "seo")[0]
    html = public_html(visitor)
    missing = sorted({text for text in expected if text not in html})
    check(not missing, f"saved in the panel but not public: {missing}")
    passed(
        f"every editable field reaches the public site ({len(set(expected))} values); add, edit, delete work"
    )

    status, report = release_check()
    check(status == 0, f"the release check fails after all placeholders were replaced: {report}")
    passed("with made-up content and an account the release check passes")

    # German (L5): each language shows its own text, a new English-only entry changes nothing in German,
    # and the release check turns the missing translation into a to-do list.
    en_home, de_home = visitor.get("/")[1], visitor.get("/de")[1]
    check('<html lang="en">' in en_home and '<html lang="de">' in de_home, "page languages")
    check(">Example text headline<" in en_home and ">Example text headline<" not in de_home, "headline leaks")
    check(
        ">Example text headline de<" in de_home and ">Example text headline de<" not in en_home, "no German"
    )
    check('hreflang="de" href="' + SITE + '/de"' in en_home, "no hreflang on the home page")
    check("Mär 2020" in visitor.get("/de/about")[1], "German dates")
    check("Meine Projekte ansehen" in de_home and "View my projects" not in de_home, "interface language")
    passed("English and German pages show their own text, language attributes and hreflang")

    german_before = {
        path: visitor.get(path)[1] for path in ("/de", "/de/about", "/de/projects", "/de/contact")
    }
    status, _, _ = owner.post(
        "/admin/projects/new",
        {"csrf_token": owner.csrf, "slug": "english-only", "title": "English Only",
         "summary": "Only in English", "problem": "A problem"},
    )  # fmt: skip
    check(status == 303, f"creating the English-only project gave {status}")
    check(visitor.get("/projects/english-only")[0] == 200, "the English page is missing")
    check(visitor.get("/de/projects/english-only")[0] == 404, "a German page exists without German text")
    for path, html in german_before.items():
        check(visitor.get(path)[1] == html, f"adding English content changed the German page {path}")
    status, report = release_check()
    check(status == 1 and "no German text yet: project:english-only" in report, f"release check: {report}")
    status, _, _ = owner.post(
        "/admin/projects/english-only",
        {"csrf_token": owner.csrf, "title": "English Only", "summary": "Only in English",
         "problem": "A problem", "summary_de": "Nur Deutsch-Test", "problem_de": "Ein Problem"},
    )  # fmt: skip
    check(status == 303, f"saving the German text gave {status}")
    check(visitor.get("/de/projects/english-only")[0] == 200, "the German page did not appear")
    check("Only in English" in visitor.get("/projects/english-only")[1], "English changed by German edit")
    check(release_check()[0] == 0, f"release check after translating: {release_check()[1]}")
    owner.post("/admin/projects/english-only/delete", {"csrf_token": owner.csrf})
    passed("a new English-only entry leaves German untouched until translated; the release check lists it")

    check(owner.upload("photo", png(900, 1000, (90, 110, 140)))[0] == 303, "photo upload failed")
    first = re.search(r"/media/photo-[0-9a-f]{64}\.jpg", visitor.get("/")[1]).group(0)
    check(owner.upload("photo", b"not a picture")[0] == 422 and visitor.get(first)[0] == 200, "bad upload")
    check(owner.upload("photo", png(900, 900, (40, 50, 70)))[0] == 303, "photo replacement failed")
    second = re.search(r"/media/photo-[0-9a-f]{64}\.jpg", visitor.get("/")[1]).group(0)
    check(second != first and visitor.get(first)[0] == 404, "the replaced photo is still served")
    owner.post("/admin/images/photo/remove", {"csrf_token": owner.csrf})
    check("/media/photo-" not in visitor.get("/")[1] and visitor.get(second)[0] == 404, "photo not removed")
    check(owner.upload("photo", png(900, 900, (90, 110, 140)))[0] == 303, "photo upload failed")
    check(owner.upload("share", png(1600, 900, (240, 240, 240)))[0] == 303, "share image upload failed")
    home = visitor.get("/")[1]
    pictures = re.findall(r"/media/(?:photo|share)-[0-9a-f]{64}\.jpg", home)
    check(len(set(pictures)) == 2, "both pictures should be on the home page")
    compose("up", "-d", "--force-recreate", "--wait", "app")
    wait_ready()
    for picture in set(pictures):
        check(visitor.get(picture)[0] == 200, f"{picture} did not survive a new container")
    passed("pictures: upload, rejection, replacement, removal; they and the content survive a new container")

    sql("DELETE FROM login_attempt")
    old, recent = "now() - interval '16 minutes'", "now() - interval '1 minute'"
    values = f"('198.51.100.1', {old}), ('198.51.100.2', {recent})"
    sql(f"INSERT INTO login_attempt (address, attempted_at) VALUES {values}")
    compose("restart", "app")
    wait_ready()
    for _ in range(20):
        if sql("SELECT string_agg(address, ',') FROM login_attempt") == "198.51.100.2":
            break
        time.sleep(1)
    check(sql("SELECT string_agg(address, ',') FROM login_attempt") == "198.51.100.2", "expired attempt kept")
    passed("expired login attempts are deleted when the app starts, with nobody logging in")

    sql("DELETE FROM login_attempt")
    stranger = Browser()
    for _ in range(5):
        check(stranger.login("000000", password="wrong-password-here") == 401, "expected a refused login")
    check(stranger.login(recovery[3]) == 429, "the sixth attempt was not refused")
    passed("the sixth login attempt is refused, even with correct details")
    sql("DELETE FROM login_attempt")
    return recovery[4]


def main() -> int:
    keep = "--keep" in sys.argv[1:]
    try:
        compose("down", "-v", "--remove-orphans")
        unused = run()
        if keep:
            print(f"Running on {BASE}. Admin: {EMAIL} / {PASSWORD}, recovery code {unused}")
        else:
            owner = Browser()
            check(owner.login(unused) == 303, "login failed")
            compose("exec", "-T", "app", "python", "-m", "app.admin", "disable")
            check(owner.request("/admin")[0] == 404, "the panel is still there after disable")
            passed("'disable' removes the account, its sessions and the panel")
        print("ACCEPTANCE PASSED")
        return 0
    finally:
        if not keep:
            compose("down", "-v", "--remove-orphans")


if __name__ == "__main__":
    raise SystemExit(main())
