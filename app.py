"""SmartResume – Streamlit-Einstieg.

Start:  streamlit run app.py
Konfiguration: .env (KI-Keys – auch in der App unter „KI einrichten“), branding.json, models.json
"""
from __future__ import annotations

import html
import os
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from smartresume import auth, config, db, paths  # noqa: E402

config.load_env()  # KI-Keys usw. aus .env neben dem Programm
from smartresume.branding import load_branding  # noqa: E402

BR = load_branding()
st.set_page_config(page_title=BR["app_name"], page_icon=BR["page_icon"] or None, layout="centered")
st.markdown("""<style>
  /* Lexend wie in den PDFs – liegt in static/ (Streamlit-Static-Serving) */
  @font-face { font-family: "Lexend"; src: url("./app/static/Lexend-Regular.ttf") format("truetype");
               font-weight: 400; font-display: swap; }
  @font-face { font-family: "Lexend"; src: url("./app/static/Lexend-Medium.ttf") format("truetype");
               font-weight: 500; font-display: swap; }
  @font-face { font-family: "Lexend"; src: url("./app/static/Lexend-SemiBold.ttf") format("truetype");
               font-weight: 600 700; font-display: swap; }
  /* Überschriften ruhiger: kleiner, halbfett, dunkles Petrol statt Schwarz */
  h1 { font-size: 2rem !important; font-weight: 600 !important; color: #0B3A43 !important;
       letter-spacing: -0.015em; }
  h2 { font-size: 1.35rem !important; font-weight: 600 !important; color: #0B3A43 !important; }
  h3 { font-size: 1.12rem !important; font-weight: 600 !important; color: #0B3A43 !important; }
  /* Eingabefelder weiß mit feiner Linie; Fokus in Petrol */
  [data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="input"] input,
  .stTextArea div:has(> textarea), .stTextInput div:has(> input), .stNumberInput div:has(> input),
  .stTextInput input, .stNumberInput input { background-color: #FFFFFF !important; }
  [data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within,
  .stTextArea div:has(> textarea):focus-within, .stTextInput div:has(> input):focus-within { border-color: #0F5F6E !important;
       box-shadow: 0 0 0 3px rgba(15, 95, 110, 0.12); }
  [data-testid="stSidebar"] { background-color: #F1F5F6; border-right: 1px solid #E2E9EB; }
  button[kind] p, [data-testid^="stBaseButton"] p { font-weight: 500; }
  [data-testid="stDecoration"], footer, #MainMenu { display: none !important; }
  h1 a, h2 a, h3 a { display: none !important; }
  .block-container { padding-top: 2.2rem; }
  /* Upload-Feld auf Deutsch (Streamlit kennt nur Englisch); Dateitypen stehen in der Beschriftung */
  [data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p { font-size: 0; }
  [data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after {
    content: "Datei auswählen"; font-size: 0.875rem; }
  [data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0; }
  [data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "oder hierher ziehen"; font-size: 0.875rem; }
  /* Hinweistexte gut lesbar: dunkelgrau statt Streamlit-Hellgrau */
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
  [data-testid="stWidgetLabel"] p, .stTooltipIcon { color: #39444D !important; }
  [data-testid="stWidgetLabel"] p { font-weight: 500; }
  /* Platzhalter = nur Beispiel: kursiv, aber lesbar; verschwindet beim Hineinklicken */
  input::placeholder, textarea::placeholder { font-style: italic; color: #6B7680 !important; opacity: 1; }
  input:focus::placeholder, textarea:focus::placeholder { color: transparent !important; opacity: 0; }
</style>""", unsafe_allow_html=True)

db.init_db()
st.session_state.branding = BR


def _logo() -> None:
    logo = next((d / BR["logo"] for d in (paths.home_dir(), paths.app_dir()) if BR["logo"] and (d / BR["logo"]).exists()),
                None)
    if logo:
        st.image(str(logo), width=180)
    else:
        st.markdown(f"## {BR['page_icon']} {BR['app_name']}")


# ---------------------------------------------------------------------------
# Login: E-Mail → Code → fertig. Neue E-Mails bekommen automatisch ein Konto,
# die allererste wird Admin (Ersteinrichtung).
# ---------------------------------------------------------------------------
COOKIE = "smartresume_session"
_LOGIN_KEYS = ("login_email", "login_sent", "login_dev_code")


