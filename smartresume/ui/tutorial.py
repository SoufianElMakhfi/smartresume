"""Einrichtungs-Assistent beim ersten Start – mit Maskottchen (kleiner Nerd im Petrol-Hoodie).

Schritt für Schritt: Lebenslauf hochladen (legt das Profil an) → Pflichtangaben ergänzen → KI wählen →
Foto & Unterschrift → E-Mail-Versand → fertig. Jeder Schritt erklärt kurz und enthält gleich die echte Funktion.
Erscheint einmal nach der ersten Anmeldung (Einstellung „tutorial_seen“), lässt sich jederzeit abbrechen und
fortsetzen („setup_step“) und über „Hilfe & Info“ neu starten. Die Figur ist reines SVG.
"""
from __future__ import annotations

import streamlit as st

from .. import auth, cv_import, cv_parse, db
from ..profile import is_profile_usable, normalize_profile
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
    "photo": _ARM_HOLD + f"""
      <g transform="rotate(-8 240 150)">
        <rect x="212" y="134" width="56" height="40" rx="7" fill="#FFFFFF" stroke="{PETROL}" stroke-width="3"/>
        <rect x="224" y="127" width="16" height="9" rx="2" fill="{PETROL}"/>
        <circle cx="240" cy="154" r="11" fill="{TINT}" stroke="{PETROL}" stroke-width="3"/>
        <circle cx="240" cy="154" r="4" fill="{PETROL}"/>
        <circle cx="259" cy="143" r="2.5" fill="{SUN}"/>
      </g>
      <path d="M44 176 C56 160 66 186 78 168 C86 156 94 170 100 164" fill="none" stroke="{PETROL}"
            stroke-width="3" stroke-linecap="round"/>""" + _sparkle(272, 108, 0.7) + _sparkle(62, 140, 0.6, PETROL),
}


def mascot(pose: str) -> str:
    """SVG-Szene: weicher Hintergrundkreis, Figur, Gegenstand der Folie."""
    return (f'<svg viewBox="0 0 320 240" role="img" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
            f'<circle cx="160" cy="128" r="104" fill="{TINT}" opacity="0.55"/>'
            f'<circle cx="262" cy="44" r="10" fill="{TINT}"/><circle cx="52" cy="206" r="7" fill="{TINT}"/>'
            f'{_ARM_LEFT}{_HEAD}{_PROPS[pose]}</svg>')




# ── Schritte ──────────────────────────────────────────────────────────────
# id, Kurzname (Fortschrittsleiste), Pose, Titel
_STEPS = [
    ("welcome", "Start", "wave", "Hi! Schön, dass du da bist."),
    ("cv", "Lebenslauf", "cv", "Lebenslauf hochladen – fertig ist dein Profil"),
    ("complete", "Ergänzen", "check", "Kurz ergänzen, was noch fehlt"),
    ("ai", "KI", "ai", "Wie soll die KI arbeiten?"),
    ("extras", "Foto", "photo", "Foto und Unterschrift"),
    ("mail", "E-Mail", "send", "Bewerbungen direkt versenden"),
    ("done", "Fertig", "safe", "Geschafft – los geht's!"),
]
DL_CHOICES = ["Keinen", "Klasse B", "Andere"]
AVAIL_CHOICES = ["sofort", "nach Kündigungsfrist", "ab Datum"]


def steps() -> list[tuple[str, str, str, str]]:
    """KI-Schritt nur, wenn der Nutzer die KI selbst einrichten darf (lokal immer, auf dem Server nur Admins)."""
    ai = auth.can_configure_ai(st.session_state.user)
    return [s for s in _STEPS if s[0] != "ai" or ai]


def should_show() -> bool:
    if st.session_state.get("tutorial_open"):
        return True
    return AUTO_SHOW and not db.get_user_settings(uid()).get("tutorial_seen")


def open_tutorial() -> None:
    """Aus „Hilfe & Info“: von vorn."""
    st.session_state.tutorial_open = True
    st.session_state.wz_step = "welcome"
    st.session_state.pop("wz_station", None)


def resume_tutorial() -> None:
    """Aus der Leiste „Erste Schritte“: dort weiter, wo abgebrochen wurde."""
    st.session_state.tutorial_open = True
    st.session_state.wz_step = db.get_user_settings(uid()).get("setup_step") or "welcome"


def _save_settings(**values) -> None:
    s = db.get_user_settings(uid())
    if any(s.get(k) != v for k, v in values.items()):
        s.update(values)
        db.save_user_settings(uid(), s)


