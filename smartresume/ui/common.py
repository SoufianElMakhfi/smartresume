"""Gemeinsame UI-Helfer: Nutzer, Modellwahl, Limits, Abo-Modus (Kopieren & Einfügen)."""
from __future__ import annotations

import hashlib
import json

import streamlit as st
import streamlit.components.v1 as components

from .. import auth, bridge, db, llm
from ..branding import load_branding


def branding() -> dict:
    if "branding" not in st.session_state:
        st.session_state.branding = load_branding()
    return st.session_state.branding


def report_url(subject: str, body: str = "") -> str:
    """mailto-Link an den Support (Problem melden, KI-Inhalt melden). Leer, wenn keine Support-Adresse gesetzt ist."""
    import platform
    from urllib.parse import quote

    from .. import __version__
    to = branding().get("support_email") or ""
    if not to:
        return ""
    info = f"\n\n---\n{branding()['app_name']} {__version__} · Windows {platform.version()}"
    return f"mailto:{to}?subject={quote(subject)}&body={quote(body + info)}"


def user() -> dict | None:
    return st.session_state.get("user")


def uid() -> int:
    return st.session_state.user["id"]


def go(page: str, **state) -> None:
    st.session_state.page = page
    for k, v in state.items():
        st.session_state[k] = v
    st.rerun()


def available_models() -> list[tuple[dict, str]]:
    """[(cfg, api_key)] – nur Modelle, für die auf dem Server ein Key hinterlegt ist (.env)."""
    out = []
    for cfg in llm.load_models():
        k = llm.resolve_key(cfg)
        if k:
            out.append((cfg, k))
    return out


def current_model(key: str = "model_label"):
    """Gewähltes Modell (cfg, api_key) ohne Auswahlfeld – z. B. wenn das Feld erst weiter unten steht. None ohne KI."""
    models = available_models()
    if not models:
        return None
    labels = [m[0]["label"] for m in models]
    if key not in st.session_state or st.session_state[key] not in labels:
        settings = db.get_user_settings(uid())
        preferred = settings.get("default_model") or branding().get("default_model") or labels[0]
        st.session_state[key] = preferred if preferred in labels else labels[0]
    return models[labels.index(st.session_state[key])]


def model_picker(key: str = "model_label", label: str = "KI-Modell", help_text: str = ""):
    """Selectbox mit verfügbaren Modellen. Gibt (cfg, api_key) zurück – oder None, wenn keine
    KI-API eingerichtet ist (dann greift der Abo-Modus per Kopieren & Einfügen)."""
    if current_model(key) is None:
        return None
    models = available_models()
    labels = [m[0]["label"] for m in models]

    def fmt(lbl):
        cfg = models[labels.index(lbl)][0]
        return f"{lbl} – {cfg['note']}" if cfg.get("note") else lbl

    choice = st.selectbox(label, labels, key=key, format_func=fmt, help=help_text or None)
    return models[labels.index(choice)]


BACKUP_DAYS = 30          # danach erinnert die App an eine neue Sicherung
DATA_TAB = "Daten & Sicherung"


def backup_age() -> int | None:
    """Tage seit der letzten heruntergeladenen Sicherung – None, wenn noch nie gesichert."""
    from datetime import date
    last = db.get_user_settings(uid()).get("last_backup")
    try:
        return (date.today() - date.fromisoformat(last)).days if last else None
    except ValueError:
        return None


def backup_due() -> bool:
    """Lokal: Gibt es etwas zu verlieren, und ist die letzte Sicherung zu alt (oder nie gemacht)?"""
    if not auth.local_mode():
        return False                      # Server: Daten liegen auf dem Server, Sicherung macht der Betreiber
    has_data = bool(db.list_applications(uid())) or bool(db.get_profile(uid())["data"].get("experience"))
    age = backup_age()
    return has_data and (age is None or age > BACKUP_DAYS)


def mark_backup() -> None:
    from datetime import date
    s = db.get_user_settings(uid())
    s["last_backup"] = date.today().isoformat()
    db.save_user_settings(uid(), s)


def backup_hint() -> None:
    """Hinweis mit Knopf: Daten liegen nur auf diesem PC – jetzt sichern."""
    if not backup_due():
        return
    age = backup_age()
    when = "Du hast noch keine Sicherung gemacht." if age is None else f"Deine letzte Sicherung ist {age} Tage alt."
    with st.container(border=True, key="backup_hint"):
        st.markdown(f":orange[:material/save:] **Deine Daten liegen nur auf diesem PC.** {when} Wird Windows neu "
                    "installiert oder der PC gewechselt, sind Profil und Bewerbungen sonst weg – mit einer "
                    "Sicherung (ZIP-Datei) holst du alles zurück.")
        if st.button("Jetzt sichern", key="backup_hint_go", icon=":material/inventory_2:"):
            go("settings", settings_tab=DATA_TAB)