def _header(name: str) -> str:
    try:
        val = st.context.headers.get(name, "")
        return val if isinstance(val, str) else ""
    except Exception:
        return ""


def _is_local() -> bool:
    host = _header("Host").rsplit(":", 1)[0].strip("[]")
    return host in ("localhost", "127.0.0.1", "::1")


def _base_url() -> str:
    if os.environ.get("SMARTRESUME_URL"):
        return os.environ["SMARTRESUME_URL"]
    host = _header("Host")
    return f"{_header('X-Forwarded-Proto') or 'http'}://{host}" if host else ""


def _write_cookie(token: str) -> None:
    """Setzt (oder löscht bei leerem Token) das Sitzungs-Cookie im Browser."""
    age = auth.session_ttl() if token else 0
    js = f"document.cookie = '{COOKIE}={token}; path=/; max-age={age}; SameSite=Lax';"
    try:
        st.html(f"<script>{js}</script>", unsafe_allow_javascript=True)   # Streamlit ≥ 1.5x, ohne iframe
    except TypeError:
        components.html(f"<script>window.parent.{js}</script>", height=0)


def _restore_session() -> None:
    if st.session_state.get("user"):
        return
    try:
        token = st.context.cookies.get(COOKIE, "")
    except Exception:
        token = ""
    if not isinstance(token, str):
        token = ""
    user = auth.user_from_session(token)
    if user:
        st.session_state.user = user
        st.session_state.session_token = token


def _handle_login_link() -> None:
    """Klick auf den Link in der Mail: ?email=…&code=… → direkt anmelden."""
    qp = st.query_params
    if "code" not in qp or "email" not in qp:
        return
    email, code = qp.get("email", ""), qp.get("code", "")
    st.query_params.clear()
    if st.session_state.get("user"):
        return
    try:
        ok = auth.verify_code(email, code)
    except auth.AuthError as e:
        st.session_state.login_error = str(e)
        return
    if ok:
        _complete_login(email)
    st.session_state.login_error = "Der Login-Link ist ungültig oder wurde schon benutzt."


def _send_code(email: str) -> None:
    code = auth.request_code(email)
    try:
        sent = auth.send_code(email, code, BR["app_name"], auth.login_link(_base_url(), email, code))
    except auth.AuthError:
        auth.discard_code(email)
        raise
    st.session_state.login_email = email
    st.session_state.login_sent = sent
    st.session_state.login_dev_code = code if (not sent and _is_local()) else None


def _any_ai_key() -> bool:
    from smartresume import llm
    return any(llm.resolve_key(m) for m in llm.load_models())


def _complete_login(email: str) -> None:
    user = db.get_user_by_email(email)
    page = "generate"
    if not user:
        first = db.needs_setup()
        db.create_user(email, is_admin=first)                # erstes Konto = Admin
        user = db.get_user_by_email(email)
        prof = db.get_profile(user["id"])["data"]                # Login-Adresse als Kontakt-E-Mail vorschlagen
        if not prof["personal"]["email"]:
            prof["personal"]["email"] = email
            db.save_profile(user["id"], data=prof)
        page = "profile"                                     # neue Nutzer starten beim Profil
        if (first or auth.local_mode()) and not _any_ai_key():
            page = "setup"                                   # Ersteinrichtung: zuerst kostenlose KI verbinden
    for k in _LOGIN_KEYS:
        st.session_state.pop(k, None)
    st.session_state.user = user
    st.session_state.session_token = auth.create_session(user["id"])
    st.session_state.page = page
    st.rerun()


def _local_step() -> None:
    """Lokal (nur dieser PC): E-Mail-Adresse eingeben, fertig – kein Code, kein Passwort."""
    with st.form("form_local"):
        email = st.text_input("Deine E-Mail-Adresse", placeholder="du@beispiel.de", autocomplete="email")
        st.caption("Sie ist dein Konto auf diesem PC – Profil und Bewerbungen werden darunter gespeichert. "
                   "Kein Passwort, kein Code. Du bleibst angemeldet, bis du dich abmeldest.")
        if not st.form_submit_button("Weiter", type="primary", use_container_width=True,
                                     icon=":material/arrow_forward:"):
            return
    try:
        email = db.normalize_email(email)
    except db.UserError as e:
        st.error(str(e))
        return
    if not db.needs_setup() and not db.get_user_by_email(email) and not BR["allow_registration"]:
        st.error("Für diese E-Mail gibt es kein Konto. Bitte wende dich an den Administrator.")
        return
    _complete_login(email)


