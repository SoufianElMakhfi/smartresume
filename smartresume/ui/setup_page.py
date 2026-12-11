"""KI einrichten (nur Admins): kostenlose API-Keys eintragen, testen, speichern.

Die Keys landen verschlüsselt (Windows-DPAPI, secret.py) in der lokalen .env und gelten
für alle Nutzer dieser Installation. Ohne Key funktioniert die App weiter über den Abo-Modus.
"""
from __future__ import annotations

import streamlit as st

from .. import config, db, llm, local_ai
from ..local_ai import gb_de
from .common import available_models, uid


def _model_choice(env: str) -> None:
    """Kostenpflichtiger Anbieter mit Key: auswählen, welches seiner Modelle die Bewerbungen schreibt
    (dieselbe Einstellung wie „Standardmodell“ unter Einstellungen)."""
    models = [m for m in llm.load_models() if m.get("key_env") == env]
    if not models:
        return
    labels = [m["label"] for m in models]
    notes = {m["label"]: m.get("note", "") for m in models}
    settings = db.get_user_settings(uid())
    current = settings.get("default_model")
    key = f"model_{env}"
    st.session_state[key] = current if current in labels else None    # immer die gespeicherte Wahl zeigen

    def pick():
        s = db.get_user_settings(uid())
        if st.session_state.get(key):
            s["default_model"] = st.session_state[key]
            db.save_user_settings(uid(), s)
            st.toast(f"{st.session_state[key]} schreibt ab jetzt deine Bewerbungen.", icon=":material/check:")

    st.selectbox("Welches Modell soll deine Bewerbungen schreiben?", labels, key=key, on_change=pick,
                 placeholder="Modell auswählen …", format_func=lambda l: f"{l} – {notes[l]}" if notes[l] else l)
    if current in labels:
        st.caption(f":green[:material/check: **{current}** wird verwendet.] Ist es gerade nicht erreichbar, "
                   "springt die App automatisch auf ein anderes eingerichtetes Modell.")
    else:
        now = current if current in [c["label"] for c, _ in available_models()] else None
        st.caption("Noch nicht ausgewählt" + (f" – bisher schreibt **{now}**." if now else "."))


def _test(env: str, key: str) -> tuple[bool, str]:
    cfg = next((m for m in llm.load_models() if m.get("key_env") == env), None)
    if not cfg:
        return False, "Für diesen Anbieter ist kein Modell in der Modellliste eingetragen."
    try:
        llm.complete(cfg, key, "Antworte nur mit dem Wort OK.", "Test", max_tokens=50, temperature=0)
        return True, f"Funktioniert ({cfg['label']})."
    except llm.LLMError as e:
        return False, str(e)


def _provider(p: dict) -> str | None:
    """Zeigt einen Anbieter. Eingefügter Key wird sofort geprüft und gespeichert – kein extra „Speichern“."""
    env = p["env"]
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        status = ":green[:material/check_circle: eingerichtet und aktiv]" if config.is_set(env) \
            else ":gray[noch kein Key]"
        c1.markdown(f"**{p['name']}** {'· kostenlos' if p['free'] else ''}  \n{status}")
        c2.link_button("Key holen", p["url"], use_container_width=True, icon=":material/open_in_new:")
        st.caption(p["how"])
        if not p["free"] and config.is_set(env):
            _model_choice(env)
        if config.set_externally(env):
            st.caption("Dieser Key ist auf dem Server fest hinterlegt und kann hier nicht geändert werden.")
            return None
        c1, c2 = st.columns([2.6, 1.4], vertical_alignment="bottom")
        c1.text_input("API-Key", type="password", key=f"setup_{env}", on_change=_save_key, args=(env,),
                      placeholder="Key hier einfügen – wird sofort geprüft und gespeichert" if not config.is_set(env)
                      else "gespeichert – zum Ändern neuen Key einfügen", label_visibility="collapsed")
        c2.button("Prüfen & speichern", key=f"save_{env}", type="primary", use_container_width=True,
                  on_click=_save_key, args=(env,), icon=":material/check:")
        if config.is_set(env) and st.button("Gespeicherten Key testen", key=f"test_{env}", type="tertiary",
                                            icon=":material/network_check:"):
            ok, msg = _test(env, llm.resolve_key({"key_env": env}))
            st.session_state[f"setup_msg_{env}"] = (ok, msg if ok else f"Test fehlgeschlagen: {msg}")
        ok, msg = st.session_state.get(f"setup_msg_{env}") or (None, "")
        if ok is True:
            st.success(msg, icon=":material/check_circle:")
        elif ok is False:
            st.error(msg, icon=":material/error:")
            if st.session_state.get(f"setup_pending_{env}") and st.button("Trotzdem speichern", key=f"force_{env}",
                         help="Z. B. wenn nur das Tageskontingent gerade aufgebraucht ist."):
                config.save_values({env: st.session_state.pop(f"setup_pending_{env}", "")})
                st.session_state[f"setup_msg_{env}"] = (True, "Gespeichert.")
                st.rerun()
        return None