def check_limit() -> str | None:
    limit = int(branding().get("daily_limit_per_user") or 0)
    if limit and db.generations_today(uid()) >= limit:
        return f"Das Tageslimit von {limit} KI-Bewerbungen ist erreicht."
    return None


def record_usage(kind: str, cfg: dict, tokens: int) -> None:
    db.log_usage(uid(), kind, cfg.get("model", ""), tokens)


def fmt_tokens(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def show_findings(findings: list[dict]) -> None:
    errors = [f for f in findings if f["level"] == "error"]
    warns = [f for f in findings if f["level"] == "warn"]
    if not findings:
        st.success("Qualitäts-Check: keine Auffälligkeiten – nicht übertrieben, nicht zu schwach.", icon=":material/check_circle:")
        return
    for f in errors:
        st.error(f["msg"], icon=":material/block:")
    for f in warns:
        st.warning(f["msg"], icon=":material/warning:")


def fallback_chain(picked) -> list[tuple[dict, str]]:
    """Gewähltes Modell zuerst, danach alle anderen verfügbaren als Ausweichmodelle."""
    others = [m for m in available_models() if m[0]["label"] != picked[0]["label"]]
    return [picked] + others


def notify_switch(old_cfg: dict, new_cfg: dict, err: Exception) -> None:
    st.info(f"{err} → weiche automatisch auf **{new_cfg['label']}** aus …", icon=":material/sync:")


# ---------------------------------------------------------------------------
# Abo-Modus: Auftrag kopieren → in Gemini/ChatGPT einfügen → Antwort zurück einfügen
# ---------------------------------------------------------------------------
# Material-Symbole (Apache 2.0) als Inline-SVG für die per Skript erzeugten Knöpfe
_SVG_COPY = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -960 960 960" width="18" height="18" '
             'fill="currentColor" aria-hidden="true"><path d="M360-240q-33 0-56.5-23.5T280-320v-480q0-33 '
             '23.5-56.5T360-880h360q33 0 56.5 23.5T800-800v480q0 33-23.5 56.5T720-240H360Zm0-80h360v-480H360v480Z'
             'M200-80q-33 0-56.5-23.5T120-160v-560h80v560h440v80H200Z"/></svg>')
_SVG_CHECK = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -960 960 960" width="18" height="18" '
              'fill="currentColor" aria-hidden="true"><path d="M382-240 154-468l57-57 171 171 367-367 57 57-424 '
              '424Z"/></svg>')


def _copy_buttons_html(prompt: str) -> str:
    """HTML+Skript für die Kopieren-Knöpfe.
    Wichtig: Im Skript darf kein „<“ vor einem Buchstaben oder „/“ stehen – Streamlit bereinigt st.html mit
    DOMPurify, und das entfernt jedes Element, dessen Text wie HTML aussieht (dann fehlen die Knöpfe einfach).
    Deshalb steht „<“ in den Daten als \\u003c und im Code als \\x3c."""
    bid = "sr" + hashlib.sha1(prompt.encode()).hexdigest()[:10]
    cfg = json.dumps({"id": bid, "text": prompt, "accent": branding().get("accent_color") or "#0F5F6E",
                      "sites": bridge.CHAT_SITES, "copy": _SVG_COPY, "check": _SVG_CHECK}).replace("<", "\\u003c")
    js = r"""
(function () {
  var c = %s;
  function copy(t) {
    var ok = false;
    try {
      var ta = document.createElement('textarea'); ta.value = t;
      ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta);
      ta.focus(); ta.select(); ok = document.execCommand('copy'); document.body.removeChild(ta);
    } catch (e) {}
    if (!ok && navigator.clipboard) { navigator.clipboard.writeText(t); ok = true; }
    if (!ok) { alert('Kopieren nicht möglich - bitte den Auftrag unter "Auftrag selbst kopieren" markieren.'); }
    return ok;
  }
  function label(b, icon, text) { b.innerHTML = icon + '\x3cspan>' + text + '\x3c/span>'; }
  function build(tries) {
    var box = document.getElementById(c.id);
    if (!box) { if (tries < 50) { setTimeout(function () { build(tries + 1); }, 100); } return; }
    if (box.dataset.ready) { return; }
    box.dataset.ready = '1';
    Object.keys(c.sites).forEach(function (name) {
      var b = document.createElement('button');
      var text = 'Kopieren und ' + name + ' öffnen';
      label(b, c.copy, text);
      b.style.cssText = 'flex:1;min-width:200px;display:flex;align-items:center;justify-content:center;gap:.5rem;' +
                        'padding:.6rem 1rem;border:0;border-radius:.5rem;font:inherit;font-size:.95rem;' +
                        'background:' + c.accent + ';color:#fff;cursor:pointer';
      b.addEventListener('click', function () {
        if (copy(c.text)) {
          label(b, c.check, 'Kopiert – im Chat mit Strg+V einfügen');
          setTimeout(function () { label(b, c.copy, text); }, 4000);
        }
        window.open(c.sites[name], '_blank');
      });
      box.appendChild(b);
    });
  }
  build(0);
})();
""" % cfg
    return (f'<div id="{bid}" style="display:flex;gap:.5rem;flex-wrap:wrap;margin:.25rem 0 .5rem"></div>'
            f"<script>{js}</script>")