def _go(step: str) -> None:
    if step != "complete":
        st.session_state.pop("wz_station", None)   # Stationsformular nur, solange der Werdegang leer war
    st.session_state.wz_step = step
    _save_settings(setup_step=step)


def _close(page: str | None = None, finished: bool = False) -> None:
    _save_settings(tutorial_seen=True, **({"setup_done": True} if finished else {}))
    st.session_state.tutorial_open = False
    st.session_state.pop("wz_step", None)
    if page:
        st.session_state.page = page


def _current(ids: list[str]) -> str:
    step = st.session_state.get("wz_step") or db.get_user_settings(uid()).get("setup_step") or "welcome"
    return step if step in ids else "welcome"


def _profile_changed() -> None:
    st.session_state.draft_uid = None           # Profilseite lädt den neuen Stand


# ── Inhalte der Schritte ───────────────────────────────────────────────────
def _welcome() -> None:
    where = ("Alles bleibt auf diesem PC – keine Cloud, kein Konto bei uns." if auth.local_mode()
             else "Deine Daten liegen auf diesem Server, nur für dein Konto sichtbar.")
    st.markdown("SmartResume macht aus deinem Lebenslauf und einer Stellenanzeige eine passende Bewerbung: "
                "Deckblatt, Anschreiben und Lebenslauf – fertig als PDF, meist in unter einer Minute.")
    st.markdown(f"Wir richten jetzt in ein paar Schritten alles ein – dauert etwa fünf Minuten. {where} "
                "Du kannst jederzeit abbrechen und später weitermachen.")


def _import_cv(f) -> None:
    data = f.getvalue()
    text = cv_import.extract_text(f.name, data)
    st.session_state.photo_candidates = cv_import.extract_photo_candidates(f.name, data)
    db.save_profile(uid(), cv_text=text, cv_filename=f.name)
    incoming, skipped = cv_parse.parse_cv(text, f.name)
    base = normalize_profile(db.get_profile(uid())["data"])
    has_data = bool(base["experience"] or base["education"])
    merged = cv_import.merge_profiles(base, incoming) if has_data else incoming
    merged["writing_style"], merged["design"] = base["writing_style"], base["design"]
    db.save_profile(uid(), data=merged)
    _profile_changed()
    st.session_state.wz_rev = st.session_state.get("wz_rev", 0) + 1     # Felder neu vorbelegen
    st.session_state.pop("wz_station", None)
    found = ", ".join(_count(n, one, many) for n, one, many in (
        (len(incoming["experience"]), "Station", "Stationen"), (len(incoming["education"]), "Ausbildung", "Ausbildungen"),
        (sum(len(s["items"]) for s in incoming["skills"]), "Kenntnis", "Kenntnisse")))
    st.session_state.wz_flash = (f"**Lebenslauf übernommen:** {found}. Prüf kurz die Angaben unten."
                                 + (f" Nicht übernommen: {', '.join(skipped)}." if skipped else ""))


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _cv() -> None:
    stored = db.get_profile(uid())
    d = normalize_profile(stored["data"])
    st.markdown("Lade deinen vorhandenen Lebenslauf hoch (PDF, Word oder Text). SmartResume liest ihn aus und legt "
                "daraus dein Profil an: Kontaktdaten, Werdegang, Ausbildung, Kenntnisse und Sprachen.")
    if stored["cv_text"]:
        st.success(f"Schon übernommen: **{stored['cv_filename']}** → "
                   f"{_count(len(d['experience']), 'Station', 'Stationen')}, "
                   f"{_count(len(d['education']), 'Ausbildung', 'Ausbildungen')}. Nur nötig, wenn du einen neueren Lebenslauf hast.",
                   icon=":material/check_circle:")
    f = st.file_uploader("Lebenslauf (PDF, DOCX oder TXT)", type=["pdf", "docx", "txt"], key="wz_cv",
                         max_upload_size=10)
    if f is not None and st.button("Auslesen und Profil anlegen", type="primary", key="wz_cv_run",
                                   icon=":material/document_scanner:"):
        try:
            with st.spinner("Lebenslauf wird ausgelesen …"):
                _import_cv(f)
            _go("complete")
            st.rerun()
        except cv_import.CVImportError as e:
            st.error(str(e), icon=":material/error:")
    st.caption("Ausgelesen wird direkt auf deinem PC, ohne KI. Etwas falsch zugeordnet? Unter **Mein Profil** kannst "
               "du später auch mit KI auslesen lassen – das ist bei ausgefallenen Layouts genauer.")
    with st.expander("Ich habe schon eine SmartResume-Sicherung (ZIP)", icon=":material/restore:"):
        from .settings_page import restore_panel
        if restore_panel():
            _profile_changed()
            st.session_state.wz_flash = ("**Sicherung wiederhergestellt.** KI-Keys und Passwörter sind darin "
                                         "nicht enthalten – richte sie hier kurz neu ein.")
            ids = [s[0] for s in steps()]
            _go("ai" if "ai" in ids else "done")
            st.rerun()


