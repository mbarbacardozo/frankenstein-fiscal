"""Session helper for Streamlit pages.

`current_store()` returns the private Data_Store of the visitor's session.
If that store was lost (idle TTL, LRU eviction, server restart), a new empty
store is returned and `session_expired()` reports True so pages can show the
friendly "session expired, load the demo portfolio or upload again" message.
"""
from __future__ import annotations

import uuid

import streamlit as st

from src.db import SessionStore, get_store

SESSION_ID_KEY = "session_id"
SESSION_EXPIRED_KEY = "session_expired"


def current_store() -> SessionStore:
    """Return this session's store, creating the session id on first use.

    The first access of a brand-new session is not an expiry. A new store for
    an id that already existed in `st.session_state` means the old one was lost.
    """
    state = st.session_state
    had_session = SESSION_ID_KEY in state
    if not had_session:
        state[SESSION_ID_KEY] = str(uuid.uuid4())
        state[SESSION_EXPIRED_KEY] = False
    store, created_new = get_store(state[SESSION_ID_KEY])
    if created_new and had_session:
        state[SESSION_EXPIRED_KEY] = True
    return store


def session_expired() -> bool:
    """True when the store was lost and replaced by an empty one."""
    return bool(st.session_state.get(SESSION_EXPIRED_KEY, False))


def clear_session_expired() -> None:
    """Dismiss the flag, e.g. after the user loads the demo or uploads files."""
    st.session_state[SESSION_EXPIRED_KEY] = False
