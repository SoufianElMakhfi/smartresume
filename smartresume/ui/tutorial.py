"""Einführung beim ersten Start: ein paar Folien mit Maskottchen (kleiner Nerd im Petrol-Hoodie).

Erscheint einmal nach der ersten Anmeldung (Einstellung „tutorial_seen“), jederzeit wieder über „Hilfe & Info“.
Die Figur ist reines SVG (kein Bild, keine Abhängigkeit) – Pose und Gegenstand wechseln je Folie.
"""
from __future__ import annotations

import streamlit as st

from .. import auth, db
from .common import uid

AUTO_SHOW = True          # Tests schalten das automatische Anzeigen ab

PETROL, PETROL_DARK, TINT, SUN = "#0F5F6E", "#0B4A56", "#DCEBED", "#F4B942"
SKIN, HAIR, INK = "#F5CDAA", "#2E2A33", "#1B2329"

# ── Figur ─────────────────────────────────────────────────────────────────
_HEAD = f"""
  <ellipse cx="150" cy="226" rx="62" ry="8" fill="{INK}" opacity="0.08"/>
  <path d="M104 226 C104 176 118 156 150 156 C182 156 196 176 196 226 Z" fill="{PETROL}"/>
  <path d="M128 158 C134 172 166 172 172 158" fill="none" stroke="{PETROL_DARK}" stroke-width="4"
        stroke-linecap="round"/>
  <line x1="142" y1="170" x2="140" y2="188" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>
  <line x1="158" y1="170" x2="160" y2="188" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>
  <circle cx="150" cy="104" r="46" fill="{SKIN}"/>
  <path d="M104 100 C104 62 132 50 152 52 C176 52 198 68 196 100 C186 84 168 78 150 80 C132 80 116 86 104 100 Z"
        fill="{HAIR}"/>
  <path d="M150 54 C146 40 156 34 162 40 C156 42 154 48 156 54 Z" fill="{HAIR}"/>
  <circle cx="131" cy="108" r="15" fill="#FFFFFF" fill-opacity="0.55" stroke="{INK}" stroke-width="4"/>
  <circle cx="169" cy="108" r="15" fill="#FFFFFF" fill-opacity="0.55" stroke="{INK}" stroke-width="4"/>
  <path d="M146 107 Q150 103 154 107" fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>
  <circle cx="132" cy="109" r="4.2" fill="{INK}"/>
  <circle cx="168" cy="109" r="4.2" fill="{INK}"/>
  <circle cx="133.5" cy="107.5" r="1.4" fill="#FFFFFF"/>
  <circle cx="169.5" cy="107.5" r="1.4" fill="#FFFFFF"/>
  <circle cx="120" cy="127" r="6" fill="#F29A8E" opacity="0.45"/>
  <circle cx="180" cy="127" r="6" fill="#F29A8E" opacity="0.45"/>
  <path d="M140 131 Q150 140 160 131" fill="none" stroke="{INK}" stroke-width="3.5" stroke-linecap="round"/>
"""
_ARM_LEFT = f"""<path d="M110 178 C96 186 92 198 100 206" fill="none" stroke="{PETROL}" stroke-width="15"
  stroke-linecap="round"/><circle cx="101" cy="207" r="8" fill="{SKIN}"/>"""
_ARM_WAVE = f"""<path d="M190 176 C206 166 214 146 210 128" fill="none" stroke="{PETROL}" stroke-width="15"
  stroke-linecap="round"/><circle cx="210" cy="124" r="9" fill="{SKIN}"/>"""
_ARM_HOLD = f"""<path d="M190 178 C204 182 212 176 218 166" fill="none" stroke="{PETROL}" stroke-width="15"
  stroke-linecap="round"/><circle cx="220" cy="163" r="8.5" fill="{SKIN}"/>"""


def _sparkle(x: float, y: float, s: float = 1.0, color: str = SUN) -> str:
    return (f'<path transform="translate({x} {y}) scale({s})" d="M0 -9 L2.5 -2.5 L9 0 L2.5 2.5 L0 9 L-2.5 2.5 '
            f'L-9 0 L-2.5 -2.5 Z" fill="{color}"/>')