def _pick(label: str, options: list[str], value: str | None, key: str, **kw) -> str | None:
    return st.pills(label, options, default=value, key=key, **kw)


def _complete() -> None:
    stored = db.get_profile(uid())
    d = normalize_profile(stored["data"])
    new = normalize_profile(stored["data"])
    k = f"wz{st.session_state.get('wz_rev', 0)}_"
    st.markdown("Das hier braucht jede Bewerbung. Was im Lebenslauf stand, ist schon eingetragen – bitte kurz "
                "prüfen. Mit * markierte Felder sind Pflicht.")

    p, dp = new["personal"], d["personal"]
    c1, c2 = st.columns(2)
    p["first_name"] = c1.text_input("Vorname *", dp["first_name"], key=k + "first").strip()
    p["last_name"] = c2.text_input("Nachname *", dp["last_name"], key=k + "last").strip()
    p["email"] = c1.text_input("E-Mail *", dp["email"], key=k + "email").strip()
    p["phone"] = c2.text_input("Telefon *", dp["phone"], key=k + "phone").strip()
    p["street"] = c1.text_input("Straße & Nr.", dp["street"], key=k + "street").strip()
    p["zip_city"] = c2.text_input("PLZ & Ort", dp["zip_city"], key=k + "zip", placeholder="z. B. 50667 Köln").strip()
    p["name"] = " ".join(x for x in (p["first_name"], p["last_name"]) if x)

    dl = dp["driving_license"]
    dl_pick = "Keinen" if dl == "Nein" else dl if dl in DL_CHOICES else "Andere" if dl else None
    c1, c2 = st.columns(2)
    with c1:
        choice = _pick("Führerschein *", DL_CHOICES, dl_pick, k + "dl",
                       help="Steht oft nicht im Lebenslauf. Wird nur genannt, wenn die Stelle danach fragt.")
    if choice == "Andere":
        p["driving_license"] = c2.text_input("Welche Klasse(n)? *", "" if dl in ("Nein", "Klasse B") else dl,
                                             key=k + "dl_class", placeholder="z. B. BE, C1, A2").strip()
    else:
        p["driving_license"] = {"Keinen": "Nein", "Klasse B": "Klasse B"}.get(choice or "", "")

    av = d["preferences"]["availability"]
    if av.lower() in ("ab sofort", "sofort"):
        av = "sofort"
    av_pick = av if av in AVAIL_CHOICES[:2] else "ab Datum" if av else None
    c1, c2 = st.columns(2)
    with c1:
        av_choice = _pick("Verfügbar ab", AVAIL_CHOICES, av_pick, k + "avail")
    if av_choice == "ab Datum":
        new["preferences"]["availability"] = c2.text_input(
            "Ab wann?", "" if av in AVAIL_CHOICES else av, key=k + "avail_date", placeholder="z. B. 01.03.2027").strip()
    else:
        new["preferences"]["availability"] = av_choice or ""

    # Ohne Lebenslauf: eine Station direkt hier (mehr unter „Mein Profil“)
    if not (d["experience"] or d["education"]):
        st.session_state.wz_station = True
    if st.session_state.get("wz_station"):
        st.markdown("**Deine letzte Station** *")
        st.caption("Mindestens eine Berufserfahrung oder Ausbildung. Weitere trägst du später unter "
                   "**Mein Profil → Werdegang** ein.")
        old = (d["experience"] or [{}])[0] if d["experience"] else (d["education"] or [{}])[0]
        kind = _pick("Art", ["Berufserfahrung", "Ausbildung / Studium"],
                     "Ausbildung / Studium" if d["education"] and not d["experience"] else "Berufserfahrung",
                     k + "st_kind", label_visibility="collapsed")
        edu = kind == "Ausbildung / Studium"
        c1, c2 = st.columns(2)
        where = c1.text_input("Schule / Hochschule *" if edu else "Firma *",
                              old.get("institution") or old.get("company") or "", key=k + "st_where").strip()
        what = c2.text_input("Abschluss *" if edu else "Position *", old.get("degree") or old.get("role") or "",
                             key=k + "st_what").strip()
        start = c1.text_input("Von", old.get("start", ""), key=k + "st_start", placeholder="MM/JJJJ").strip()
        end = c2.text_input("Bis", old.get("end", ""), key=k + "st_end", placeholder="MM/JJJJ oder heute").strip()
        if where and what:
            if edu:
                new["education"] = [{"institution": where, "degree": what, "start": start, "end": end,
                                     "location": "", "details": ""}]
                new["experience"] = []
            else:
                new["experience"] = [{"company": where, "role": what, "start": start, "end": end,
                                      "location": "", "bullets": []}]
                new["education"] = []
        else:
            new["experience"], new["education"] = [], []

    new = normalize_profile(new)
    if new != normalize_profile(stored["data"]):       # sofort speichern, wie auf „Mein Profil“
        db.save_profile(uid(), data=new)
        _profile_changed()
    missing = is_profile_usable(new)
    if missing:
        st.caption(":orange[:material/error: Noch offen:] " + ", ".join(missing))
    st.session_state.wz_missing = missing
    st.caption("Gehalt, Wochenstunden und Schreibstil sind freiwillig – die findest du unter "
               "**Mein Profil → Wünsche & Stil**.")


