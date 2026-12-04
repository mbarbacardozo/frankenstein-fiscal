"""Fiscal Fantasma chat UI: entry buttons and the chat dialog (no business logic).
MODULE: chat_ui
PURPOSE: Open a chat from the floating mascot and from the sidebar entry. The question, the grounding, the
         refusal and the template fallback live in `src/chat.py`; this file only draws them. The history stays in
         `st.session_state` and is never stored.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import html
import re
import streamlit as st
from app.mascot import mascot_svg
from src import chat, config, llm
from src.i18n import t
HISTORY_KEY = "chat_history"        # list of {"q", "a", "source"}
OPEN_KEY = "chat_open"
def enabled() -> bool:
    """The chat entry points exist only when CHAT_ENABLED is True (read at call time)."""
    return bool(config.CHAT_ENABLED)
def message_html(text: str) -> str:
    """Escaped answer text: **bold** and line breaks only."""
    safe = html.escape(str(text), quote=True).replace("$", "&#36;")
    safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
    return safe.replace("\n", "<br>")
def _request_open() -> None:
    """Button callback (runs before the page): ask for the dialog and close the mascot popover, so the mascot stays
    on screen, closed, under the dialog and after it."""
    from app.mascot import POPOVER_ROUND_KEY
    st.session_state[OPEN_KEY] = True
    st.session_state[POPOVER_ROUND_KEY] = st.session_state.get(POPOVER_ROUND_KEY, 0) + 1
def chat_button(key: str, lang: str) -> None:
    """The "Chat with Fiscal Fantasma" button. It only asks for the dialog; `maybe_open` draws it at the page end."""
    if enabled():
        st.button(f"\U0001F4AC {t('chat.open', lang)}", key=key, on_click=_request_open, width="stretch")
def maybe_open(lang: str) -> None:
    """Open the dialog when a chat button was pressed in this run (called once, by chrome.footer)."""
    if enabled() and st.session_state.pop(OPEN_KEY, False):
        chat_dialog(lang)
def history() -> list[dict]:
    return st.session_state.setdefault(HISTORY_KEY, [])
def ask(question: str, lang: str) -> None:
    """Answer one question and append the pair to the history (Python context, live LLM only when allowed)."""
    from app.session import current_store
    ctx = chat.context_from_store(current_store(), lang)
    pairs = [(h["q"], h["a"]) for h in chat.trim_history(history())]
    result = chat.answer_question(question, ctx, pairs, chat.live_llm())
    history().append({"q": question.strip(), "a": result.text, "source": result.source})
    st.session_state[HISTORY_KEY] = chat.trim_history(history())
def _bubble(role: str, body: str, lang: str, label: str = "") -> str:
    who = (f"<span class='ff-chat-avatar'>{mascot_svg(34, t('app.name', lang))}</span>" if role == "bot"
           else "<span class='ff-chat-you'>" + html.escape(t("chat.you", lang)) + "</span>")
    badge = f"<span class='ff-chat-badge'>{html.escape(label)}</span>" if label else ""
    return f"<div class='ff-chat-row ff-chat-{role}'>{who}<div class='ff-chat-msg'>{body}{badge}</div></div>"
def transcript_html(lang: str) -> str:
    out = []
    for h in history():
        out.append(_bubble("user", message_html(h["q"]), lang))
        label = t("chat.label_ai" if h["source"] == chat.SOURCE_AI else "chat.label_template", lang)
        out.append(_bubble("bot", message_html(h["a"]), lang, label))
    return "".join(out)
def chat_dialog(lang: str) -> None:
    """Open the chat dialog."""
    @st.dialog(t("chat.title", lang), width="large", on_dismiss="rerun")   # closing redraws the page
    def _dialog() -> None:
        st.caption(t("chat.intro", lang))
        left = llm.calls_remaining() if llm.has_credentials() else 0
        st.caption(t("chat.notice_live", lang, left=left) if left > 0 else t("chat.notice_template", lang))
        samples = chat.sample_questions(chat.context_from_store(_store(), lang))
        cols = st.columns(2)
        for i, q in enumerate(samples):
            if cols[i % 2].button(q, key=f"chat_sample_{i}", width="stretch"):
                ask(q, lang)
        body = transcript_html(lang)
        with st.container(key="ffchatlog"):
            if body:
                st.markdown(body, unsafe_allow_html=True)
            else:
                st.info(t("chat.empty", lang))
        with st.form("chat_form", clear_on_submit=True, border=False):
            question = st.text_input(t("chat.input", lang), key="chat_question", placeholder=t("chat.placeholder", lang))
            send = st.form_submit_button(t("chat.send", lang), type="primary", width="stretch")
        if send:
            ask(question, lang)
            st.rerun(scope="fragment")
        if history() and st.button(t("chat.clear", lang), key="chat_clear"):
            st.session_state[HISTORY_KEY] = []
            st.rerun(scope="fragment")
    _dialog()
def _store():
    from app.session import current_store
    return current_store()
