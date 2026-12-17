"""Editing the public content. Every route is on a `protected_router()`: session and CSRF token needed."""

from dataclasses import dataclass, replace

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.routers.admin import Current, Form, protected_router
from app.routers.public import Db
from app.services import content, slots, translation
from app.services.forms import Field, bilingual, validate
from app.web import render

protected = protected_router()

ORDER = Field("sort_order", "Order", "number", help="Lower numbers come first.")


@dataclass(frozen=True)
class Kind:
    model: type
    title: str
    singular: str
    fields: tuple[Field, ...]
    label: str  # the attribute that names an item in lists
    detail: str  # the attribute shown beside it


DATES = (
    Field("start_date", "Start date", "date", required=True),
    Field("end_date", "End date", "date", help="Leave empty for “present”."),
)

KINDS = {
    "projects": Kind(
        models.Project,
        "Projects",
        "project",
        (
            Field(
                "title",
                "Title",
                required=True,
                translate=True,
                de_help="Only if the German title differs. Empty: the English title is used.",
            ),
            Field("summary", "Short description", "text", required=True, max_length=600, translate=True),
            Field("stack", "Technology stack", max_length=600, help="Separate with commas."),
            Field("github_url", "GitHub repository", "url", max_length=300),
            Field(
                "video_url",
                "Video walkthrough (YouTube address)",
                "youtube",
                max_length=300,
                help="Optional. Shown as a link to YouTube in both languages, never as an embedded player. "
                "Leave empty until the video exists; empty it again to remove the link.",
            ),
            Field("external_url", "Website", "url", max_length=300),
            *(
                Field(
                    name,
                    label,
                    "text",
                    max_length=20_000,
                    help="Case study. Empty sections are hidden.",
                    translate=True,
                )
                for name, label in content.CASE_STUDY_SECTIONS
            ),
            ORDER,
        ),
        "title",
        "slug",
    ),
    "skills": Kind(
        models.Skill,
        "Skills",
        "skill",
        (
            Field("name", "Skill", required=True, max_length=100),
            Field(
                "category",
                "Category",
                required=True,
                max_length=100,
                translate=True,
                de_help="One German name per category: write it on any skill in it.",
            ),
            Field("sort_order", "Order", "number", help="A category is placed by its lowest number."),
        ),
        "name",
        "category",
    ),
    "experience": Kind(
        models.Experience,
        "Experience",
        "position",
        (
            Field("title", "Job title", required=True, translate=True),
            Field("org", "Organisation", required=True),
            *DATES,
            Field("description", "Description", "text", max_length=5000, translate=True),
            ORDER,
        ),
        "title",
        "org",
    ),
    "education": Kind(
        models.Education,
        "Education",
        "course or degree",
        (
            Field("title", "Degree or course", required=True, translate=True),
            Field("school", "School", required=True),
            *DATES,
            ORDER,
        ),
        "title",
        "school",
    ),
    "certifications": Kind(
        models.Certification,
        "Certifications",
        "certification",
        (
            Field(
                "title",
                "Certificate",
                required=True,
                translate=True,
                de_help="Only if the German name differs. Empty: the English name is used.",
            ),
            Field("issuer", "Issued by", required=True),
            Field("issued_date", "Date issued", "date"),
            Field("url", "Verification address", "url", max_length=300),
            ORDER,
        ),
        "title",
        "issuer",
    ),
}
KINDS = {name: replace(kind, fields=bilingual(kind.fields)) for name, kind in KINDS.items()}
SLUG = Field("slug", "Address", "slug", required=True, max_length=64, help="/projects/… Cannot be changed.")


def _kind(name: str) -> Kind:
    if name not in KINDS:
        raise HTTPException(status_code=404)
    return KINDS[name]


