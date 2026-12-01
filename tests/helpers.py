"""Shared test helpers for the Streamlit pages (AppTest)."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
APP = Path(__file__).resolve().parents[1] / "app"
HOME = str(APP / "pages" / "0_Dashboard.py")      # the Dashboard (Home.py is the Welcome page)
WELCOME = str(APP / "Home.py")
PROFILE = {"name": "Tester", "role": "project_manager"}
def home_app(timeout: int = 60, *, lang: str = "en", profile: bool = True) -> AppTest:
    """The Dashboard with a session profile already chosen (the profile card is tested separately)."""
    at = AppTest.from_file(HOME, default_timeout=timeout)
    at.session_state["lang"] = lang
    if profile:
        at.session_state["profile"] = dict(PROFILE)
    return at