def _ai() -> None:
    from .onboarding import mark_ai_seen
    from .setup_page import ai_panel
    st.markdown("Du hast drei Wege – alle kostenlos. Du kannst jederzeit unter **KI einrichten** wechseln.")
    ai_panel()
    mark_ai_seen()


def _extras() -> None:
    from .profile_page import photo, signature
    st.markdown("Beides ist freiwillig. Ein freundliches, aktuelles Foto wirkt – die Unterschrift steht unter dem "
                "Anschreiben.")
    stored = db.get_profile(uid())
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("**Bewerbungsfoto**")
        photo(stored, compact=True)
    with c2:
        st.markdown("**Unterschrift**")
        signature(stored, stacked=True)


def _mail() -> None:
    from .settings_page import mail_section
    st.markdown("Freiwillig: Verbinde dein Postfach, dann verschickst du Bewerbungen mit einem Klick – mit PDF im "
                "Anhang, von deiner eigenen Adresse. Geht auch später unter **Einstellungen**.")
    mail_section(db.get_user_settings(uid()))


def _done() -> None:
    st.markdown("**So entsteht eine Bewerbung:** Unter **Neue Bewerbung** den Text einer Stellenanzeige einfügen "
                "(oder den Link probieren – klappt nicht bei jeder Jobbörse). Die KI schreibt die Texte, Firmen, "
                "Zeiträume und Abschlüsse kommen unverändert aus deinem Profil. Ein Qualitäts-Check prüft auf "
                "Übertreibungen. Du liest drüber, und das PDF ist fertig. Unter **Meine Bewerbungen** siehst du, wo "
                "du dich beworben hast.")
    if auth.local_mode():
        st.markdown("**Deine Daten bleiben auf diesem PC.** Wird Windows neu installiert oder der PC gewechselt, "
                    "ist ohne Sicherung alles weg – unter **Einstellungen → Daten & Sicherung** lädst du alles mit "
                    "einem Klick als ZIP-Datei herunter, z. B. auf einen USB-Stick.")
    else:
        st.markdown("**Deine Daten** liegen auf diesem Server, nur für dein Konto sichtbar. Unter **Einstellungen → "
                    "Daten & Sicherung** kannst du jederzeit alles als ZIP-Datei herunterladen.")
    missing = is_profile_usable(db.get_profile(uid())["data"])
    if missing:
        st.warning("Für die erste Bewerbung fehlt noch: " + ", ".join(missing), icon=":material/error:")


_BODY = {"welcome": _welcome, "cv": _cv, "complete": _complete, "ai": _ai, "extras": _extras, "mail": _mail,
         "done": _done}


# ── Rahmen ────────────────────────────────────────────────────────────────
_CSS = f"""<style>
  .st-key-tutorial {{ max-width: 780px; margin: 0.5rem auto 0; gap: 1rem; }}
  .tut-art {{ margin-top: 1.25rem; }}
  .tut-art svg {{ width: 100%; max-width: 250px; height: auto; display: block; margin: 0 auto; }}
  .tut-title {{ font-size: 1.5rem; font-weight: 600; color: {PETROL_DARK}; text-align: center;
               margin: 0 0 0.6rem; letter-spacing: -0.01em; }}
  .st-key-tutorial_skip {{ padding-top: 0.55rem; }}
  .st-key-tutorial_skip button {{ min-height: 0; padding: 0; }}
  .wz-steps {{ display: flex; gap: 0.25rem; align-items: center; flex-wrap: wrap; }}
  .wz-step {{ display: flex; align-items: center; gap: 0.35rem; font-size: 0.82rem; color: #5B6770; }}
  .wz-dot {{ width: 1.35rem; height: 1.35rem; border-radius: 50%; display: inline-flex; align-items: center;
            justify-content: center; font-size: 0.72rem; font-weight: 600; border: 1.5px solid #B8C4C8;
            background: #fff; }}
  .wz-step.done .wz-dot {{ background: {PETROL}; border-color: {PETROL}; color: #fff; }}
  .wz-step.now {{ color: {PETROL_DARK}; font-weight: 600; }}
  .wz-step.now .wz-dot {{ border-color: {PETROL}; color: {PETROL}; box-shadow: 0 0 0 3px rgba(15, 95, 110, .15); }}
  .wz-line {{ width: 0.55rem; height: 1.5px; background: #C9D3D6; }}
  .st-key-tutorial_nav {{ margin-top: 0.75rem; padding-top: 1.25rem; border-top: 1px solid #E3EAEC; }}
  @media (max-width: 700px) {{ .wz-step span.lbl {{ display: none; }} }}
</style>"""


