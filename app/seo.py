"""Page titles, descriptions and link-preview data.

Every value can be overridden by a content slot (`seo_<page>_title`, `seo_<page>_description`,
`seo_image`), so the admin panel can manage it later. A project's page is `project_<slug>`, with the slug
exactly as stored. Defaults are built from existing content.
"""

from dataclasses import dataclass

DEFAULT_IMAGE = "/static/og-image.png"  # 1200 x 630


@dataclass(frozen=True)
class Meta:
    title: str
    description: str
    url: str
    image: str
    image_alt: str
    site_name: str
    lang: str = "en"
    locale: str = "en_US"
    noindex: bool = False
    alternates: tuple[tuple[str, str], ...] = ()  # (hreflang, address): both languages, only when both exist


def build_meta(
    slots: dict[str, str],
    *,
    site_url: str,
    path: str,
    page: str,
    title: str,
    description: str,
    name: str,
    role: str,
    lang: str = "en",
    alternates: dict[str, str] | None = None,
    noindex: bool = False,
) -> Meta:
    def chosen(key: str, default: str) -> str:
        return slots.get(key, "").strip() or default

    image = slots.get("seo_image", "").strip()
    if not image.startswith(("/static/", "/media/")):  # only files this site serves itself
        image = DEFAULT_IMAGE
    return Meta(
        title=chosen(f"seo_{page}_title", title),
        description=" ".join(chosen(f"seo_{page}_description", description).split()),
        url=site_url + path,
        image=site_url + image,
        image_alt=f"{name}, {role}" if role else name,
        site_name=name,
        lang=lang,
        locale="de_DE" if lang == "de" else "en_US",
        noindex=noindex,
        alternates=tuple((alternates or {}).items()),
    )