def _set_default(label: str | None) -> None:
    s = db.get_user_settings(uid())
    if label:
        s["default_model"] = label
    else:
        s.pop("default_model", None)
    db.save_user_settings(uid(), s)


@st.fragment(run_every=1)
def _local_download() -> None:
    """Fortschritt des Modell-Downloads (aktualisiert sich jede Sekunde selbst)."""
    s = local_ai.download_status()
    if s["running"]:
        gb = 2 ** 30
        if s["phase"] == "verify":
            st.progress(1.0, text="Download fertig – Datei wird geprüft …")
        else:
            st.progress(min(s["done"] / s["total"], 1.0),
                        text=f"Lade {local_ai.MODEL['name']} … {gb_de(s['done'] / gb)} von {gb_de(s['total'] / gb)} GB")
        st.button("Abbrechen", key="local_cancel", on_click=local_ai.cancel_download, icon=":material/close:")
    elif s["phase"] == "done" or local_ai.installed():
        _set_default(local_ai.LABEL)
        st.session_state["local_msg"] = (True, "Lokale KI ist eingerichtet und schreibt ab jetzt deine Bewerbungen.")
        st.rerun()
    else:
        st.rerun()                     # Abbruch/Fehler → Abschnitt neu zeichnen


def _local_ai() -> None:
    """Lokale KI auf der eigenen Grafikkarte: einmal aktivieren (Modell laden), danach ohne Key und Internet."""
    with st.container(border=True):
        ready = local_ai.installed()
        st.caption("Die KI läuft direkt auf deiner Grafikkarte: kein Kontingent, kein Internet nötig, deine Daten "
                   "verlassen den PC nicht. Etwa 20–30 Sekunden pro Bewerbung; die Grafikkarte ist nur währenddessen "
                   "belegt und danach wieder frei.")
        ok_hw, hw_text = _hardware()

        if ready:
            st.caption(f":material/memory: {hw_text}" if ok_hw else hw_text)
            settings = db.get_user_settings(uid())
            first = settings.get("default_model") == local_ai.LABEL
            if st.toggle("Lokale KI zuerst verwenden", value=first, key="local_first",
                         help="Aus: Die App nimmt zuerst deine API-Keys und die lokale KI nur als Ausweichlösung."):
                if not first:
                    _set_default(local_ai.LABEL)
            elif first:
                _set_default(None)
            c1, c2 = st.columns(2)
            if c1.button("Lokale KI testen", key="local_test", icon=":material/network_check:",
                         use_container_width=True):
                cfg = next(m for m in llm.load_models() if m.get("provider") == "local")
                with st.spinner("Starte lokale KI (beim ersten Mal bis zu einer Minute) …"):
                    try:
                        llm.complete(cfg, "local", "Antworte nur mit dem Wort OK.", "Test", max_tokens=20,
                                     temperature=0)
                        st.session_state["local_msg"] = (True, "Funktioniert.")
                    except llm.LLMError as e:
                        st.session_state["local_msg"] = (False, f"Test fehlgeschlagen: {e}")
            with c2.popover("Entfernen", icon=":material/delete:", use_container_width=True):
                st.caption(f"Löscht das Modell ({gb_de(local_ai.MODEL['size'] / 2**30)} GB). Du kannst es jederzeit "
                           "neu laden.")
                if st.button("Modell löschen", key="local_remove", type="primary"):
                    local_ai.remove_model()
                    if db.get_user_settings(uid()).get("default_model") == local_ai.LABEL:
                        _set_default(None)
                    st.session_state.pop("local_msg", None)
                    st.rerun()
        elif local_ai.download_status()["running"]:
            _local_download()
        elif not ok_hw:
            st.warning(hw_text, icon=":material/info:")
            if st.button("Erneut prüfen", key="local_recheck", type="tertiary", icon=":material/refresh:"):
                st.session_state.pop("local_hw", None)
                st.rerun()
        else:
            st.caption(f":material/memory: {hw_text}")
            err = local_ai.download_status()["error"]
            if err:
                st.error(err, icon=":material/error:")
            part = local_ai.partial_bytes()
            size_gb = local_ai.MODEL["size"] / 2**30
            label = (f"Fortsetzen ({gb_de(part / 2**30)} von {gb_de(size_gb)} GB geladen)" if part
                     else f"Lokale KI aktivieren (einmalig {gb_de(size_gb)} GB laden)")
            if st.button(label, key="local_start", type="primary", icon=":material/download:"):
                local_ai.start_download()
                st.rerun()
            st.caption(f"Modell: {local_ai.MODEL['name']} von Google (Apache 2.0), geladen von huggingface.co.")
        ok, msg = st.session_state.get("local_msg") or (None, "")
        if ok is True:
            st.success(msg, icon=":material/check_circle:")
        elif ok is False:
            st.error(msg, icon=":material/error:")