_PROPS = {
    "wave": _ARM_WAVE + _sparkle(232, 104) + _sparkle(244, 132, 0.6) + _sparkle(70, 70, 0.7, PETROL),
    "cv": _ARM_HOLD + f"""
      <g transform="rotate(8 236 150)">
        <rect x="214" y="118" width="46" height="58" rx="5" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <circle cx="226" cy="132" r="5" fill="{TINT}" stroke="{PETROL}" stroke-width="2"/>
        <line x1="235" y1="130" x2="252" y2="130" stroke="{PETROL}" stroke-width="3" stroke-linecap="round"/>
        <line x1="222" y1="146" x2="252" y2="146" stroke="{TINT}" stroke-width="4" stroke-linecap="round"/>
        <line x1="222" y1="155" x2="246" y2="155" stroke="{TINT}" stroke-width="4" stroke-linecap="round"/>
        <line x1="222" y1="164" x2="250" y2="164" stroke="{TINT}" stroke-width="4" stroke-linecap="round"/>
      </g>""" + _sparkle(268, 108, 0.7),
    "ai": _ARM_WAVE + f"""
      <g transform="translate(232 58)">
        <rect x="0" y="0" width="34" height="34" rx="7" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <rect x="9" y="9" width="16" height="16" rx="3" fill="{PETROL}"/>
        <line x1="-5" y1="11" x2="0" y2="11" stroke="{PETROL}" stroke-width="3"/>
        <line x1="-5" y1="23" x2="0" y2="23" stroke="{PETROL}" stroke-width="3"/>
        <line x1="34" y1="11" x2="39" y2="11" stroke="{PETROL}" stroke-width="3"/>
        <line x1="34" y1="23" x2="39" y2="23" stroke="{PETROL}" stroke-width="3"/>
      </g>
      <g transform="translate(46 96)">
        <circle cx="12" cy="12" r="11" fill="none" stroke="{SUN}" stroke-width="5"/>
        <line x1="22" y1="16" x2="46" y2="26" stroke="{SUN}" stroke-width="5" stroke-linecap="round"/>
        <line x1="38" y1="23" x2="35" y2="31" stroke="{SUN}" stroke-width="5" stroke-linecap="round"/>
      </g>
      <g transform="translate(40 150)">
        <rect x="0" y="0" width="44" height="30" rx="9" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <path d="M10 30 L8 40 L20 30" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3" stroke-linejoin="round"/>
        <circle cx="13" cy="15" r="3" fill="{PETROL}"/><circle cx="22" cy="15" r="3" fill="{PETROL}"/>
        <circle cx="31" cy="15" r="3" fill="{PETROL}"/>
      </g>""",
    "check": _ARM_HOLD + f"""
      <rect x="226" y="98" width="52" height="66" rx="6" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
      <line x1="236" y1="114" x2="266" y2="114" stroke="{TINT}" stroke-width="4" stroke-linecap="round"/>
      <line x1="236" y1="124" x2="262" y2="124" stroke="{TINT}" stroke-width="4" stroke-linecap="round"/>
      <line x1="236" y1="134" x2="266" y2="134" stroke="{TINT}" stroke-width="4" stroke-linecap="round"/>
      <circle cx="226" cy="150" r="17" fill="{TINT}" fill-opacity="0.6" stroke="{INK}" stroke-width="4"/>
      <line x1="214" y1="162" x2="206" y2="172" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>
      <circle cx="270" cy="96" r="12" fill="#3B9A5B"/>
      <path d="M264 96 L268.5 100.5 L276 92" fill="none" stroke="#FFFFFF" stroke-width="3.5"
            stroke-linecap="round" stroke-linejoin="round"/>""",
    "send": _ARM_WAVE + f"""
      <path d="M236 74 C252 60 268 58 286 48" fill="none" stroke="{PETROL}" stroke-width="2.5"
            stroke-dasharray="5 6" stroke-linecap="round"/>
      <g transform="translate(246 58) rotate(-18)">
        <path d="M0 18 L44 0 L30 38 L20 24 Z" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"
              stroke-linejoin="round"/>
        <path d="M20 24 L44 0" fill="none" stroke="{PETROL}" stroke-width="3"/>
      </g>
      <g transform="translate(42 132)">
        <rect x="0" y="0" width="48" height="36" rx="5" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <path d="M0 5 L24 22 L48 5" fill="none" stroke="{PETROL}" stroke-width="3" stroke-linejoin="round"/>
      </g>""" + _sparkle(64, 112, 0.7),
    "safe": _ARM_HOLD + f"""
      <g transform="rotate(-14 236 150)">
        <rect x="222" y="136" width="30" height="46" rx="6" fill="{PETROL}"/>
        <rect x="228" y="118" width="18" height="20" rx="2" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <rect x="232" y="124" width="4" height="5" fill="{PETROL}"/><rect x="239" y="124" width="4" height="5"
              fill="{PETROL}"/>
        <circle cx="237" cy="160" r="6" fill="{SUN}"/>
      </g>
      <g transform="translate(40 92)">
        <rect x="0" y="0" width="58" height="40" rx="5" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <line x1="-6" y1="46" x2="64" y2="46" stroke="{PETROL}" stroke-width="4" stroke-linecap="round"/>
        <path d="M29 9 L40 13 L40 21 C40 28 35 32 29 34 C23 32 18 28 18 21 L18 13 Z" fill="{TINT}"
              stroke="{PETROL}" stroke-width="2.5" stroke-linejoin="round"/>
        <path d="M24 21 L28 25 L34 17" fill="none" stroke="{PETROL}" stroke-width="2.5" stroke-linecap="round"
              stroke-linejoin="round"/>
      </g>""" + _sparkle(272, 112, 0.7),
}


