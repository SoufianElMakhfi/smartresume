"""Regelbasierter Qualitäts-Check (kostet keine Tokens).

Prüft, ob der Text übertreibt, unterverkauft oder gegen harte Regeln verstößt.
Ergebnis: Liste von {"level": "error"|"warn", "msg": str, "field": str}.
"""
from __future__ import annotations

import re

from .profile import total_experience_years

INFLATION = [
    "experte", "expertin", "langjährig", "umfassende", "umfassender", "umfangreiche", "tiefgreifend",
    "fundiert", "spezialist", "führend", "perfekt", "herausragend", "exzellent", "einzigartig",
    "weltklasse", "jahrelang", "profi ", "meisterhaft", "absolut sicher", "bestens",
]
WEAK = [
    "leider", "obwohl ich keine", "obwohl ich kein", "trotz fehlender", "ich hoffe", "ich würde mich sehr freuen",
    "ich traue mir zu", "ich glaube, dass ich", "vielleicht", "eventuell", "nicht viel erfahrung",
    "wenig erfahrung", "nur wenig", "bin mir nicht sicher", "auch wenn ich noch", " zwar ",
]
FLOSKELN = [
    "hiermit bewerbe ich mich", "mit großem interesse", "hochmotiviert", "leidenschaft", "ich brenne für",
    "dynamisches team", "spannende herausforderung", "teamplayer", "zielorientiert", "proaktiv",
    "innovative lösungen", "hands-on", "ich bin teamfähig", "kommunikationsstark",
]
SALARY_RE = re.compile(r"gehalt|brutto|netto|vergütung|\bk€|€\s*(?:pro|im)\s*(?:jahr|monat)", re.IGNORECASE)
YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*jahre?n?\b", re.IGNORECASE)
NUMBER_RE = re.compile(r"(?<![\w./])(\d+(?:[.,]\d+)?)(?:\s?(%|\+))?")
PLACEHOLDER_RE = re.compile(r"\[[^\]]{2,}\]|\{\{|XXX|<[^>]+>")


FORBIDDEN_INFLATION = {"experte", "expertin", "langjährig", "umfassende", "umfassender", "tiefgreifend", "fundiert",
                       "spezialist", "führend"}