def _email_step(setup: bool) -> None:
    ask_invite = not setup and BR["allow_registration"] and bool(BR["invite_code"])
    with st.form("form_email"):
        email = st.text_input("E-Mail-Adresse", placeholder="du@beispiel.de", autocomplete="email")
        invite = st.text_input("Einladungscode (nur für neue Konten)", type="password") if ask_invite else ""
        if not st.form_submit_button("Code senden", type="primary", use_container_width=True):
            return
    try:
        email = db.normalize_email(email)
    except db.UserError as e:
        st.error(str(e))
        return
    if not setup and not db.get_user_by_email(email):
        if not BR["allow_registration"]:
            st.error("Für diese E-Mail gibt es kein Konto. Bitte wende dich an den Administrator.")
            return
        if BR["invite_code"] and (invite or "").strip() != BR["invite_code"]:
            st.error("Einladungscode ungültig.")
            return
    try:
        _send_code(email)
    except auth.AuthError as e:
        st.error(str(e))
        return
    st.rerun()


def _code_step(email: str) -> None:
    if st.session_state.get("login_sent"):
        st.success(f"Wir haben dir einen 6-stelligen Code an **{email}** geschickt. "
                   "Gib ihn hier ein oder klicke auf den Link in der Mail.", icon=":material/mark_email_read:")
    elif st.session_state.get("login_dev_code"):
        st.info(f"Lokaler Modus (kein E-Mail-Versand eingerichtet) – dein Code für **{email}**: "
                f"`{st.session_state.login_dev_code}`", icon=":material/key:")
    else:
        st.warning("E-Mail-Versand ist nicht eingerichtet – der Code steht in der Server-Konsole.")
    with st.form("form_code"):
        code = st.text_input("Code", placeholder="123456", autocomplete="one-time-code")
        submitted = st.form_submit_button("Anmelden", type="primary", use_container_width=True)
    if submitted:
        try:
            if auth.verify_code(email, code):
                _complete_login(email)
            st.error("Der Code stimmt nicht – bitte nochmal prüfen.")
        except auth.AuthError as e:
            st.error(str(e))
    c1, c2 = st.columns(2)
    if c1.button("Neuen Code senden", use_container_width=True):
        try:
            _send_code(email)
            st.toast("Neuer Code ist unterwegs.", icon=":material/mark_email_read:")
        except auth.AuthError as e:
            st.error(str(e))
    if c2.button("Andere E-Mail", use_container_width=True):
        for k in _LOGIN_KEYS:
            st.session_state.pop(k, None)
        st.rerun()


def _login() -> None:
    if st.session_state.pop("clear_cookie", False):
        _write_cookie("")
    _logo()
    setup = db.needs_setup()
    if setup and auth.local_mode():
        st.subheader("Willkommen bei SmartResume")
        st.write("Schön, dass du da bist. Gib deine E-Mail-Adresse ein – dann geht's los.")
    elif setup:
        st.subheader("Ersteinrichtung")
        st.write("Melde dich mit deiner E-Mail an – dieses erste Konto erhält Administratorrechte.")
    elif BR["tagline"]:
        st.caption(BR["tagline"])
    if err := st.session_state.pop("login_error", None):
        st.error(err)
    if auth.local_mode() and not auth.local_access_ok(st.query_params.get("k", "")):
        st.info("Bitte öffne SmartResume über das Startmenü bzw. die SmartResume-Verknüpfung.",
                icon=":material/lock:")
    elif auth.local_mode():
        _local_step()
    elif st.session_state.get("login_email"):
        _code_step(st.session_state.login_email)
    else:
        _email_step(setup)
    if BR["support_email"]:
        st.caption(f"Hilfe: {BR['support_email']}")