def _save_key(env: str) -> None:
    """Callback beim Einfügen (Enter/Verlassen des Felds): testen und bei Erfolg sofort speichern."""
    key = (st.session_state.get(f"setup_{env}") or "").strip()
    st.session_state[f"setup_{env}"] = ""                     # Key nicht im Feld stehen lassen
    if not key:
        return
    ok, msg = _test(env, key)
    if ok:
        config.save_values({env: key})
        st.session_state[f"setup_msg_{env}"] = (True, f"{msg} Gespeichert – die KI arbeitet ab jetzt automatisch.")
    else:
        st.session_state[f"setup_pending_{env}"] = key
        st.session_state[f"setup_msg_{env}"] = (False, f"Key nicht gespeichert: {msg}")


# Einfügen genügt: Nach Strg+V in ein Key-Feld verlässt das Skript das Feld kurz – dann übernimmt Streamlit den
# Wert sofort (sonst erst bei Enter oder Klick woanders), und der Key wird geprüft und gespeichert.
_PASTE_COMMITS = """<script>
(function () {
  var doc = document;
  try { if (window.parent && window.parent.document) doc = window.parent.document; } catch (e) {}
  if (doc.__srPasteCommit) return;
  doc.__srPasteCommit = true;
  doc.addEventListener('paste', function (e) {
    var t = e.target;
    if (t && t.tagName === 'INPUT' && t.type === 'password') setTimeout(function () { t.blur(); }, 80);
  }, true);
})();
</script>"""


def _paste_commits() -> None:
    try:
        st.html(_PASTE_COMMITS, unsafe_allow_javascript=True)
    except TypeError:          # ältere Streamlit-Versionen: Enter bzw. Knopf genügen
        pass


def _hardware() -> tuple[bool, str]:
    """Grafikkarten-Prüfung einmal pro Sitzung (startet llama-server kurz mit --list-devices)."""
    if "local_hw" not in st.session_state:
        with st.spinner("Prüfe Grafikkarte …"):
            st.session_state["local_hw"] = local_ai.hardware_check()
    return st.session_state["local_hw"]


_CARD_CSS = """<style>
  [class*="st-key-ai_card_"] { transition: border-color .15s; }
  [class*="st-key-ai_card_"][class*="_sel"] { border: 2px solid #0F5F6E !important; background: #F6FAFA; }
  [class*="st-key-ai_card_"] > :last-child { margin-top: auto; }   /* Knopf immer unten in der Karte */
  [class*="st-key-ai_card_"][class*="_sel"] button:disabled {
    background: #0F5F6E; color: #FFFFFF; opacity: 1; border-color: #0F5F6E; }
  .st-key-ai_choices { margin-bottom: 0.6rem; }
</style>"""

# Die drei Wege, wie die KI arbeiten kann (Reihenfolge = Anzeige)
_CHOICES = {
    "local": (":material/memory:", "Auf meinem PC",
              "Läuft auf deiner Grafikkarte – ohne Internet, ohne Limit, Daten bleiben bei dir."),
    "key": (":material/key:", "Kostenloser Key",
            "Google Gemini oder Groq: in zwei Minuten eingerichtet, schnell und automatisch."),
    "chat": (":material/content_paste:", "Gemini oder ChatGPT",
             "Mit deinem eigenen Konto, ohne Einrichtung: Auftrag kopieren, im Browser einfügen, Antwort zurück."),
}


