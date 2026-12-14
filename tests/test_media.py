"""Uploaded pictures (decision 0008): what is accepted, what is stored, and who may manage it."""

import io
import re

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from sqlalchemy.orm import Session

from app import models
from app.config import Settings
from app.main import create_app
from app.release import check_release
from app.services import media
from tests.test_admin import KEY, SITE, count, csrf_token, login, post, recovery_codes  # noqa: F401

PHOTO, SHARE = media.IMAGES["photo"], media.IMAGES["share"]


def picture(size=(900, 1200), fmt="JPEG", mode="RGB", color=(200, 30, 30), **options) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, color).save(out, fmt, **options)
    return out.getvalue()


def opened(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_each_accepted_format_becomes_a_cropped_jpeg(fmt):
    for spec in (PHOTO, SHARE):
        result = opened(media.process(picture((2400, 1600), fmt), spec))
        assert result.format == "JPEG" and result.size == spec.size and result.mode == "RGB"


def test_no_metadata_comment_or_appended_data_survives():
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    exif[0x8825] = {1: "N", 2: (52.0, 31.0, 12.0)}  # GPS position
    upload = picture(exif=exif, comment=b"SecretComment", icc_profile=b"not a real profile") + b"SecretTail"
    stored = media.process(upload, PHOTO)
    for secret in (b"SecretCameraMaker", b"SecretComment", b"SecretTail", b"not a real profile"):
        assert secret not in stored
    result = opened(stored)
    assert not result.getexif() and "comment" not in result.info and "icc_profile" not in result.info


def test_png_text_is_dropped_too():
    text = PngImagePlugin.PngInfo()
    text.add_text("Author", "SecretAuthor")
    assert b"SecretAuthor" not in media.process(picture(fmt="PNG", pnginfo=text), PHOTO)


def test_a_sideways_photograph_is_turned_upright():
    image = Image.new("RGB", (1200, 900), "blue")
    image.paste((255, 0, 0), (0, 0, 600, 900))  # left half red: after turning 90° clockwise it is on top
    exif = Image.Exif()
    exif[0x0112] = 6
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    result = opened(media.process(out.getvalue(), PHOTO))
    top, bottom = result.getpixel((400, 100)), result.getpixel((400, 700))
    assert top[0] > 200 and bottom[2] > 200


def test_transparency_becomes_white():
    result = opened(media.process(picture(fmt="PNG", mode="RGBA", color=(0, 0, 0, 0)), PHOTO))
    assert min(result.getpixel((10, 10))) > 250


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "not a readable"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "not a readable"),
        (picture(fmt="GIF"), "not a readable"),
        (picture(fmt="BMP"), "not a readable"),
        (picture()[:400], "not a readable"),
        (picture((299, 900)), "at least 300"),
        (picture((5001, 4000), "PNG"), "million pixels"),
        (b"\xff" * (media.MAX_UPLOAD_BYTES + 1), "larger than"),
    ],
    ids=["empty", "svg", "gif", "bmp", "truncated", "small", "huge", "heavy"],
)
def test_unacceptable_uploads_are_refused(data, message):
    with pytest.raises(media.ImageRejected, match=message):
        media.process(data, PHOTO)


def test_animations_are_refused():
    frames = [Image.new("RGB", (400, 400), color) for color in ("red", "blue")]
    out = io.BytesIO()
    frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:])
    with pytest.raises(media.ImageRejected, match="Animated"):
        media.process(out.getvalue(), PHOTO)


@pytest.mark.parametrize(
    "url", ["/media/../app/config.py", "/media/photo-1.jpg", "/static/og-image.png", "/media/"]
)
def test_only_our_own_names_are_files(tmp_path, url):
    assert media.path_of(tmp_path, url) is None


# --- through the admin panel ---------------------------------------------------------------------------


@pytest.fixture
def media_dir(tmp_path):
    return tmp_path / "media"