# ---------------------------------------------------------------------------
# Hauptnavigation
# ---------------------------------------------------------------------------
# Flache Einträge statt umrandeter Knöpfe; aktiver Punkt = weiße Fläche mit Petrol-Balken links.
_NAV_CSS = """<style>
  [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 1.2rem; }
  [class*="st-key-nav_group_"] { gap: 2px; }
  .st-key-nav_group_1 { margin-top: 1.1rem; }
  [class*="st-key-nav_group_"] button {
    justify-content: flex-start; min-height: 2.5rem; padding: 0.45rem 0.8rem;
    border: 0; border-radius: 8px; background: transparent; color: #1B2329; box-shadow: none;
  }
  [class*="st-key-nav_group_"] button > div { justify-content: flex-start; gap: 0.6rem; }
  [class*="st-key-nav_group_"] button p { font-size: 0.95rem; font-weight: 400 !important; }
  [class*="st-key-nav_group_"] button:hover:not(:disabled) { background: rgba(15, 95, 110, 0.07); color: #0F5F6E; }
  [class*="st-key-nav_group_"] button[data-testid="stBaseButton-primary"] {
    background: rgba(15, 95, 110, 0.10); color: #0B4A56; box-shadow: none;
  }
  [class*="st-key-nav_group_"] button[data-testid="stBaseButton-primary"] p { font-weight: 500 !important; }
  [class*="st-key-nav_group_"] button[data-testid="stBaseButton-primary"]:hover { background: rgba(15, 95, 110, 0.13); }
  [class*="st-key-nav_group_"] button:disabled { color: #9AA4AB; background: transparent; }
  /* Statuszeilen und Konto: klein, linksbündig, ohne Knopf-Optik */
  .st-key-nav_status, .st-key-nav_account { gap: 0; }
  .st-key-nav_status button, .st-key-nav_account button {
    justify-content: flex-start; min-height: 0; padding: 0.15rem 0; color: #5B6770;
  }
  .st-key-nav_status button p, .st-key-nav_account button p { font-size: 0.85rem; font-weight: 400 !important; }
  .st-key-nav_status button:hover, .st-key-nav_account button:hover { color: #0F5F6E; }
  .st-key-nav_profile_status button, .st-key-nav_backup_due button { color: #9A5B00; }
  .st-key-nav_account { margin-top: 1.6rem; padding-top: 0.9rem; border-top: 1px solid rgba(15, 95, 110, 0.15); }
  .nav-mail { font-size: 0.85rem; color: #5B6770; overflow-wrap: anywhere; margin-bottom: 0.3rem; }
  [data-testid="stSidebarHeader"] { height: 2.25rem; min-height: 0; }
</style>"""

