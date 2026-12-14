"""Every single-value text on the public site: the one list of content slot keys."""

from app.services.forms import Field

# Required ones are enforced by the release check, not by the form: a half-filled site can be saved.
PROFILE = (
    Field("name", "Display name", help="Shown in the header and footer. Needed for release."),
    Field("role", "Role label", help="For example: Backend developer. Needed for release."),
    Field("headline", "Headline", help="The large text on the home page. Needed for release."),
    Field("intro", "Introduction", "text", max_length=2000, help="Home page. Blank line between paragraphs."),
    Field("bio", "Biography", "text", max_length=10_000, help="About page. Blank line between paragraphs."),
    Field("projects_intro", "Projects introduction", max_length=300),
    Field("contact_email", "Contact email", "email", max_length=254, help="Needed for release."),
    Field("linkedin_url", "LinkedIn address", "url", max_length=300),
    Field("github_url", "GitHub profile address", "url", max_length=300),
)
REQUIRED = ("name", "role", "headline", "intro", "bio", "contact_email")
# Set by the image upload (milestone L3), not typed.
IMAGE_KEYS = ("photo", "seo_image")
SEO_PAGES = (("home", "Home"), ("about", "About"), ("projects", "Projects"), ("contact", "Contact"))


def seo_fields(projects) -> tuple[Field, ...]:
    """Optional overrides of page titles and descriptions; empty means built from the content."""
    pages = list(SEO_PAGES) + [(f"project_{p.slug}", p.title) for p in projects]
    fields = []
    for page, label in pages:
        fields.append(Field(f"seo_{page}_title", f"{label}: page title", max_length=200))
        fields.append(Field(f"seo_{page}_description", f"{label}: description", max_length=300))
    return tuple(fields)


def used_keys(projects) -> set[str]:
    """Keys some page reads. Anything else in the table is left over and never shown."""
    return {f.name for f in PROFILE + seo_fields(projects)} | set(IMAGE_KEYS)