def _in_use() -> str:
    """Welcher Weg schreibt gerade die Bewerbungen?"""
    models = available_models()
    if not models:
        return "chat"
    return "local" if models[0][0].get("provider") == "local" else "key"


def _choice_cards(in_use: str, recommended: str) -> None:
    choices = {k: v for k, v in _CHOICES.items() if k != "local" or local_ai.supported()}
    st.session_state.setdefault("ai_choice", in_use if in_use != "chat" else recommended)
    cols = st.columns(len(choices))
    for col, (key, (icon, title, text)) in zip(cols, choices.items()):
        selected = st.session_state["ai_choice"] == key
        with col.container(border=True, key=f"ai_card_{key}{'_sel' if selected else ''}", height="stretch"):
            st.markdown(f"{icon} **{title}**")
            st.caption(text)
            if key == in_use:
                st.markdown(":green[:material/check_circle: In Benutzung]")
            elif key == recommended:
                st.markdown(":blue[:material/thumb_up: Empfohlen für deinen PC]")
            elif key == "local" and not _hardware()[0]:
                st.markdown(":gray[:material/block: Braucht Grafikkarte ab 8 GB]")
            else:
                st.markdown("&nbsp;")
            if st.button("Ausgewählt" if selected else "Auswählen", key=f"ai_pick_{key}", use_container_width=True,
                         type="primary" if selected else "secondary", disabled=selected):
                st.session_state["ai_choice"] = key
                st.rerun()


def _key_panel() -> None:
    st.caption("Ein Key reicht – mit zwei oder drei springt die App automatisch um, wenn ein Kontingent leer ist. "
               "Die Keys bleiben auf diesem PC, verschlüsselt und nur mit deinem Windows-Konto lesbar.")
    for p in [p for p in config.PROVIDERS if p["free"]]:
        _provider(p)
    paid = [p for p in config.PROVIDERS if not p["free"]]           # Claude zuerst
    with st.expander("Kostenpflichtige Anbieter (Claude & Co., optional)",
                     expanded=any(config.is_set(p["env"]) for p in paid)):
        for p in paid:
            _provider(p)
    removable = [p for p in config.PROVIDERS if config.is_set(p["env"]) and not config.set_externally(p["env"])]
    if removable:
        with st.popover("Key entfernen", icon=":material/delete:"):
            for p in removable:
                if st.button(p["name"], key=f"rm_{p['env']}", use_container_width=True):
                    config.save_values({p["env"]: ""})
                    st.rerun()
    st.caption("Hinweis: Bei kostenlosen Angeboten können Anbieter Eingaben zum Training nutzen – die Aufträge "
               "enthalten Lebenslaufdaten.")


def _chat_panel(in_use: str) -> None:
    with st.container(border=True):
        st.markdown("So funktioniert's – nichts einzurichten:")
        st.markdown("1. SmartResume stellt den kompletten Auftrag zusammen (Profil + Stellenanzeige + Regeln).\n"
                    "2. Ein Klick kopiert ihn und öffnet Gemini oder ChatGPT im Browser – dort einfügen und absenden.\n"
                    "3. Die Antwort zurückkopieren – SmartResume prüft sie und erstellt das PDF.")
        st.caption("Es gelten die Bedingungen deines Kontos bei Google bzw. OpenAI. SmartResume überträgt hier selbst "
                   "nichts.")
        if in_use != "chat":
            st.info("Du hast schon eine automatische KI eingerichtet. Kopieren & Einfügen springt trotzdem ein, "
                    "wenn sie einmal nicht erreichbar ist.", icon=":material/info:")


def render() -> None:
    st.title("KI einrichten")
    st.write("Wähle, wie die KI deine Bewerbungen schreibt. Du kannst jederzeit wechseln.")
    ai_panel()


def ai_panel() -> None:
    """Die drei Wege samt Einrichtung (Seite „KI einrichten“ und Einrichtungs-Assistent)."""
    _paste_commits()
    in_use = _in_use()
    recommended = "key"
    if local_ai.supported() and _hardware()[0]:
        recommended = "local"
    st.markdown(_CARD_CSS, unsafe_allow_html=True)
    with st.container(key="ai_choices"):
        _choice_cards(in_use, recommended)
    choice = st.session_state["ai_choice"]
    st.subheader(_CHOICES[choice][1])
    if choice == "local":
        _local_ai()
    elif choice == "key":
        _key_panel()
    else:
        _chat_panel(in_use)
