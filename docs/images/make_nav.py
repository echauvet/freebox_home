"""Draw the shortcut buttons at the top of README.md and README.en.md.

Usage: python make_nav.py <output dir>

Each button links to an essential section of the README: nav-<key>.fr.svg for
README.md (French), nav-<key>.svg for README.en.md (English).
"""  # noqa: INP001 - a standalone script, not a package

from __future__ import annotations

from pathlib import Path
import sys
from xml.sax.saxutils import escape

WIDTH, HEIGHT = 240, 64
FONT = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
BLUE = "#0969da"
STROKE = 'fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"'

THIN = STROKE.replace('stroke-width="2.2"', 'stroke-width="1.8"')

# Icons drawn in white on the blue disc, centred on (0, 0), about 22 px wide.
ICONS = {
    "boxes": (
        f'<rect x="-11" y="-6" width="22" height="12" rx="2.5" {STROKE}/>'
        '<circle cx="-5" cy="0" r="1.8" fill="#ffffff"/>'
        f'<path d="M2 0h5" {STROKE}/>'
    ),
    "install": (
        f'<path d="M0 -11v13M-5.5 -3.5 0 2l5.5 -5.5" {STROKE}/>'
        f'<path d="M-10 4v5h20v-5" {STROKE}/>'
    ),
    "configuration": (
        f'<circle cx="-5" cy="0" r="5" {STROKE}/>'
        f'<path d="M0 0h11M7 0v4M10.5 0v3" {STROKE}/>'
    ),
    "entities": (
        f'<rect x="-10" y="-10" width="8.5" height="8.5" rx="2" {STROKE}/>'
        f'<rect x="1.5" y="-10" width="8.5" height="8.5" rx="2" {STROKE}/>'
        f'<rect x="-10" y="1.5" width="8.5" height="8.5" rx="2" {STROKE}/>'
        f'<rect x="1.5" y="1.5" width="8.5" height="8.5" rx="2" {STROKE}/>'
    ),
    "faq": (
        f'<path d="M-11 -9h22v14h-12l-6 5v-5h-4z" {STROKE}/>'
        f'<path d="M-2.6 -4.6a2.7 2.7 0 1 1 3.8 2.5c-.9 .5 -1.2 1 -1.2 2" {THIN}/>'
        '<circle cx="0" cy="2.6" r="1.1" fill="#ffffff"/>'
    ),
    "troubleshooting": (
        f'<path d="M0 -11 11 9h-22z" {STROKE}/>'
        f'<path d="M0 -3v5" {STROKE}/>'
        '<circle cx="0" cy="5.8" r="1.3" fill="#ffffff"/>'
    ),
}

# key: (French title, French subtitle, English title, English subtitle)
BUTTONS = {
    "boxes": (
        "Box compatibles",
        "Quelle Freebox ?",
        "Supported boxes",
        "Which Freebox?",
    ),
    "install": (
        "Installation",
        "Avec HACS ou à la main",
        "Installation",
        "With HACS or by hand",
    ),
    "configuration": (
        "Configuration",
        "Autoriser Home Assistant",
        "Configuration",
        "Authorize Home Assistant",
    ),
    "entities": ("Entités", "Ce que vous obtenez", "Entities", "What you get"),
    "faq": (
        "Comment faire ?",
        "Les questions fréquentes",
        "How do I…?",
        "Frequent questions",
    ),
    "troubleshooting": (
        "Dépannage",
        "Un souci ? Les solutions",
        "Troubleshooting",
        "Problems and fixes",
    ),
}


def button(key: str, title: str, subtitle: str, lang: str) -> str:
    """Return the SVG of one shortcut button."""
    label = escape(f"{title} : {subtitle}" if lang == "fr" else f"{title}: {subtitle}")
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" xml:lang="{lang}" width="{WIDTH}"'
            f' height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img"'
            f' aria-label="{label}">',
            f"<title>{label}</title>",
            f'<rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="12"'
            ' fill="#ffffff" stroke="#8c959f" stroke-width="2"/>',
            f'<circle cx="34" cy="32" r="20" fill="{BLUE}"/>',
            f'<g transform="translate(34,32)">{ICONS[key]}</g>',
            f'<text x="66" y="29" font-family="{FONT}" font-size="17"'
            f' font-weight="700" fill="#24292f">{escape(title)}</text>',
            f'<text x="66" y="47" font-family="{FONT}" font-size="12"'
            f' fill="#57606a">{escape(subtitle)}</text>',
            "</svg>",
            "",
        ]
    )


def main() -> None:
    """Write every button, in French and in English."""
    out = Path(sys.argv[1])
    for key, (fr_title, fr_sub, en_title, en_sub) in BUTTONS.items():
        (out / f"nav-{key}.fr.svg").write_text(
            button(key, fr_title, fr_sub, "fr"), encoding="utf-8"
        )
        (out / f"nav-{key}.svg").write_text(
            button(key, en_title, en_sub, "en"), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