def _sentences(text: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", text or "") if len(x.strip().split()) >= 4]


def _repeated_sentence(text: str) -> str | None:
    """Zwei Sätze, die fast dasselbe sagen (≥ 60 % gleiche Wörter) – wirkt unaufmerksam."""
    sents = _sentences(text)
    for i, a in enumerate(sents):
        wa = set(re.findall(r"\w{3,}", a.lower()))
        for b in sents[i + 1:]:
            wb = set(re.findall(r"\w{3,}", b.lower()))
            if wa and wb and len(wa & wb) / min(len(wa), len(wb)) >= 0.6:
                return b
    return None


def _norm_num(s: str) -> str:
    return s.replace(".", "").replace(",", "")


def _cover_text(cl: dict) -> str:
    return "\n".join(cl.get(k, "") for k in ("p1", "p2", "p3", "p4"))


# Erfundene Kenntnisse: Begriffe aus der Anzeige, die das Profil NICHT belegt, darf das Anschreiben nicht als
# vorhanden darstellen. Nur Substantive/Kürzel zählen (Adjektive wie „lösungsorientiert“ sind Arbeitsweise, kein Fakt).
_GENERIC_NOUNS = {
    "umgang", "kenntnis", "kenntnisse", "erfahrung", "erfahrungen", "berufserfahrung", "ausbildung", "studium",
    "auftreten", "vorteil", "aufgabe", "aufgaben", "profil", "bereich", "team", "teams", "abstimmung", "arbeit",
    "arbeitsweise", "fähigkeit", "fähigkeiten", "sprache", "sprachen", "wort", "schrift", "zeitpunkt", "stelle",
    "position", "unternehmen", "firma", "kunde", "kunden", "tätigkeit", "tätigkeiten", "praxis", "verantwortung",
    "system", "systeme", "tool", "tools", "einsatz", "bearbeitung", "erstellung", "pflege", "betreuung", "m/w/d",
}
_NEGATION_RE = re.compile(
    r"\bnicht\b|\bkein\w*|einarbeit|einzuarbeiten|einstieg|erlern|zu lernen|kennenlernen|kennenzulernen|"
    r"vertraut (?:zu )?machen|aneign|anzueignen|freue mich|möchte|würde|künftig|zukünftig|ausbauen|vertiefen",
    re.IGNORECASE)
_FIRST_PERSON_RE = re.compile(r"\b(ich|mein\w*|mir|mich)\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9]*")


def _stem(w: str) -> str:
    w = w.lower()
    for suf in ("en", "er", "es", "e", "n", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _word_matches(word: str, term: str) -> bool:
    """„Angeboten“ ~ „Angebote“, „Datenpflege“ ~ „Pflege“, „SAP-Kenntnisse“ ~ „SAP“ (Bindestrich trennt vorher)."""
    if term.isupper():                      # Kürzel: nur exakt (sonst passt „sap“ in „Saphir“)
        return word == term
    w, t = _stem(word), _stem(term)
    return w == t or (len(t) >= 5 and (w.startswith(t) or w.endswith(t)))


def _candidate_terms(term: str) -> list[str]:
    out = []
    for tok in _WORD_RE.findall(term or ""):
        if tok.isupper() and 2 <= len(tok) <= 6:
            out.append(tok)
        elif tok[0].isupper() and len(tok) >= 4 and tok.lower() not in _GENERIC_NOUNS:
            out.append(tok)
    return out


def unsupported_claims(letter: str, keywords: list[dict], job_text: str, source: str) -> list[tuple[str, str]]:
    """(Begriff, Satz) für jeden Satz, in dem das Anschreiben eine im Profil fehlende Kenntnis als vorhanden darstellt.
    Kandidaten: Stichwörter ohne Profilbeleg + Tool-Kürzel der Anzeige (SAP, ERP, CRM …), die im Profil nicht stehen."""
    cands: list[str] = []
    for k in keywords or []:
        if not k.get("profile"):
            cands += _candidate_terms(k.get("term", ""))
    cands += [t for t in re.findall(r"\b[A-ZÄÖÜ]{2,6}\b", job_text or "") if t not in ("GMBH", "AG", "KG")]
    src_words = _WORD_RE.findall(source or "")
    seen, terms = set(), []
    for c in cands:
        if c.lower() in seen or any(_word_matches(w, c) for w in src_words):
            continue                         # schon geprüft oder doch im Profil belegt
        seen.add(c.lower())
        terms.append(c)
    hits = []
    for sent in re.split(r"(?<=[.!?;])\s+", letter or ""):
        if not _FIRST_PERSON_RE.search(sent) or _NEGATION_RE.search(sent):
            continue
        words = _WORD_RE.findall(sent)
        for t in terms:
            if any(_word_matches(w, t) for w in words):
                hits.append((t, sent.strip()))
    return hits


def check_application(structured: dict, profile: dict, job_text: str = "", extra_info: str = "",
                      max_bullet_chars: int = 80) -> list[dict]:
    findings: list[dict] = []

    def add(level, msg, field="cover_letter"):
        findings.append({"level": level, "msg": msg, "field": field})

    cl = structured.get("cover_letter", {})
    letter = _cover_text(cl)
    summary = structured.get("summary", "")
    full = f"{summary}\n{letter}"
    low = full.lower()

    # 1) Übertreibung
    for w in INFLATION:
        if w in low:
            # Wo steht es? Sonst sucht die automatische Korrektur nur im Anschreiben (Live-Test 12/2026)
            where = " (im Text „Über mich“)" if w in summary.lower() and w not in letter.lower() else ""
            if w.strip() in FORBIDDEN_INFLATION:   # im Prompt ausdrücklich verboten → automatische Korrektur
                add("error", f"Übertreibung{where}: „{w.strip()}“ – klingt nach mehr Erfahrung, als das Profil belegt.")
            else:
                add("warn", f"Mögliche Übertreibung{where}: „{w.strip()}“ – nur verwenden, wenn das Profil es klar "
                            "belegt.")
    years_have = total_experience_years(profile)
    for m in YEARS_RE.finditer(full):
        claimed = int(m.group(1))
        if claimed > max(years_have + 0.5, 1):
            add("error", f"Behauptet {claimed} Jahre Erfahrung, Profil belegt ca. {years_have:g} Jahre insgesamt.")

    # 2) Unterverkaufen
    for w in WEAK:
        if w in low:
            add("warn", f"Schwächt den Bewerber: „{w}“ – selbstbewusster formulieren.")

    rep = _repeated_sentence(letter)
    if rep:
        add("error", f"Wiederholung: „{rep[:70]}…“ sagt fast dasselbe wie ein Satz davor.")

    # 3) Floskeln (global + eigene verbotene Phrasen)
    own = [p.lower() for p in profile.get("writing_style", {}).get("forbidden_phrases", [])]
    for w in FLOSKELN + own:
        if w and w in low:
            add("warn", f"Floskel/verbotene Phrase: „{w}“.")

    # 4) Harte Regeln
    if PLACEHOLDER_RE.search(full):
        add("error", "Platzhalter oder Klammern im Text gefunden.")
    if re.search(r"https?://|www\.", full):
        add("warn", "URL im Fließtext – Links stehen bereits auf dem Deckblatt.")
    job_low = (job_text or "").lower()
    asks_salary = any(k in job_low for k in ("gehaltsvorstellung", "gehaltswunsch", "gehaltsvorstellungen"))
    if SALARY_RE.search(letter) and not asks_salary:
        add("error", "Gehalt erwähnt, obwohl die Anzeige nicht danach fragt.")

    # 5) Zahlen-Faktencheck: jede Zahl muss als eigenständige Zahl im Profil, den
    #    Zusatzangaben oder der Anzeige vorkommen ("20" in "2020" zählt NICHT).
    import json
    src_text = json.dumps(profile, ensure_ascii=False) + " " + (extra_info or "") + " " + (job_text or "")
    known = {_norm_num(x) for x in re.findall(r"\d+(?:[.,]\d+)*", src_text)}
    known |= {str(int(round(total_experience_years(profile))))}
    seen = set()
    for m in NUMBER_RE.finditer(full):
        num = m.group(1)
        if len(_norm_num(num)) < 2 or num in seen:  # Einzelziffern ("2 Projekte") sind meist harmlos
            continue
        seen.add(num)
        if _norm_num(num) not in known:
            add("error", f"Zahl „{num}“ steht weder im Profil noch in der Anzeige – vermutlich erfunden.")

    # 6) Widerspruch: fehlende Kenntnis benannt, aber im selben Satz als erlernt dargestellt
    for sent in re.split(r"(?<=[.!?])\s+", letter):
        s = sent.lower()
        if re.search(r"noch nicht|keine erfahrung|bisher nicht", s) and \
                re.search(r"erschlossen|erlernt|gelernt|eingearbeitet|angeeignet|beherrsche", s):
            add("error", f"Widerspruch – fehlende Kenntnis wird als bereits erlernt dargestellt: „{sent[:90]}…“")
    # 6a) Erfundene Kenntnisse (Begriff aus der Anzeige, im Profil nicht belegt, aber als vorhanden dargestellt)
    from .profile import compact_profile_text
    source = compact_profile_text(profile) + "\n" + (extra_info or "")
    reported = set()
    for term, sent in unsupported_claims(letter, structured.get("keywords") or [], job_text, source):
        if term.lower() not in reported:
            reported.add(term.lower())
            add("error", f"Nicht belegt: „{term}“ wird als vorhandene Kenntnis/Erfahrung dargestellt, steht aber nicht "
                         f"im Profil („{sent[:80]}…“) – streichen oder ehrlich als Lernfeld formulieren.")
    if low.count("gehaltsvorstellung") > 1:
        add("warn", "Gehaltsvorstellung wird doppelt genannt.")

    # 6b) Du/Sie-Mix
    salutation = cl.get("salutation", "")
    du_words = re.findall(r"\b(du|dich|dir|dein\w*|euch|euer\w*|eure\w*|ihr)\b", letter)  # bewusst case-sensitiv
    sie_words = re.findall(r"\b(Sie|Ihnen|Ihr\w*)\b", letter)
    if du_words and (sie_words or salutation.startswith("Sehr geehrte")):
        add("error", f"Du/Sie gemischt („{du_words[0]}“) – Anrede einheitlich halten.")

    # 7) Länge
    words = len(letter.split())
    # Eine Seite: mit voller Empfängeradresse und Unterschrift passen ~190 Wörter (Render-Test), Ziel 140–180
    if words > 185:
        add("warn", f"Anschreiben hat {words} Wörter – passt so nicht sicher auf eine Seite (Ziel 140–180). Auf etwa "
                    "170 Wörter kürzen: Wiederholungen und allgemeine Sätze streichen, konkrete Belege behalten.")
        findings[-1]["fix"] = True
    elif words < (90 if structured.get("employment_type") == "Minijob" else 120) and letter.strip():
        # Kein Fehler, aber automatisch nachbessern lassen (kleine Modelle schreiben oft nur ~100 Wörter)
        add("warn", f"Anschreiben hat nur {words} Wörter – wirkt zu knapp (Ziel 140–180). Ausbauen mit konkreten, "
                    "wahren Details aus dem Profil (Tätigkeiten, Projekte, Ergebnisse, die zur Anzeige passen) – "
                    "keine Floskeln, keine neuen Fakten.")
        findings[-1]["fix"] = True
    for job in structured.get("experience", []):
        for b in job.get("bullets", []):
            if len(b) > max_bullet_chars:
                add("warn", f"Bullet zu lang ({len(b)} Zeichen): „{b[:40]}…“", "experience")
    return findings


def blocking_problems(findings: list[dict]) -> list[str]:
    """Was die automatische Korrektur angeht: Fehler im Anschreiben und Hinweise mit „fix“ (z. B. zu knapp)."""
    return [f["msg"] for f in findings
            if f["field"] == "cover_letter" and (f["level"] == "error" or f.get("fix"))]
