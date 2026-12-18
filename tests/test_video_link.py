"""The optional YouTube walkthrough link (decision 0011): validation, admin, public pages, no side effects."""

import re

import pytest
from sqlalchemy.orm import Session

from app import models
from app.release import check_release
from app.services import content, translation
from app.web import is_youtube_url
from tests.test_admin import client, count, csrf_token, login, post, recovery_codes  # noqa: F401
from tests.test_admin_content import editor  # noqa: F401
from tests.test_bilingual import PAGES, SITE, alternates, change, head, site  # noqa: F401
from tests.test_release import ready_db, settings  # noqa: F401

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=abc123",
        "https://youtube.com/watch?v=abc123",
        "https://m.youtube.com/watch?v=abc123",
        "https://youtu.be/abc123",
        "https://YouTube.com/watch?v=abc123",
        "https://www.youtube.com/playlist?list=PL123",
    ],
)
def test_youtube_addresses_are_accepted(url):
    assert is_youtube_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        None,
        "http://www.youtube.com/watch?v=abc",  # not https
        "//www.youtube.com/watch?v=abc",
        "https://youtube.com",  # no video
        "https://youtube.com/",
        "https://youtube.com.evil.example/watch?v=abc",  # look-alikes
        "https://evilyoutube.com/watch?v=abc",
        "https://www.youtube.com.evil.example/x",
        "https://youtube.com@evil.example/x",  # user name trick
        "https://www.youtube.com:evil@evil.example/x",
        "https://evil.example/https://www.youtube.com/watch",
        "https://evil.example/?u=youtube.com/watch",
        "https://youtube.com\\@evil.example/x",  # backslash trick
        "https://www.youtube.com:8443/watch?v=abc",  # port
        "https://www.youtube-nocookie.com/embed/abc",  # embed host
        "https://music.youtube.com/watch?v=abc",  # exact hosts only
        "https://studio.youtube.com/x",
        "https://www.youtube.com/watch?v=a b",
        "javascript:alert(1)",
        "https://" + "a" * 300 + ".youtube.com/x",
    ],
)
def test_everything_else_is_refused(url):
    assert not is_youtube_url(url)


def save(editor, slug="demo", summary="Summary", **extra):  # noqa: F811
    return editor.save(f"/admin/projects/{slug}", title="Demo", summary=summary, **extra)


def test_the_video_link_can_be_added_changed_and_removed_in_the_panel(editor, db):  # noqa: F811
    editor.save("/admin/projects/new", slug="demo", title="Demo", summary="Summary", problem="P")
    form = editor.get("/admin/projects/demo").text
    assert 'name="video_url"' in form and "Video walkthrough (YouTube address)" in form
    assert "https://" not in re.search(r'name="video_url"[^>]*', form).group(0)
    assert "never as an embedded player" in form

    assert save(editor, video_url=VIDEO).status_code == 303
    with Session(db) as s:
        assert s.get(models.Project, "demo").video_url == VIDEO
    assert f'value="{VIDEO}"' in editor.get("/admin/projects/demo").text
    other = "https://youtu.be/abc123"
    save(editor, video_url=other)
    save(editor, video_url="")  # removable
    with Session(db) as s:
        assert s.get(models.Project, "demo").video_url is None
        assert s.get(models.Project, "demo").docs_url is None  # the unused column is left alone


@pytest.mark.parametrize(
    "bad",
    [
        "http://youtu.be/abc",
        "https://evil.example/watch?v=1",
        "https://youtube.com.evil.example/x",
        "youtu.be/abc",
    ],
)
def test_a_wrong_video_address_is_refused_and_nothing_is_saved(editor, db, bad):  # noqa: F811
    editor.save("/admin/projects/new", slug="demo", title="Demo", summary="Summary", problem="P")
    response = save(editor, video_url=bad, summary="Changed")
    assert response.status_code == 422 and "YouTube address" in response.text
    with Session(db) as s:
        project = s.get(models.Project, "demo")
        assert project.video_url is None and project.summary == "Summary"


