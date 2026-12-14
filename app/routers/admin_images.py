"""Upload, replace and remove the profile photo and the link preview image."""

import logging

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app import models
from app.routers.admin import Current, Form, protected_router
from app.routers.public import Db
from app.services import media
from app.web import render

logger = logging.getLogger(__name__)
protected = protected_router()


def _spec(which: str) -> media.Spec:
    if which not in media.IMAGES:
        raise HTTPException(status_code=404)
    return media.IMAGES[which]


def _page(request: Request, db: Session, session, errors: dict | None = None):
    media_dir = request.app.state.settings.media_dir
    images = []
    for which, spec in media.IMAGES.items():
        row = db.get(models.ContentSlot, spec.slot)
        url = row.value if row and not media.is_missing(media_dir, row.value) else ""
        images.append((which, spec, url, row is not None))
    context = {
        "csrf_token": session.csrf_token,
        "images": images,
        "errors": errors or {},
        "saved": request.query_params.get("saved") == "1",
        "max_mb": media.MAX_UPLOAD_BYTES // (1024 * 1024),
    }
    return render(request, "admin/images.html", context, 422 if errors else 200)


def _set_slot(request: Request, db: Session, spec: media.Spec, url: str | None) -> None:
    """Point the slot at the new picture, then delete the old file: never the other way round."""
    row = db.get(models.ContentSlot, spec.slot)
    old = row.value if row else None
    if url is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(models.ContentSlot(key=spec.slot, value=url))
    else:
        row.value = url
    db.commit()
    if old and old != url:
        try:
            media.delete(request.app.state.settings.media_dir, old)
        except OSError:
            logger.warning("An old picture could not be deleted", exc_info=True)


@protected.get("/admin/images")
def images_form(request: Request, db: Db, session: Current):
    return _page(request, db, session)


@protected.post("/admin/images/{which}")
def upload(request: Request, db: Db, session: Current, form: Form, which: str):
    spec = _spec(which)
    data = form.get("image")
    if not isinstance(data, bytes) or not data:
        return _page(request, db, session, {which: "Choose a picture first."})
    try:
        processed = media.process(data, spec)
    except media.ImageRejected as error:
        return _page(request, db, session, {which: str(error)})
    try:
        url = media.store(request.app.state.settings.media_dir, spec, processed)
    except OSError:
        logger.error("The media directory cannot be written", exc_info=True)
        return _page(request, db, session, {which: "The picture could not be saved on the server."})
    _set_slot(request, db, spec, url)
    return RedirectResponse("/admin/images?saved=1", status_code=303)


@protected.post("/admin/images/{which}/remove")
def remove(request: Request, db: Db, session: Current, which: str):
    _set_slot(request, db, _spec(which), None)
    return RedirectResponse("/admin/images?saved=1", status_code=303)