@pytest.fixture
def settings(test_database_url, media_dir):
    return Settings(database_url=test_database_url, site_url=SITE, admin_secret_key=KEY, media_dir=media_dir)


@pytest.fixture
def editor(recovery_codes, settings):  # noqa: F811
    with TestClient(create_app(settings), base_url=SITE, follow_redirects=False) as client:
        assert login(client).status_code == 303
        client.token = csrf_token(client)
        yield client


def upload(client, which="photo", data=None, token=None, **headers):
    return client.post(
        f"/admin/images/{which}",
        data={"csrf_token": client.token if token is None else token},
        files={"image": ("upload.jpg", picture() if data is None else data, "image/jpeg")},
        headers={"origin": SITE} | headers,
    )


def slot(engine, key="photo") -> str | None:
    with Session(engine) as s:
        row = s.get(models.ContentSlot, key)
        return row.value if row else None


def test_upload_replace_and_remove(editor, db, media_dir):
    assert upload(editor).headers["location"] == "/admin/images?saved=1"
    first = slot(db)
    served = editor.get(first)
    assert re.fullmatch(r"/media/photo-[0-9a-f]{64}\.jpg", first) and served.status_code == 200
    assert served.headers["content-type"] == "image/jpeg" and "set-cookie" not in served.headers
    assert served.headers["x-content-type-options"] == "nosniff" and editor.head(first).status_code == 200
    assert f'src="{first}"' in editor.get("/").text and first in editor.get("/admin/images").text

    upload(editor, data=picture(color=(10, 200, 10)))
    second = slot(db)
    assert second != first and editor.get(first).status_code == 404
    assert [p.name for p in media_dir.iterdir()] == [second.removeprefix("/media/")]

    post(editor, "/admin/images/photo/remove", {"csrf_token": editor.token})
    assert slot(db) is None and not list(media_dir.iterdir()) and second not in editor.get("/").text


def test_the_preview_image_is_advertised_to_other_sites(editor, db):
    upload(editor, "share", picture((2000, 1400)))
    home = editor.get("/").text
    assert f'property="og:image" content="{SITE}{slot(db, "seo_image")}"' in home
    assert 'property="og:image:width" content="1200"' in home


def test_a_rejected_upload_keeps_the_current_picture(editor, db, media_dir):
    upload(editor)
    current = slot(db)
    response = upload(editor, data=b"not a picture")
    assert response.status_code == 422 and "not a readable" in response.text
    assert slot(db) == current and len(list(media_dir.iterdir())) == 1


def test_uploading_needs_the_session_the_token_and_the_same_site(editor, db, media_dir):
    assert upload(editor, token="guess").status_code == 403
    assert upload(editor, origin="https://evil.example").status_code == 403
    editor.cookies.clear()
    response = upload(editor)
    assert response.status_code == 303 and response.headers["location"] == "/admin/login"
    assert count(db, models.ContentSlot) == 0 and not media_dir.exists()


def test_a_body_over_the_limit_is_cut_off(editor, db):
    assert upload(editor, data=b"x" * (media.MAX_UPLOAD_BYTES + 100_000)).status_code == 413
    assert count(db, models.ContentSlot) == 0


def test_files_are_not_accepted_anywhere_else(editor):
    files = {"image": ("x.jpg", picture(), "image/jpeg")}
    response = editor.post(
        "/admin/text", files=files, data={"csrf_token": editor.token}, headers={"origin": SITE}
    )
    assert response.status_code == 415
    assert editor.post("/admin/login", files=files, headers={"origin": SITE}).status_code == 415


def test_a_picture_whose_file_is_gone_is_hidden_and_reported(editor, db, settings, media_dir):
    upload(editor)
    url = slot(db)
    for file in media_dir.iterdir():
        file.unlink()
    assert url not in editor.get("/").text and editor.get("/admin/images").status_code == 200
    assert "the picture in content slot photo is missing from the media directory" in check_release(settings)
