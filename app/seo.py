"""Page titles, descriptions and link-preview data.

Every value can be overridden by a content slot (`seo_<page>_title`, `seo_<page>_description`,
`seo_image`), so the admin panel can manage it later. Defaults are built from existing content.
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


def slot_key(page: str) -> str:
    return page.replace("-", "_")


def build_meta(
    slots: dict[str, str], *, site_url: str, path: str, page: str, title: str, description: str
) -> Meta:
    def chosen(key: str, default: str) -> str:
        return slots.get(key, "").strip() or default

    name = slots.get("name", "").strip() or "BackEndChris"
    role = slots.get("role", "").strip()
    image = slots.get("seo_image", "").strip()
    if not image.startswith("/static/"):  # only files this site serves itself
        image = DEFAULT_IMAGE
    key = slot_key(page)
    return Meta(
        title=chosen(f"seo_{key}_title", title),
        description=" ".join(chosen(f"seo_{key}_description", description).split()),
        url=site_url + path,
        image=site_url + image,
        image_alt=f"{name}, {role}" if role else name,
        site_name=name,
    )
