"""The catalogue of interface text and the rules that every translatable text can be edited."""

import re
from datetime import date
from pathlib import Path
from string import Formatter

import pytest

from app import errors, i18n
from app.routers.admin_content import KINDS
from app.services import content, slots, translation
from app.services.forms import bilingual

APP = Path(__file__).resolve().parent.parent / "app"


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


@pytest.mark.parametrize("key", sorted(i18n.STRINGS))
def test_every_text_exists_in_both_languages_with_the_same_placeholders(key):
    english, german = i18n.STRINGS[key]
    assert english.strip() and german.strip()
    assert placeholders(english) == placeholders(german)


def test_every_key_a_template_or_the_code_uses_exists():
    used = set()
    for path in [*APP.glob("templates/**/*.html"), *APP.glob("**/*.py")]:
        text = path.read_text(encoding="utf-8")
        used |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_.]+)["']""", text))
        used |= set(re.findall(r"""i18n\.t\(\s*\w+,\s*["']([a-z0-9_.]+)["']""", text))
    used.discard("section.")  # the template builds "section." + the field name
    used |= {f"section.{field}" for field, _ in content.CASE_STUDY_SECTIONS}
    used |= {f"seo.about.{name}" for name in ("skills", "experience", "education", "certifications")}
    for status in (*errors.KNOWN, "other"):
        used |= {f"error.{status}.title", f"error.{status}.message"}
    assert used and used <= set(i18n.STRINGS), sorted(used - set(i18n.STRINGS))


def test_addresses_map_between_the_languages():
    assert i18n.lang_of("/") == "en" and i18n.lang_of("/de") == "de" and i18n.lang_of("/de/about") == "de"
    assert i18n.lang_of("/debug") == "en" and i18n.lang_of("/projects/de") == "en"
    assert i18n.without_prefix("/de") == "/" and i18n.without_prefix("/de/projects/x") == "/projects/x"
    assert i18n.without_prefix("/about") == "/about"
    assert i18n.with_prefix("/", "de") == "/de" and i18n.with_prefix("/about", "de") == "/de/about"
    assert i18n.with_prefix("/about", "en") == "/about"


def test_months_are_named_in_each_language():
    assert i18n.month_year(date(2020, 3, 1), "en") == "Mar 2020"
    assert i18n.month_year(date(2020, 3, 1), "de") == "Mär 2020"
    assert len(i18n.MONTHS["en"]) == len(i18n.MONTHS["de"]) == 12


def test_every_translatable_text_has_an_input_for_both_languages_in_the_panel():
    for model, texts in translation.ENTITIES.items():
        kind = next(k for k in KINDS.values() if k.model is model)
        names = {f.name for f in kind.fields}
        for text in texts:
            assert text.en in names and text.de in names, (model.__name__, text)
    names = {f.name for f in bilingual(slots.PROFILE)}
    for key in translation.SLOT_TEXTS:
        assert key in names and f"{key}_de" in names, key


def test_german_columns_exist_only_where_the_panel_offers_them():
    from sqlalchemy import inspect

    from app import models

    for model in (models.Project, models.Experience, models.Education, models.Certification, models.Skill):
        columns = {c.key for c in inspect(model).mapper.column_attrs if c.key.endswith("_de")}
        assert columns == {t.de for t in translation.ENTITIES[model]}, model.__name__
