"""Fiscal Fantasma mascot: an original inline SVG (no Streamlit import).
MODULE: mascot
PURPOSE: A friendly ghost with a yellow construction hard hat, a reflective vest and an inspection
         clipboard. Drawn from scratch with basic shapes; every color comes from the Palette
         (Req 33.1). It does not use or imitate any logo or third-party character.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import html

from app.theme import PALETTE

MASCOT_TITLE = "Fiscal Fantasma"


def mascot_svg(size: int = 56, title: str = MASCOT_TITLE) -> str:
    """Inline SVG markup of the mascot, `size` px square, with an accessible title."""
    p = PALETTE
    label = html.escape(title, quote=True)
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64' width='{int(size)}' "
        f"height='{int(size)}' role='img' aria-label='{label}' class='ff-mascot'>"
        f"<title>{label}</title>"
        # body: rounded head, straight sides, wavy hem
        f"<path d='M12 56 V28 C12 15 21 8 32 8 C43 8 52 15 52 28 V56 L46 51 L40 56 L34 51 L28 56 "
        f"L22 51 Z' fill='{p['text']}' stroke='{p['glow']}' stroke-width='1.5' stroke-linejoin='round'/>"
        # reflective vest: two straps over the chest with silver stripes
        f"<path d='M16 36 L26 36 L28 52 L16 49 Z' fill='{p['alive']}'/>"
        f"<path d='M48 36 L38 36 L36 52 L48 49 Z' fill='{p['alive']}'/>"
        f"<rect x='16' y='41' width='11' height='2.4' fill='{p['series_bac']}'/>"
        f"<rect x='37' y='41' width='11' height='2.4' fill='{p['series_bac']}'/>"
        # hard hat: dome, brim and center ridge
        f"<path d='M15 22 C15 10 24 4 32 4 C40 4 49 10 49 22 Z' fill='{p['hardhat']}' "
        f"stroke='{p['background']}' stroke-width='1.2' stroke-linejoin='round'/>"
        f"<rect x='12' y='21' width='40' height='4' rx='2' fill='{p['hardhat']}' "
        f"stroke='{p['background']}' stroke-width='1.2'/>"
        f"<rect x='29.5' y='5' width='5' height='16' fill='{p['hardhat']}' stroke='{p['background']}' "
        f"stroke-width='1'/>"
        # face
        f"<ellipse cx='26' cy='32' rx='2.4' ry='3' fill='{p['background']}'/>"
        f"<ellipse cx='38' cy='32' rx='2.4' ry='3' fill='{p['background']}'/>"
        f"<path d='M27 38 Q32 42 37 38' fill='none' stroke='{p['background']}' stroke-width='1.8' "
        f"stroke-linecap='round'/>"
        # inspection clipboard held at the right
        f"<rect x='42' y='36' width='16' height='21' rx='2' fill='{p['accent']}' "
        f"stroke='{p['background']}' stroke-width='1.2'/>"
        f"<rect x='44.5' y='39' width='11' height='15' fill='{p['text']}'/>"
        f"<rect x='46' y='34.5' width='8' height='4' rx='1' fill='{p['series_bac']}' "
        f"stroke='{p['background']}' stroke-width='1'/>"
        f"<path d='M46 43 H54 M46 46.5 H54 M46 50 H51' stroke='{p['background']}' stroke-width='1.2' "
        f"stroke-linecap='round'/>"
        "</svg>")