def _item(db: Session, kind: Kind, ident: str):
    if kind.model is models.Project:
        key = ident if len(ident) <= 64 else None
    else:
        key = int(ident) if ident.isascii() and ident.isdigit() and len(ident) <= 9 else None
    item = db.get(kind.model, key) if key is not None else None
    if item is None:
        raise HTTPException(status_code=404)
    return item


def _identity(item) -> str:
    return item.slug if isinstance(item, models.Project) else str(item.id)


def _form_page(request: Request, session, *, title, fields, values, errors=None, **extra):
    return render(
        request,
        "admin/form.html",
        {
            "csrf_token": session.csrf_token,
            "title": title,
            "fields": fields,
            "values": values,
            "errors": errors or {},
            "saved": request.query_params.get("saved") == "1",
            **extra,
        },
        422 if errors else 200,
    )


# --- single-value texts


def _slot_fields(db: Session, group: str) -> tuple[str, tuple[Field, ...]]:
    if group == "text":
        return "Profile and site text", bilingual(slots.PROFILE)
    return "Search and link previews", bilingual(slots.seo_fields(content.get_projects(db)))


def _slot_page(request: Request, db: Session, session, group: str):
    title, fields = _slot_fields(db, group)
    return _form_page(request, session, title=title, fields=fields, values=content.get_slots(db))


def _save_slots(request: Request, db: Session, session, form: dict, group: str):
    title, fields = _slot_fields(db, group)
    # A field the request did not send is left alone; only an empty one is removed.
    sent = tuple(f for f in fields if f.name in form)
    values, errors = validate(sent, form)
    if errors:
        return _form_page(request, session, title=title, fields=fields, values=form, errors=errors)
    for key, value in values.items():
        row = db.get(models.ContentSlot, key)
        if not value:
            if row is not None:
                db.delete(row)
        elif row is None:
            db.add(models.ContentSlot(key=key, value=value))
        else:
            row.value = value
    db.commit()
    return RedirectResponse(f"/admin/{group}?saved=1", status_code=303)


@protected.get("/admin/text")
def text_form(request: Request, db: Db, session: Current):
    return _slot_page(request, db, session, "text")


@protected.post("/admin/text")
def text_save(request: Request, db: Db, session: Current, form: Form):
    return _save_slots(request, db, session, form, "text")


@protected.get("/admin/seo")
def seo_form(request: Request, db: Db, session: Current):
    return _slot_page(request, db, session, "seo")


@protected.post("/admin/seo")
def seo_save(request: Request, db: Db, session: Current, form: Form):
    return _save_slots(request, db, session, form, "seo")


# --- lists


@protected.get("/admin/{name}")
def item_list(request: Request, db: Db, session: Current, name: str):
    kind = _kind(name)
    order = [kind.model.sort_order]
    order.append(kind.model.slug if kind.model is models.Project else kind.model.id)
    rows = list(db.scalars(select(kind.model).order_by(*order)))
    named = {
        s.category
        for s in rows
        if kind.model is models.Skill
        and content.german_category([r for r in rows if r.category == s.category])
    }
    items = [
        (
            _identity(item),
            getattr(item, kind.label),
            getattr(item, kind.detail),
            item.sort_order,
            ("complete" if item.category in named else "pending")
            if kind.model is models.Skill
            else translation.status(item),
        )
        for item in rows
    ]
    context = {"csrf_token": session.csrf_token, "name": name, "kind": kind, "items": items}
    return render(request, "admin/list.html", context)


def _fields_for(kind: Kind, new: bool) -> tuple[Field, ...]:
    return (SLUG, *kind.fields) if new and kind.model is models.Project else kind.fields


