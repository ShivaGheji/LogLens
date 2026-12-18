"""Shared LogLens branding assets and public links."""

from base64 import b64encode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
NASA_SOURCE = "https://ita.ee.lbl.gov/html/contrib/NASA-HTTP.html"
SOCIAL_PROFILES = (
    ("GitHub", "https://github.com/shivagheji", "github"),
    ("LinkedIn", "https://www.linkedin.com/in/shivagheji/", "linkedin"),
)


def icon(name: str) -> str:
    """Embed a decorative icon from the project's own SVG files."""
    data = (ASSETS / "icons" / f"{name}.svg").read_bytes()
    url = f"data:image/svg+xml;base64,{b64encode(data).decode('ascii')}"
    return (
        '<span class="loglens-icon" aria-hidden="true" '
        f'style="mask-image: url({url})"></span>'
    )


def social_links() -> str:
    """Render named profile links for the About page."""
    links = []
    for label, url, icon_name in SOCIAL_PROFILES:
        links.append(
            f'<a href="{url}" target="_blank" rel="noopener noreferrer">'
            f"{icon(icon_name)}{label}</a>"
        )
    return f'<div class="loglens-socials">{"".join(links)}</div>'
