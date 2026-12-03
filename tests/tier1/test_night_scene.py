"""Night scene: gradient sky on every page, the full scene on Welcome only, readable and never covering content."""
import re
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import mascot, theme
from src import db
from tests.helpers import APP, HOME, WELCOME
P = theme.PALETTE
def _blend(fg: str, alpha: float, bg: str) -> str:
    """Hex color of `fg` at `alpha` over `bg` (sRGB channel mix, as the browser composites it)."""
    out = [round(alpha * int(fg[i:i + 2], 16) + (1 - alpha) * int(bg[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{v:02X}" for v in out)
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def test_every_page_has_the_gradient_sky_not_a_flat_background():
    css = theme.css()
    assert all(P[k] in css for k in ("sky_top", "sky_mid", "sky_bottom"))
    assert "linear-gradient(180deg" in css and "fixed" in css
    assert "background: transparent !important" in css                 # the app shell no longer paints a flat color
    assert css.count("body::before") == 1 and "body::after" not in css and "html::before" not in css
def test_regular_pages_have_sparse_subtle_stars():
    count, alpha = theme.STARS_QUIET
    css = theme.css()
    assert count <= 30 and alpha <= 0.5
    assert css.count("radial-gradient(circle at") == count
def test_welcome_scene_has_moon_hill_rig_pumpjack_fog_and_twinkling_stars():
    css = theme.welcome_scene_css()
    svg = theme.scene_svg()
    assert "ff-twinkle" in css and "body::after" in css and "data:image/svg+xml" in css
    assert css.count("radial-gradient(circle at") == 2 * theme.STARS_WELCOME[0]
    for part in ("id='halo'", "id='fog'", f"fill='{P['moon']}'", f"fill='{P['hill']}'"):
        assert part in svg
    assert "rect x='752' y='504'" in svg and "translate(-100 0)" in svg           # rig crown block, pumpjack group
def test_scene_uses_only_palette_colors_and_no_external_images():
    allowed = {v.upper() for v in P.values()}
    text = theme.scene_svg() + theme.welcome_scene_css() + theme.css()
    from urllib.parse import unquote
    for color in re.findall(r"#[0-9A-Fa-f]{6}\b", unquote(text)):
        assert color.upper() in allowed, color
    assert "http://" not in theme.scene_svg().replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in theme.scene_svg() and "<image" not in theme.scene_svg()
    assert not re.search(r"url\((?!\"?data:)", theme.welcome_scene_css() + theme.css())
def test_motion_stops_under_prefers_reduced_motion():
    css = theme.welcome_scene_css()
    block = css.split("prefers-reduced-motion: reduce")[1]
    assert "animation: none" in block
def test_the_scene_sits_behind_the_content_and_the_mascot():
    welcome = theme.welcome_scene_css()
    for selector in ("body::before", "html::before", "body::after"):
        rule = re.search(re.escape(selector) + r" \{[^}]*\}", theme.css() + welcome).group(0)
        assert "position: fixed" in rule and "z-index: -1" in rule and "pointer-events: none" in rule
    assert f"z-index: 1000" in mascot.floating_css()
def test_text_stays_readable_on_the_sky_the_moon_and_the_fog():
    for sky in ("sky_top", "sky_mid", "sky_bottom"):
        for text in ("text", "muted"):
            assert theme.contrast_ratio(P[text], P[sky]) >= 4.5, (text, sky)
    moon = _blend(P["moon"], theme.MOON_ALPHA, P["sky_mid"])
    halo = _blend(P["moon"], theme.MOON_GLOW_ALPHA, P["sky_mid"])
    fog = _blend(P["fog"], theme.FOG_ALPHA, P["sky_bottom"])
    for surface in (moon, halo, fog):
        assert theme.contrast_ratio(P["text"], surface) >= 4.5, surface
def test_night_colors_are_dark():
    for key in ("sky_top", "sky_mid", "sky_bottom", "hill"):
        assert max(int(P[key][i:i + 2], 16) for i in (1, 3, 5)) < 100
    r, g, b = (int(P["sky_top"][i:i + 2], 16) for i in (1, 3, 5))
    assert b > g and r > g                                              # purple at the top
    assert int(P["sky_bottom"][5:7], 16) > int(P["sky_bottom"][1:3], 16)  # midnight blue at the bottom
def _styles(path: str) -> str:
    at = AppTest.from_file(path, default_timeout=60)
    at.session_state["profile"] = {"name": "T", "role": "project_manager"}
    at.run()
    assert not at.exception
    return " ".join(m.value for m in at.markdown if m.value.lstrip().startswith("<style"))
def test_only_the_welcome_page_draws_the_scene():
    assert "body::after" in _styles(WELCOME)
    assert "body::after" not in _styles(HOME)
    assert "body::before" in _styles(HOME)
def test_top_bar_wrapper_no_longer_paints_a_flat_strip():
    css = theme.css()
    rule = re.search(r'\[data-testid="stElementContainer"\]:has\(\.ff-topbar\) \{[^}]*\}', css).group(0)
    assert "background: transparent" in rule