def _conflicts(db: Session, kind: Kind, values: dict, item) -> dict[str, str]:
    """Rules that involve several fields or other rows."""
    errors = {}
    if values.get("start_date") and values.get("end_date") and values["end_date"] < values["start_date"]:
        errors["end_date"] = "The end date is before the start date."
    if kind.model is models.Project and item is None and db.get(models.Project, values.get("slug", "")):
        errors["slug"] = "Another project has this address."
    if kind.model is models.Skill:
        german = values.get("category_de")
        if german and "category" in values:
            named = db.scalars(
                select(models.Skill.category_de).where(
                    models.Skill.category == values["category"],
                    models.Skill.category_de != "",
                    models.Skill.id != (item.id if item is not None else 0),
                )
            ).all()
            if any(other != german for other in named):
                errors["category_de"] = (
                    f"Skills in this category already use “{named[0]}” as the German name."
                )
        same = db.scalar(
            select(models.Skill).where(
                models.Skill.category == values.get("category"), models.Skill.name == values.get("name")
            )
        )
        if same is not None and same is not item:
            errors["name"] = "This category already has that skill."
    return errors


def _save_item(request: Request, db: Session, session, form: dict, name: str, ident: str | None):
    kind = _kind(name)
    item = None if ident is None else _item(db, kind, ident)
    fields = _fields_for(kind, item is None)
    # A German field the request did not send is left alone, so English edits can never clear German.
    values, errors = validate(tuple(f for f in fields if not f.lang or f.name in form), form)
    errors = errors or _conflicts(db, kind, values, item)
    if not errors:
        if item is None:
            item = kind.model(**values)
            db.add(item)
        else:
            for key, value in values.items():
                setattr(item, key, value)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            errors = {fields[0].name: "This could not be saved: it clashes with another entry."}
        else:
            return RedirectResponse(f"/admin/{name}/{_identity(item)}?saved=1", status_code=303)
    return _form_page(
        request,
        session,
        title=f"{'New' if ident is None else 'Edit'} {kind.singular}",
        fields=fields,
        values=form,
        errors=errors,
        back=f"/admin/{name}",
    )


@protected.get("/admin/{name}/new")
def new_form(request: Request, session: Current, name: str):
    kind = _kind(name)
    title = f"New {kind.singular}"
    fields = _fields_for(kind, True)
    return _form_page(request, session, title=title, fields=fields, values={}, back=f"/admin/{name}")


@protected.post("/admin/{name}/new")
def new_save(request: Request, db: Db, session: Current, form: Form, name: str):
    return _save_item(request, db, session, form, name, None)


@protected.get("/admin/{name}/{ident}")
def edit_form(request: Request, db: Db, session: Current, name: str, ident: str):
    kind = _kind(name)
    item = _item(db, kind, ident)
    values = {f.name: getattr(item, f.name) for f in kind.fields}
    return _form_page(
        request,
        session,
        title=f"Edit {kind.singular}",
        fields=kind.fields,
        values=values,
        back=f"/admin/{name}",
        delete_path=f"/admin/{name}/{ident}/delete",
    )


@protected.post("/admin/{name}/{ident}")
def edit_save(request: Request, db: Db, session: Current, form: Form, name: str, ident: str):
    return _save_item(request, db, session, form, name, ident)


@protected.get("/admin/{name}/{ident}/delete")
def delete_form(request: Request, db: Db, session: Current, name: str, ident: str):
    kind = _kind(name)
    item = _item(db, kind, ident)
    context = {
        "csrf_token": session.csrf_token,
        "label": getattr(item, kind.label),
        "action": f"/admin/{name}/{ident}/delete",
        "back": f"/admin/{name}/{ident}",
    }
    return render(request, "admin/delete.html", context)


@protected.post("/admin/{name}/{ident}/delete")
def delete_item(db: Db, session: Current, name: str, ident: str):
    kind = _kind(name)
    item = _item(db, kind, ident)
    if kind.model is models.Project:
        stems = [f"seo_project_{item.slug}_title", f"seo_project_{item.slug}_description"]
        keys = stems + [f"{stem}_de" for stem in stems]
        db.execute(delete(models.ContentSlot).where(models.ContentSlot.key.in_(keys)))
    db.delete(item)
    db.commit()
    return RedirectResponse(f"/admin/{name}", status_code=303)
