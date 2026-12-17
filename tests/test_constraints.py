"""Each database constraint is violated once. These run against the migrated schema, so they test the
migration itself, not just the model definitions."""

from datetime import date

import pytest
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models

DATES = {"start_date": date(2020, 1, 1)}


def slot(**kw):
    return models.ContentSlot(**{"key": "headline", "value": "Hello"} | kw)


def skill(**kw):
    return models.Skill(**{"name": "SQL", "category": "Data"} | kw)


def experience(**kw):
    return models.Experience(**{"title": "Dev", "org": "Org"} | DATES | kw)


def education(**kw):
    return models.Education(**{"title": "Course", "school": "School"} | DATES | kw)


def project(**kw):
    return models.Project(**{"slug": "demo", "title": "Demo", "summary": "Summary"} | kw)


def setting(**kw):
    return models.Setting(**{"key": "notify_email", "value": "x"} | kw)


def admin_user(**kw):
    values = {"id": 1, "email": "a@example.com", "password_hash": "x", "totp_salt": "x"}
    return models.AdminUser(**values | kw)


def certification(**kw):
    return models.Certification(**{"title": "Cert", "issuer": "Body"} | kw)


BAD_DATE = date(2019, 12, 31)
VIOLATIONS = {
    "ck_certification_title_not_blank": lambda: [certification(title=" ")],
    "ck_certification_issuer_not_blank": lambda: [certification(issuer="")],
    "ck_certification_url_https": lambda: [certification(url="http://example.com")],
    "ck_certification_sort_order_non_negative": lambda: [certification(sort_order=-1)],
    "ck_admin_user_single_account": lambda: [admin_user(id=2)],
    "ck_content_slot_key_format": lambda: [slot(key="Bad Key")],
    "ck_content_slot_value_not_blank": lambda: [slot(value=" \n\t")],
    "ck_skill_name_not_blank": lambda: [skill(name="   ")],
    "ck_skill_category_not_blank": lambda: [skill(category="")],
    "ck_skill_sort_order_non_negative": lambda: [skill(sort_order=-1)],
    "uq_skill_category_name": lambda: [skill(), skill()],
    "uq_skill_seed_key": lambda: [skill(seed_key="a"), skill(name="Other", seed_key="a")],
    "ck_experience_title_not_blank": lambda: [experience(title=" ")],
    "ck_experience_org_not_blank": lambda: [experience(org=" ")],
    "ck_experience_date_order": lambda: [experience(end_date=BAD_DATE)],
    "ck_experience_sort_order_non_negative": lambda: [experience(sort_order=-1)],
    "uq_experience_seed_key": lambda: [experience(seed_key="a"), experience(seed_key="a")],
    "ck_education_title_not_blank": lambda: [education(title=" ")],
    "ck_education_school_not_blank": lambda: [education(school=" ")],
    "ck_education_date_order": lambda: [education(end_date=BAD_DATE)],
    "ck_education_sort_order_non_negative": lambda: [education(sort_order=-1)],
    "uq_education_seed_key": lambda: [education(seed_key="a"), education(seed_key="a")],
    "ck_project_slug_format": lambda: [project(slug="Not A Slug")],
    "ck_project_title_not_blank": lambda: [project(title=" ")],
    "ck_project_summary_not_blank": lambda: [project(summary="")],
    "ck_project_github_url_https": lambda: [project(github_url="http://example.com")],
    "ck_project_docs_url_https": lambda: [project(docs_url="example.com")],
    "ck_project_video_url_youtube": lambda: [project(video_url="https://evil.example/watch?v=1")],
    "ck_project_external_url_https": lambda: [project(external_url="javascript:alert(1)")],
    "ck_project_demo_path_local": lambda: [project(demo_path="https://evil.example")],
    "ck_project_sort_order_non_negative": lambda: [project(sort_order=-1)],
    "ck_setting_key_format": lambda: [setting(key="Bad Key")],
}


def test_every_check_and_unique_constraint_has_a_violation_case():
    declared = {
        c.name
        for t in models.Base.metadata.sorted_tables
        for c in t.constraints
        if isinstance(c, CheckConstraint | UniqueConstraint)
    }
    assert declared == set(VIOLATIONS)


@pytest.mark.parametrize("constraint", sorted(VIOLATIONS))
def test_constraint_is_enforced(db, constraint):
    with Session(db) as session:
        session.add_all(VIOLATIONS[constraint]())
        with pytest.raises(IntegrityError) as error:
            session.commit()
    assert error.value.orig.diag.constraint_name == constraint


@pytest.mark.parametrize("demo_path", ["/projects/demo", "/projects/demo/demo/extra", "/demo"])
def test_demo_path_cannot_take_the_case_study_address(db, demo_path):
    with Session(db) as session:
        session.add(project(demo_path=demo_path))
        with pytest.raises(IntegrityError):
            session.commit()


def test_valid_rows_are_accepted(db):
    with Session(db) as session:
        session.add_all(
            [
                slot(),
                skill(),
                experience(end_date=date(2020, 1, 1)),
                education(),
                project(github_url="https://github.com/BackEndChris", demo_path="/projects/demo/demo"),
                setting(),
            ]
        )
        session.commit()