def test_an_old_form_without_the_field_keeps_the_link(editor, db):  # noqa: F811
    """Saving the other fields must not remove a link just because the request did not carry it."""
    editor.save(
        "/admin/projects/new", slug="demo", title="Demo", summary="Summary", problem="P", video_url=VIDEO
    )
    with Session(db) as s:
        assert s.get(models.Project, "demo").video_url == VIDEO


def video_links(html: str) -> list[str]:
    return re.findall(r'<a href="(https://(?:www\.)?youtu[^"]*)"', html)


def test_the_link_is_an_ordinary_outbound_link_in_both_languages(site):  # noqa: F811
    web, db = site
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "video_url", VIDEO))
    pages = (
        ("/projects", "Watch project walkthrough"),
        ("/de/projects", "Projektvorstellung ansehen"),
        ("/projects/pokemon", "Watch project walkthrough"),
        ("/de/projects/pokemon", "Projektvorstellung ansehen"),
    )
    for path, label in pages:
        page = web.get(path).text
        assert video_links(page) == [VIDEO], path
        assert label in page
        assert (
            "<iframe" not in page and "<script" not in page and "<video" not in page and "<embed" not in page
        )
    assert "Watch project walkthrough" not in web.get("/de/projects").text
    assert "Projektvorstellung" not in web.get("/projects").text
    # only the project that has one shows it
    assert video_links(web.get("/projects/routewise").text) == []
    # headers: nothing was loosened for YouTube, no cookie, nothing is loaded from it
    response = web.get("/projects/pokemon")
    assert "youtube" not in response.headers["content-security-policy"].lower()
    assert "set-cookie" not in response.headers
    loaded = re.findall(r'<(?:link|script|img|iframe|source)\b[^>]*?\b(?:href|src)="([^"]*)"', response.text)
    assert not any(
        "youtu" in url for url in loaded if not url.startswith("https://github") and "alternate" not in url
    )


def test_a_stored_address_that_is_not_youtube_is_never_linked(site):  # noqa: F811
    """Defence in depth: the template re-checks, whatever the database holds."""
    web, db = site
    with Session(db) as s, s.begin():
        s.connection().exec_driver_sql("ALTER TABLE project DROP CONSTRAINT ck_project_video_url_youtube")
        s.get(models.Project, "pokemon").video_url = "https://evil.example/x"
    assert "evil.example" not in web.get("/projects/pokemon").text
    assert "evil.example" not in web.get("/projects").text


def test_pages_without_a_video_are_unchanged(site):  # noqa: F811
    web, db = site
    before = {p: web.get(p).text for p in PAGES}
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "video_url", None))
    assert {p: web.get(p).text for p in PAGES} == before
    assert (
        "walkthrough" not in "".join(before.values()).lower()
        and "projektvorstellung" not in "".join(before.values()).lower()
    )


def test_the_video_link_is_shared_never_translated_and_never_required(site):  # noqa: F811
    web, db = site
    with Session(db) as s:
        assert "video_url" not in {t.en for texts in translation.ENTITIES.values() for t in texts}
        assert translation.release_problems(content.get_slots(s), content.get_projects(s)) == []
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "video_url", VIDEO))
    with Session(db) as s:
        assert translation.release_problems(content.get_slots(s), content.get_projects(s)) == []
    # a project with a link and no German text is simply a pending project, as before
    page = web.get("/de/projects/pokemon").text
    assert alternates(page) and 'name="robots"' not in head(page)


def test_the_release_check_neither_needs_nor_complains_about_the_video(ready_db, settings):  # noqa: F811
    assert check_release(settings) == []  # no video anywhere: ready
    with Session(ready_db) as s, s.begin():
        s.get(models.Project, "demo").video_url = VIDEO
    assert check_release(settings) == []