def mascot(pose: str) -> str:
    """SVG-Szene: weicher Hintergrundkreis, Figur, Gegenstand der Folie."""
    return (f'<svg viewBox="0 0 320 240" role="img" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
            f'<circle cx="160" cy="128" r="104" fill="{TINT}" opacity="0.55"/>'
            f'<circle cx="262" cy="44" r="10" fill="{TINT}"/><circle cx="52" cy="206" r="7" fill="{TINT}"/>'
            f'{_ARM_LEFT}{_HEAD}{_PROPS[pose]}</svg>')


# ── Folien ────────────────────────────────────────────────────────────────
def slides() -> list[dict]:
    user = st.session_state.user
    local = auth.local_mode()
    out = [
        {"pose": "wave", "title": "Hi! Schön, dass du da bist.",
         "text": "SmartResume macht aus deinem Lebenslauf und einer Stellenanzeige eine passende Bewerbung: "
                 "Deckblatt, Anschreiben und Lebenslauf – fertig als PDF, meist in unter einer Minute. "
                 "Ich zeig dir kurz, wie alles funktioniert."},
        {"pose": "cv", "title": "1. Lebenslauf hochladen – fertig ist dein Profil",
         "text": "Unter **Mein Profil** lädst du deinen vorhandenen Lebenslauf hoch (PDF oder Word). SmartResume "
                 "liest ihn aus und legt daraus dein Profil an: Kontaktdaten, Werdegang, Ausbildung, Skills, "
                 "Sprachen. Du prüfst nur noch und ergänzt, was fehlt. Kein Lebenslauf zur Hand? Dann füllst du "
                 "das Profil einfach selbst aus."},
    ]
    if auth.can_configure_ai(user):
        out.append({"pose": "ai", "title": "2. Die KI wählen",
                    "text": "Unter „KI einrichten“ hast du drei Wege: **auf deinem PC** (mit Grafikkarte ab 8 GB, "
                            "ganz ohne Internet), mit einem **kostenlosen Key** (Google Gemini oder Groq, in zwei "
                            "Minuten eingerichtet) oder über **dein Gemini- oder ChatGPT-Konto** per Kopieren & "
                            "Einfügen. Alle drei sind kostenlos."})
    out += [
        {"pose": "check", "title": f"{len(out)}. Bewerbung erstellen",
         "text": "Kopiere den Text einer Stellenanzeige hinein – oder probier den Link (klappt nicht bei jeder "
                 "Jobbörse, dann einfach den Text nehmen). Die KI schreibt die Texte – Firmen, Zeiträume "
                 "und Abschlüsse kommen aber unverändert aus deinem Profil. Ein Qualitäts-Check prüft jeden Entwurf "
                 "auf Übertreibungen und erfundene Kenntnisse und korrigiert sie automatisch. Du liest drüber, "
                 "änderst, was du willst, und erstellst das PDF."},
        {"pose": "send", "title": f"{len(out) + 1}. Versenden und den Überblick behalten",
         "text": "Schick die Bewerbung direkt per E-Mail aus SmartResume – über dein eigenes Postfach – oder lade "
                 "sie herunter. Unter **Meine Bewerbungen** siehst du, wo du dich wann beworben hast. "
                 "**Jobs finden** sucht passende Stellen zu deinem Profil."},
    ]
    if local:
        out.append({"pose": "safe", "title": "Deine Daten bleiben bei dir",
                    "text": "Alles liegt **nur auf diesem PC** – keine Cloud, kein Konto bei uns. Das heißt aber "
                            "auch: Wird Windows neu installiert oder der PC gewechselt, ist ohne Sicherung alles "
                            "weg. Unter **Einstellungen → Daten & Sicherung** lädst du mit einem Klick alles als "
                            "ZIP-Datei herunter – leg sie z. B. auf einen USB-Stick. Mit „Sicherung "
                            "wiederherstellen“ kommt alles zurück, auch auf einem neuen PC."})
    else:
        out.append({"pose": "safe", "title": "Deine Daten",
                    "text": "Profil und Bewerbungen liegen auf diesem Server, nur für dein Konto sichtbar. Unter "
                            "**Einstellungen → Daten & Sicherung** kannst du jederzeit alles als ZIP-Datei "
                            "herunterladen und wiederherstellen."})
    return out


