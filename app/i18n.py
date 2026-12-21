"""Languages and all interface text of the public site (docs/decisions/0009-bilingual-site.md).

English is the default and lives at the original addresses; German lives under /de with the same paths.
The language comes from the address only: no cookie, no browser-language detection.
Content written by the owner is stored in the database (see app/services/translation.py); this file holds
the fixed text around it: navigation, headings, buttons, labels, error pages and default page titles.
"""

from datetime import date

LANGS = ("en", "de")
DEFAULT_LANG = "en"
GERMAN_PREFIX = "/de"


def lang_of(path: str) -> str:
    return "de" if path == GERMAN_PREFIX or path.startswith(GERMAN_PREFIX + "/") else DEFAULT_LANG


def without_prefix(path: str) -> str:
    """'/de/about' -> '/about', '/de' -> '/'."""
    return (path[len(GERMAN_PREFIX) :] or "/") if lang_of(path) == "de" else path


def with_prefix(path: str, lang: str) -> str:
    """The address of an English path in the given language: ('/about', 'de') -> '/de/about'."""
    if lang == DEFAULT_LANG:
        return path
    return GERMAN_PREFIX if path == "/" else GERMAN_PREFIX + path


MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "de": ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
}


def month_year(value: date, lang: str) -> str:
    return f"{MONTHS[lang][value.month - 1]} {value.year}"


# key: (English, German). Placeholders in {braces} must match in both.
STRINGS: dict[str, tuple[str, str]] = {
    "skip": ("Skip to content", "Zum Inhalt springen"),
    "nav.main": ("Main", "Hauptnavigation"),
    "nav.about": ("About", "Über mich"),
    "nav.projects": ("Projects", "Projekte"),
    "nav.contact": ("Contact", "Kontakt"),
    "nav.language": ("Language", "Sprache"),
    "footer.rights": ("© {year} {name}. All rights reserved.", "© {year} {name}. Alle Rechte vorbehalten."),
    "footer.imprint": ("Legal notice", "Impressum"),
    "footer.privacy": ("Privacy policy", "Datenschutz"),
    "home.portrait": ("Portrait of {name}", "Porträt von {name}"),
    "home.view_projects": ("View my projects", "Meine Projekte ansehen"),
    "home.about_me": ("About me", "Über mich"),
    "home.projects": ("Projects", "Projekte"),
    "about.title": ("About", "Über mich"),
    "about.biography": ("Biography", "Biografie"),
    "about.skills": ("Skills", "Kenntnisse"),
    "about.experience": ("Experience", "Berufserfahrung"),
    "about.education": ("Education", "Ausbildung"),
    "about.certifications": ("Certifications", "Zertifikate"),
    "about.verify": ("Verify", "Prüfen"),
    "present": ("present", "heute"),
    "projects.title": ("Projects", "Projekte"),
    "projects.none": ("No projects to show yet.", "Noch keine Projekte vorhanden."),
    "projects.stack_label": ("Technology stack", "Technologien"),
    "project.all": ("All projects", "Alle Projekte"),
    "project.stack": ("Stack:", "Technologien:"),
    "project.video": ("Watch project walkthrough", "Projektvorstellung ansehen"),
    "project.github": ("Source on GitHub", "Quellcode auf GitHub"),
    "project.case_study": ("Read the case study", "Fallstudie lesen"),
    "project.visit": ("Visit {title}", "{title} besuchen"),
    "contact.title": ("Contact", "Kontakt"),
    "contact.get_in_touch": ("Get in touch", "Kontakt aufnehmen"),
    "contact.email": ("Email", "E-Mail"),
    "contact.linkedin": ("LinkedIn", "LinkedIn"),
    "contact.github": ("GitHub", "GitHub"),
    "section.problem": ("Problem", "Problem"),
    "section.architecture": ("Architecture", "Architektur"),
    "section.decisions": ("Technical decisions", "Technische Entscheidungen"),
    "section.challenges": ("Challenges", "Herausforderungen"),
    "section.trade_offs": ("Trade-offs", "Abwägungen"),
    "section.testing": ("Testing", "Tests"),
    "section.lessons": ("Lessons learned", "Gewonnene Erkenntnisse"),
    "error.home": ("Go to the home page", "Zur Startseite"),
    "error.404.title": ("Page not found", "Seite nicht gefunden"),
    "error.404.message": ("There is nothing at this address.", "Unter dieser Adresse gibt es nichts."),
    "error.413.title": ("Too large", "Zu groß"),
    "error.413.message": (
        "What you sent is too large. Go back and choose a smaller file.",
        "Das Gesendete ist zu groß. Gehen Sie zurück und wählen Sie eine kleinere Datei.",
    ),
    "error.503.title": ("Temporarily unavailable", "Vorübergehend nicht verfügbar"),
    "error.503.message": (
        "The site cannot load its content right now. Please try again shortly.",
        "Die Website kann ihre Inhalte gerade nicht laden. Bitte versuchen Sie es in Kürze erneut.",
    ),
    "error.500.title": ("Something went wrong", "Etwas ist schiefgelaufen"),
    "error.500.message": (
        "An unexpected error occurred. Please try again.",
        "Ein unerwarteter Fehler ist aufgetreten. Bitte versuchen Sie es erneut.",
    ),
    "error.other.title": ("Request not possible", "Anfrage nicht möglich"),
    "error.other.message": ("This request cannot be handled.", "Diese Anfrage kann nicht bearbeitet werden."),
    # Default page titles and descriptions, used when the owner has not written their own.
    "seo.home.projects_and_cases": (
        "{name_role}: projects and engineering case studies.",
        "{name_role}: Projekte und technische Fallstudien.",
    ),
    "seo.home.projects": ("{name_role}: projects.", "{name_role}: Projekte."),
    "seo.home.plain": ("{name_role}.", "{name_role}."),
    "seo.about.title": ("About | {name}", "Über mich | {name}"),
    "seo.about.parts": ("About {name_role}: {parts}.", "Über {name_role}: {parts}."),
    "seo.about.plain": ("About {name_role}.", "Über {name_role}."),
    "seo.about.skills": ("skills", "Kenntnisse"),
    "seo.about.experience": ("experience", "Berufserfahrung"),
    "seo.about.education": ("education", "Ausbildung"),
    "seo.about.certifications": ("certifications", "Zertifikate"),
    "seo.about.and": (" and ", " und "),
    "seo.projects.title": ("Projects | {name}", "Projekte | {name}"),
    "seo.projects.cases": (
        "Projects by {name}, with engineering case studies.",
        "Projekte von {name}, mit technischen Fallstudien.",
    ),
    "seo.projects.plain": ("Projects by {name}.", "Projekte von {name}."),
    "seo.contact.title": ("Contact | {name}", "Kontakt | {name}"),
    "seo.contact.description": ("How to contact {name_role}.", "So erreichen Sie {name_role}."),
}
_INDEX = {"en": 0, "de": 1}


def t(lang: str, key: str, **values) -> str:
    text = STRINGS[key][_INDEX[lang]]
    return text.format(**values) if values else text