def _copy_buttons(prompt: str) -> None:
    """Knöpfe, die den Auftrag in die Zwischenablage kopieren und den Chat in einem neuen Tab öffnen.
    Die Knöpfe werden per Skript erzeugt (kein onclick-Attribut nötig)."""
    body = _copy_buttons_html(prompt)
    try:
        st.html(body, unsafe_allow_javascript=True)
    except TypeError:  # ältere Streamlit-Versionen: im iframe
        components.html(body, height=60)


def chat_bridge(prompt: str, key: str, validate=None, submit: str = "Antwort übernehmen") -> dict | None:
    """Abo-Modus für einen KI-Auftrag in zwei Schritten (Auftrag rüber, Antwort zurück). Gibt das geprüfte JSON
    zurück, sobald eine verwertbare Antwort eingefügt und übernommen wurde, sonst None."""
    # Eingefügte Antwort sofort merken (gebunden an genau diesen Auftrag): Streamlit verwirft den Feldinhalt,
    # sobald man den Reiter oder die Seite wechselt – dann stünde man vor einem leeren Feld.
    field, saved = f"bridge_answer_{key}", f"bridge_saved_{key}"
    tag = hashlib.sha1(prompt.encode("utf-8")).hexdigest()
    kept_tag, kept = st.session_state.get(saved) or ("", "")
    has_answer = kept_tag == tag and bool(kept.strip())

    # Wo stehe ich? Eine Zeile, immer sichtbar
    if has_answer:
        st.markdown(":green[:material/check_circle:] **Antwort ist eingefügt** – unten auf „" + submit +
                    "“ klicken.")
    else:
        st.markdown(":orange[:material/hourglass_top:] **Wartet auf die Antwort aus Gemini/ChatGPT**")

    st.markdown("**1 · Auftrag kopieren** – öffnet den Chat; dort mit Strg+V einfügen, abschicken, Antwort "
                "abwarten.")
    _copy_buttons(prompt)
    with st.expander("Auftrag selbst markieren und kopieren", icon=":material/content_copy:"):
        st.code(prompt, language=None, wrap_lines=True)

    st.markdown("**2 · Antwort hier einfügen** – im Chat unter der Antwort aufs Kopieren-Symbol klicken.")

    def _keep():
        st.session_state[saved] = (tag, st.session_state.get(field, ""))
    answer = st.text_area("Antwort aus dem Chat", value=kept if kept_tag == tag else "", height=160, key=field,
                          label_visibility="collapsed", on_change=_keep,
                          placeholder="Hier mit Strg+V einfügen. Bleibt gespeichert, auch wenn du den Reiter "
                                      "wechselst.")
    if not st.button(submit, type="primary", use_container_width=True, icon=":material/check:",
                     key=f"bridge_submit_{key}"):
        return None
    st.session_state[saved] = (tag, answer)
    try:
        data = bridge.parse_answer(answer, validate)
        st.session_state.pop(saved, None)              # übernommen → nicht mehr vorschlagen
        return data
    except ValueError as e:
        st.error(str(e), icon=":material/error:")
        st.markdown("Schreib das hier in **denselben Chat** und füge die neue Antwort ein:")
        st.code(bridge.correction_prompt(str(e)), language=None, wrap_lines=True)
        return None