def should_show() -> bool:
    if st.session_state.get("tutorial_open"):
        return True
    return AUTO_SHOW and not db.get_user_settings(uid()).get("tutorial_seen")


def open_tutorial() -> None:
    st.session_state.tutorial_open = True
    st.session_state.tutorial_i = 0


def _close(page: str | None = None) -> None:
    s = db.get_user_settings(uid())
    if not s.get("tutorial_seen"):
        s["tutorial_seen"] = True
        db.save_user_settings(uid(), s)
    st.session_state.tutorial_open = False
    st.session_state.tutorial_i = 0
    if page:
        st.session_state.page = page


def _step(delta: int) -> None:
    st.session_state.tutorial_i = st.session_state.get("tutorial_i", 0) + delta


_CSS = f"""<style>
  .st-key-tutorial {{ max-width: 620px; margin: 1.5rem auto 0; }}
  .tut-art svg {{ width: 100%; max-width: 360px; height: auto; display: block; margin: 0 auto; }}
  .tut-title {{ font-size: 1.5rem; font-weight: 600; color: {PETROL_DARK}; text-align: center;
               margin: 0.4rem 0 0.6rem; letter-spacing: -0.01em; }}
  .st-key-tutorial [data-testid="stMarkdownContainer"] p {{ text-align: center; }}
  .tut-dots {{ display: flex; justify-content: center; gap: 0.45rem; margin: 0.6rem 0 0.4rem; }}
  .tut-dots span {{ width: 0.5rem; height: 0.5rem; border-radius: 1rem; background: #C9D5D8; }}
  .tut-dots span.on {{ width: 1.4rem; background: {PETROL}; }}
</style>"""


def render() -> None:
    items = slides()
    i = max(0, min(st.session_state.get("tutorial_i", 0), len(items) - 1))
    s = items[i]
    st.markdown(_CSS, unsafe_allow_html=True)
    with st.container(key="tutorial"):
        st.markdown(f'<div class="tut-art">{mascot(s["pose"])}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="tut-title">{s["title"]}</div>', unsafe_allow_html=True)
        st.markdown(s["text"])
        dots = "".join(f'<span class="{"on" if j == i else ""}"></span>' for j in range(len(items)))
        st.markdown(f'<div class="tut-dots" aria-label="Folie {i + 1} von {len(items)}">{dots}</div>',
                    unsafe_allow_html=True)
        with st.container(horizontal=True, horizontal_alignment="distribute", key="tutorial_nav"):
            if i:
                st.button("Zurück", key="tut_back", on_click=_step, args=(-1,), icon=":material/arrow_back:")
            else:
                st.button("Überspringen", key="tut_skip", type="tertiary", on_click=_close)
            if i < len(items) - 1:
                st.button("Weiter", key="tut_next", type="primary", on_click=_step, args=(1,),
                          icon=":material/arrow_forward:", icon_position="right")
            else:
                seen_before = db.get_user_settings(uid()).get("tutorial_seen")
                st.button("Fertig" if seen_before else "Los geht's", key="tut_done", type="primary",
                          on_click=_close, args=(None if seen_before else "profile",),
                          icon=":material/check:")
