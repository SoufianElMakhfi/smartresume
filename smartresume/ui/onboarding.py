"""Erste Schritte: schmale Leiste oben, bis die erste Bewerbung steht (1. Lebenslauf, 2. KI, 3. Bewerbung)."""
from __future__ import annotations

import html

import streamlit as st

from .. import auth, db
from ..profile import is_profile_usable
from .common import available_models, go, uid

_CSS = """<style>
  .st-key-onboarding { border: 1px solid rgba(15, 95, 110, 0.18); border-radius: 0.6rem;
                       padding: 0.8rem 1rem 0.7rem; margin-bottom: 1.2rem; background: #F7FAFA; }
  .ob { display: flex; align-items: flex-start; gap: 0.6rem; }
  .ob-step { display: flex; gap: 0.55rem; align-items: flex-start; flex: 1; min-width: 0; }
  .ob-dot { flex: none; width: 1.6rem; height: 1.6rem; border-radius: 50%; display: flex; align-items: center;
            justify-content: center; font-size: 0.85rem; font-weight: 600;
            border: 1.5px solid #B8C4C8; color: #5B6770; background: #fff; }
  .ob-step.done .ob-dot { background: #0F5F6E; border-color: #0F5F6E; color: #fff; }
  .ob-step.now .ob-dot { border-color: #0F5F6E; color: #0F5F6E; box-shadow: 0 0 0 3px rgba(15, 95, 110, 0.15); }
  .ob-title { font-size: 0.92rem; font-weight: 600; color: #1F2A30; line-height: 1.6rem; }
  .ob-step.done .ob-title { color: #5B6770; font-weight: 500; }
  .ob-sub { font-size: 0.8rem; color: #5B6770; line-height: 1.25; }
  .ob-line { flex: 0 0 1.5rem; height: 1.5px; background: #C9D3D6; margin-top: 0.8rem; }
  .st-key-onboarding_actions { margin-top: 0.5rem; }
  @media (max-width: 700px) { .ob { flex-direction: column; } .ob-line { display: none; } }
</style>"""


def _seen_ai(settings: dict) -> bool:
    return bool(settings.get("ai_seen"))


def steps(user: dict) -> list[dict]:
    """Die Schritte mit Stand. KI-Schritt nur, wenn der Nutzer die KI selbst einrichten darf."""
    settings = db.get_user_settings(user["id"])
    profile_ok = not is_profile_usable(db.get_profile(user["id"])["data"])
    out = [{"page": "profile", "title": "Lebenslauf hochladen", "done": profile_ok,
            "sub": "Profil steht" if profile_ok else "Daraus füllt sich dein Profil"}]
    if auth.can_configure_ai(user):
        ai_ok = bool(available_models()) or _seen_ai(settings)
        out.append({"page": "setup", "title": "KI wählen", "done": ai_ok,
                    "sub": "Erledigt" if ai_ok else "Auf deinem PC, per Key oder über Gemini/ChatGPT"})
    app_ok = bool(db.list_applications(user["id"]))
    out.append({"page": "generate", "title": "Erste Bewerbung", "done": app_ok,
                "sub": "Stellenanzeige einfügen, PDF bekommen"})
    return out


def mark_ai_seen() -> None:
    """„KI einrichten“ einmal geöffnet = Schritt erledigt (Kopieren & Einfügen geht ja auch ohne Einrichtung)."""
    s = db.get_user_settings(uid())
    if not s.get("ai_seen"):
        s["ai_seen"] = True
        db.save_user_settings(uid(), s)


def _hide() -> None:
    s = db.get_user_settings(uid())
    s["onboarding_hidden"] = True
    db.save_user_settings(uid(), s)


def render(page: str) -> None:
    user = st.session_state.user
    if db.get_user_settings(user["id"]).get("onboarding_hidden"):
        return
    items = steps(user)
    if all(s["done"] for s in items):
        return
    now = next(i for i, s in enumerate(items) if not s["done"])
    parts = []
    for i, s in enumerate(items):
        cls = "done" if s["done"] else "now" if i == now else ""
        dot = "✓" if s["done"] else str(i + 1)
        if i:
            parts.append('<div class="ob-line"></div>')
        parts.append(f'<div class="ob-step {cls}"><span class="ob-dot">{dot}</span><div>'
                     f'<div class="ob-title">{html.escape(s["title"])}</div>'
                     f'<div class="ob-sub">{html.escape(s["sub"])}</div></div></div>')
    st.markdown(_CSS, unsafe_allow_html=True)
    with st.container(key="onboarding"):
        st.markdown(f'<div class="ob">{"".join(parts)}</div>', unsafe_allow_html=True)
        with st.container(horizontal=True, horizontal_alignment="right", key="onboarding_actions"):
            nxt = items[now]
            if nxt["page"] != page:
                label = "Erste Bewerbung erstellen" if nxt["page"] == "generate" else nxt["title"]
                if st.button(f"Weiter: {label}", key="onboarding_next",
                             icon=":material/arrow_forward:"):
                    go(nxt["page"])
            if not db.get_user_settings(user["id"]).get("setup_done"):
                from .tutorial import resume_tutorial
                st.button("Einrichtung fortsetzen", key="onboarding_wizard", type="tertiary",
                          on_click=resume_tutorial, icon=":material/auto_fix_high:")
            st.button("Ausblenden", key="onboarding_hide", type="tertiary", on_click=_hide)
