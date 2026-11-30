"""Session_Profile rules: display name, role, initials. No storage, no Streamlit.
MODULE: profile
PURPOSE: Pure rules for the profile a visitor picks in a Session (Req 29): name
         validation, the three roles, the Guest default, initials for the avatar
         and the `reported_by` pair copied into reports. The profile lives only
         in the Session state; nothing here reads or writes a file.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import unicodedata
from dataclasses import dataclass
from typing import Any, Mapping, Optional
ROLES: tuple[str, ...] = ("project_manager", "field_inspector", "cost_controller")
MAX_NAME_LENGTH = 30
GUEST_NAME = "Guest"
FIELD_NAME = "name"
FIELD_ROLE = "role"
@dataclass(frozen=True)
class Profile:
    name: str
    role: Optional[str]            # one of ROLES; None only for Guest
GUEST = Profile(GUEST_NAME, None)
def clean_name(raw: Any) -> str:
    """Trim, drop control characters and collapse runs of spaces."""
    text = "" if raw is None else str(raw)
    text = "".join(ch if not unicodedata.category(ch).startswith("C") else " " for ch in text)
    return " ".join(text.split())
def validate_profile(name: Any, role: Any) -> tuple[Optional[Profile], list[str]]:
    """(profile, []) when valid, otherwise (None, fields to correct) with "name" and/or "role"."""
    cleaned = clean_name(name)
    fields: list[str] = []
    if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
        fields.append(FIELD_NAME)
    if role not in ROLES:
        fields.append(FIELD_ROLE)
    if fields:
        return None, fields
    return Profile(cleaned, role), []
def initials(name: Any) -> str:
    """First letter of up to the first two words, upper case. "G" when nothing usable is left."""
    letters: list[str] = []
    for word in clean_name(name).split(" "):
        first = next((ch for ch in word if ch.isalnum()), None)
        if first:
            letters.append(first.upper()[:1])
        if len(letters) == 2:
            break
    return "".join(letters) or "G"
def reported_by(profile: Optional[Profile]) -> tuple[str, Optional[str]]:
    """(name, role) to store in a report. No profile means Guest."""
    use = profile or GUEST
    return use.name, use.role
def to_state(profile: Profile) -> dict[str, Optional[str]]:
    """Plain dict kept in the Session state."""
    return {"name": profile.name, "role": profile.role}
def from_state(value: Any) -> Optional[Profile]:
    """Profile from a Session-state value; anything malformed is None (never raises)."""
    if not isinstance(value, Mapping):
        return None
    name = clean_name(value.get("name"))
    role = value.get("role")
    if not name or len(name) > MAX_NAME_LENGTH:
        return None
    if role is not None and role not in ROLES:
        return None
    if role is None and name != GUEST_NAME:
        return None                      # only Guest may have no role
    return Profile(name, role)