def _main() -> None:
    from smartresume.ui import (admin_page, generate_page, info_page, jobs_page, profile_page, settings_page,
                                setup_page, tracking_page)

    user = st.session_state.user
    # Zwei Gruppen (nur durch Abstand getrennt): Bewerben – und alles rund um die App
    pages = {"generate": ("Neue Bewerbung", ":material/edit_document:"),
             "jobs": ("Jobs finden", ":material/travel_explore:"),
             "tracking": ("Meine Bewerbungen", ":material/folder_open:"),
             "profile": ("Mein Profil", ":material/person:")}
    tools = {}
    if auth.can_configure_ai(user):
        tools["setup"] = ("KI einrichten", ":material/key:")
    tools["settings"] = ("Einstellungen", ":material/settings:")
    if user["is_admin"] and not auth.local_mode():          # Nutzerverwaltung nur beim Betrieb als Server
        tools["admin"] = ("Verwaltung", ":material/admin_panel_settings:")
    tools["info"] = ("Hilfe & Info", ":material/help:")
    groups = [pages, tools]
    pages = {**pages, **tools}
    st.session_state.setdefault("page", "generate")
    if st.session_state.page not in pages:
        st.session_state.page = "generate"
    # Profil zuerst: Ohne vollständiges Profil (Name, E-Mail, Telefon, Werdegang/Ausbildung) gibt es nichts zu
    # bewerben – Bewerbung, Jobsuche und Bewerbungsliste bleiben bis dahin gesperrt.
    from smartresume.profile import is_profile_usable
    missing = is_profile_usable(db.get_profile(user["id"])["data"])
    locked = {"generate", "jobs", "tracking"} if missing else set()
    if st.session_state.page in locked:
        st.session_state.page = "profile"

    with st.sidebar:
        st.markdown(_NAV_CSS, unsafe_allow_html=True)
        _logo()
        # Wie arbeitet die KI gerade? Eine Zeile – Klick führt zur Einrichtung
        from smartresume.ui.common import available_models
        models = available_models()
        if models:
            ai = models[0][0]
            short = "Lokal auf diesem PC" if ai.get("provider") == "local" else ai["label"]
            ai_text, ai_icon = f"KI: {short}", ":material/bolt:"
        else:
            ai_text, ai_icon = "KI: Kopieren & Einfügen", ":material/content_paste:"
        with st.container(key="nav_status"):
            if auth.can_configure_ai(user):
                if st.button(ai_text, key="nav_ai_status", icon=ai_icon, type="tertiary",
                             help="Wie die KI deine Bewerbungen schreibt – hier ändern"):
                    st.session_state.page = "setup"
                    st.rerun()
            else:
                st.caption(f"{ai_icon} {ai_text}")
            if missing:
                if st.button(f"Profil: noch {len(missing)} Angabe{'n' if len(missing) > 1 else ''} offen",
                             key="nav_profile_status", icon=":material/error:", type="tertiary",
                             help="Fehlt noch: " + ", ".join(missing)
                                  + ". Danach sind Bewerbung und Jobsuche freigeschaltet."):
                    st.session_state.page = "profile"
                    st.rerun()
            if auth.local_mode():          # Daten liegen nur hier – Sicherungsstand immer sichtbar
                from smartresume.ui.common import DATA_TAB, backup_age, backup_due
                age, due = backup_age(), backup_due()
                text = ("Daten lokal · noch nie gesichert" if age is None else
                        "Daten lokal · heute gesichert" if age == 0 else f"Daten lokal · gesichert vor {age} T.")
                if st.button(text, key="nav_backup_due" if due else "nav_backup", type="tertiary",
                             icon=":material/save:" if due else ":material/cloud_off:",
                             help="Profil und Bewerbungen liegen nur auf diesem PC. Nach einer Windows-Neuinstallation "
                                  "sind sie weg – außer du hast eine Sicherung. Hier sichern."):
                    st.session_state.page = "settings"
                    st.session_state.settings_tab = DATA_TAB
                    st.rerun()
        for gi, group in enumerate(groups):
            with st.container(key=f"nav_group_{gi}"):
                for key, (label, icon) in group.items():
                    active = st.session_state.page == key
                    if st.button(label, key=f"nav_{key}", use_container_width=True,
                                 icon=":material/lock:" if key in locked else icon, disabled=key in locked,
                                 help="Erst nach dem Einrichten des Profils" if key in locked else None,
                                 type="primary" if active else "tertiary"):
                        st.session_state.page = key
                        st.rerun()
        with st.container(key="nav_account"):
            st.markdown(f'<div class="nav-mail">{html.escape(user["email"])}</div>', unsafe_allow_html=True)
            if st.button("Abmelden", key="nav_logout", icon=":material/logout:", type="tertiary"):
                auth.end_session(st.session_state.get("session_token", ""))
                st.session_state.clear()
                st.session_state.clear_cookie = True
                st.rerun()
        if BR["footer"]:
            st.caption(BR["footer"])

    from smartresume.ui import onboarding, tutorial
    if tutorial.should_show():             # Einführung beim ersten Start (oder aus „Hilfe & Info“)
        tutorial.render()
        _write_cookie(st.session_state.get("session_token", ""))
        return
    if st.session_state.page == "setup":
        onboarding.mark_ai_seen()
    reviewing = st.session_state.page == "generate" and st.session_state.get("gen_step", "input") != "input"
    if st.session_state.page in {"generate", "jobs", "tracking", "profile", "setup"} and not reviewing:
        onboarding.render(st.session_state.page)
    {"generate": generate_page.render_page, "jobs": jobs_page.render, "profile": profile_page.render, "tracking": tracking_page.render,
     "settings": settings_page.render, "setup": setup_page.render,
     "admin": admin_page.render, "info": info_page.render}[st.session_state.page]()
    _write_cookie(st.session_state.get("session_token", ""))  # angemeldet bleiben (30 Tage)
    # Profil gerade vollständig geworden → Navigation sofort freischalten (nicht erst beim nächsten Klick)
    if missing and not is_profile_usable(db.get_profile(user["id"])["data"]):
        st.toast("Profil vollständig – jetzt kannst du Bewerbungen erstellen.", icon=":material/lock_open:")
        st.rerun()


_restore_session()
_handle_login_link()
if not st.session_state.get("user"):
    _login()
else:
    _main()