def _stepper(items: list, i: int) -> str:
    parts = []
    for j, (_, short, _, _) in enumerate(items):
        cls = "done" if j < i else "now" if j == i else ""
        if j:
            parts.append('<span class="wz-line"></span>')
        parts.append(f'<span class="wz-step {cls}"><span class="wz-dot">{"✓" if j < i else j + 1}</span>'
                     f'<span class="lbl">{short}</span></span>')
    return f'<div class="wz-steps" aria-label="Schritt {i + 1} von {len(items)}">{"".join(parts)}</div>'


def render() -> None:
    st.session_state.tutorial_open = True      # bleibt offen, auch wenn eine Sicherung „tutorial_seen“ setzt
    items = steps()
    ids = [s[0] for s in items]
    step = _current(ids)
    i = ids.index(step)
    _, _, pose, title = items[i]
    st.markdown(_CSS, unsafe_allow_html=True)
    with st.container(key="tutorial"):
        c1, c2 = st.columns([5.6, 1.2], vertical_alignment="center")
        c1.markdown(_stepper(items, i), unsafe_allow_html=True)
        if step not in ("welcome", "done"):
            with c2.container(horizontal=True, horizontal_alignment="right", key="tutorial_skip"):
                st.button("Später", key="tut_skip", type="tertiary", on_click=_close,
                          help="Abbrechen und später weitermachen – über „Einrichtung fortsetzen“ in der Leiste „Erste Schritte“.")
        st.markdown(f'<div class="tut-art">{mascot(pose)}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="tut-title">{title}</div>', unsafe_allow_html=True)
        if flash := st.session_state.pop("wz_flash", None):
            st.success(flash, icon=":material/check_circle:")
        _BODY[step]()
        _nav(ids, i)


def _nav(ids: list[str], i: int) -> None:
    step = ids[i]
    nxt = ids[min(i + 1, len(ids) - 1)]
    with st.container(horizontal=True, horizontal_alignment="distribute", key="tutorial_nav"):
        if i:
            st.button("Zurück", key="tut_back", on_click=_go, args=(ids[i - 1],), icon=":material/arrow_back:")
        else:
            st.button("Später einrichten", key="tut_skip", type="tertiary", on_click=_close)
        with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
            if step == "cv":
                has = bool(db.get_profile(uid())["data"].get("experience")
                           or db.get_profile(uid())["data"].get("education"))
                if not has:
                    st.button("Ohne Lebenslauf weiter", key="tut_no_cv", type="tertiary", on_click=_go,
                              args=(nxt,))
                st.button("Weiter", key="tut_next", type="primary" if has else "secondary", on_click=_go,
                          args=(nxt,), icon=":material/arrow_forward:", icon_position="right", disabled=not has)
            elif step == "complete":
                missing = st.session_state.get("wz_missing")
                if missing:
                    st.button("Später ergänzen", key="tut_later", type="tertiary", on_click=_go, args=(nxt,))
                st.button("Weiter", key="tut_next", type="primary", on_click=_go, args=(nxt,), disabled=bool(missing),
                          icon=":material/arrow_forward:", icon_position="right")
            elif step == "done":
                ready = not is_profile_usable(db.get_profile(uid())["data"])
                if ready:
                    st.button("Erste Bewerbung erstellen", key="tut_done", type="primary", on_click=_close,
                              args=("generate", True), icon=":material/edit_document:")
                else:
                    st.button("Profil vervollständigen", key="tut_done", type="primary", on_click=_close,
                              args=("profile", True), icon=":material/person:")
            else:
                st.button("Los geht's" if step == "welcome" else "Weiter", key="tut_next", type="primary",
                          on_click=_go, args=(nxt,), icon=":material/arrow_forward:", icon_position="right")
