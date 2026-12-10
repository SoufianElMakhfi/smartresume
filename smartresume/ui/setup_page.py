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
    if not local_ai.supported():
        return
    with st.container(border=True):
        ready = local_ai.installed()
        status = ":green[:material/check_circle: eingerichtet und aktiv]" if ready else ":gray[nicht aktiviert]"
        st.markdown(f"**Lokale KI – auf diesem PC** · kostenlos, ohne Key  \n{status}")
        st.caption("Schreibt deine Bewerbungen direkt auf deiner Grafikkarte: kein Kontingent, kein Internet nötig, "
                   "deine Daten verlassen den PC nicht. Braucht eine Grafikkarte mit mindestens 8 GB "
                   "(z. B. RTX 3060). Etwa 20–30 Sekunden pro Bewerbung; die Grafikkarte ist nur währenddessen belegt.")
        if "local_hw" not in st.session_state:
            with st.spinner("Prüfe Grafikkarte …"):
                st.session_state["local_hw"] = local_ai.hardware_check()
        ok_hw, hw_text = st.session_state["local_hw"]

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


def render() -> None:
    st.title("KI einrichten")
    _paste_commits()
    st.write("Mit einem **kostenlosen** API-Key schreibt die KI deine Bewerbungen automatisch. "
             "Ein Key reicht – mit zwei oder drei springt die App automatisch um, wenn ein Kontingent leer ist.")
    st.caption("Ohne Key funktioniert SmartResume trotzdem: dann über dein Gemini- oder ChatGPT-Konto per "
               "Kopieren & Einfügen. Die Keys bleiben auf diesem PC – verschlüsselt und nur mit deinem Windows-Konto lesbar.")

    _local_ai()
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
