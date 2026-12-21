#!/usr/bin/env python3
"""
humanize.py - toglie da una bozza italiana l'impronta della macchina.

Tre passaggi, in quest'ordine:

  1. INVISIBILI   cancella o normalizza i caratteri che una tastiera non
                  produce: zero-width joiner, word joiner, trattini morbidi,
                  BOM, caratteri tag Unicode, spazi indivisibili e stretti.
                  Sopravvivono al copia-incolla e sono la traccia più meccanica
                  di un testo generato.
  2. TIPOGRAFIA   trattino lungo -> virgola, trattino medio -> trattino,
                  virgolette curve -> dritte, puntini -> tre punti,
                  pallino -> trattino.
  3. LESSICO      sostituisce le frasi fatte di slop.json con parole semplici,
                  conservando le maiuscole e senza toccare gli URL. Le voci con
                  "scope": "sentence" cancellano la frase intera (per le esche
                  tipo "Seguimi per altri contenuti!"), quelle con
                  "scope": "clause" cancellano fino alla prima virgola.

Le strutture (terne, "non solo X ma anche Y", "Il risultato?", muri di
hashtag) vengono SEGNALATE, mai riscritte: cambiare la forma di una frase
richiede giudizio, quindi è lavoro del modello, non di una regex.

Uso
  python3 humanize.py bozza.txt
  python3 humanize.py bozza.txt --report
  python3 humanize.py - --report < bozza.txt
  python3 humanize.py bozza.txt --json
  python3 humanize.py bozza.txt -o pulito.txt
"""

import argparse
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LEX = os.path.join(HERE, "slop.json")

URL_RE = re.compile(r"https?://\S+|www\.\S+|\S+@\S+\.\S+")
SENT_RE = re.compile(r"[^.!?\n]+[.!?]*")
LOWER = "a-zà-öø-ÿ"
UPPER = "A-ZÀ-ÖØ-Þ"


def load_lexicon(path=LEX):
    """Carica il lessico slop.json.

    Il lessico ha cinque parti: "invisible" (caratteri invisibili),
    "typographic" (tipografia da macchina), "words" e "phrases" (parole e frasi
    fatte con la loro sostituzione) e "structures" (strutture da segnalare).

    Parametri:
        path: percorso del file (di default slop.json nella stessa cartella).

    Restituisce:
        il lessico come dizionario.
    """
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def phrase_regex(entry):
    r"""Costruisce la regex che trova una voce del lessico nel testo.

    - gli spazi diventano \s+ (un a capo nel mezzo non salva la frase fatta);
    - l'apostrofo accetta sia ' sia ’;
    - il confine di parola \b si mette solo dove la voce inizia o finisce con
      una lettera ("cosa aspetti?" finisce con un punto di domanda);
    - scope "sentence": cancella dalla voce alla fine della frase, più una
      secondaria con "se" subito prima ("Se ti è piaciuto, seguimi per...") e
      la congiunzione che la legava alla frase prima ("e non lasciarti...");
    - scope "clause": cancella dalla voce alla prima virgola, solo se c'è;
    - voce senza sostituzione: si porta via anche la punteggiatura che la
      seguiva ("Ciao ragazzi! Oggi..." -> "Oggi...").

    Parametri:
        entry: una voce del lessico, con "find" (il testo da cercare) e
            facoltativi "replace" e "scope".

    Restituisce:
        la regex compilata, che ignora maiuscole e minuscole.
    """
    find = entry["find"]
    body = re.escape(find)
    body = re.sub(r"(?:\\ )+", r"\\s+", body)
    body = body.replace("'", "['’]")
    pre = r"\b" if find[0].isalnum() else ""
    post = r"\b" if find[-1].isalnum() else ""
    core = pre + body + post
    scope = entry.get("scope")
    if scope == "sentence":
        # lead: la congiunzione che la legava alla frase prima ("...appuntamento
        # e non lasciarti sfuggire..."); la toglie anche lei, se serve.
        core = (r"(?P<lead>[ \t]*[,;:]?[ \t]*\b(?:e|ed|ma|o|quindi|allora|poi)\s+)?"
                r"(?:\b(?:e\s+)?se\s+[^.!?\n,]{0,40},\s*)?" + core
                + r"[^.!?\n]*(?P<end>[.!?]*)(?P<ws>[ \t]*)")
    elif scope == "clause":
        core = core + r"[^,.!?\n]{0,60},[ \t]*"
    elif not entry.get("replace"):
        # Una cancellazione a inizio frase si porta via anche la punteggiatura
        # che la seguiva: "Ciao ragazzi! Oggi..." -> "Oggi...".
        core = core + r"(?P<tail>[ \t]*[,:;!]+)?"
    return re.compile(core, re.IGNORECASE)


def _cp(spec):
    """Legge un codice Unicode scritto come nel lessico.

    Parametri:
        spec: un codice singolo ("U+200B") o un intervallo ("U+E0000-U+E007F").

    Restituisce:
        il numero del carattere, oppure una coppia (inizio, fine) per un
        intervallo.
    """
    if "-" in spec:
        a, b = spec.split("-")
        return (int(a[2:], 16), int(b[2:], 16))
    return int(spec[2:], 16)


def protect_urls(text):
    """Mette da parte gli URL e le email prima di toccare il testo.

    Li sostituisce con segnaposto numerati, così nessun passaggio può
    riscriverli (un "fondamentale" dentro un indirizzo web deve restare com'è).
    restore_urls li rimette al loro posto.

    Parametri:
        text: il testo.

    Restituisce:
        una coppia (testo con i segnaposto, lista degli URL tolti nell'ordine).
    """
    found = []

    def stash(m):
        """Salva un URL trovato e restituisce il suo segnaposto.

        Parametri:
            m: il match della regex degli URL.

        Restituisce:
            il segnaposto numerato da mettere al posto dell'URL.
        """
        found.append(m.group(0))
        return f"\x00URL{len(found) - 1}\x00"

    return URL_RE.sub(stash, text), found


def restore_urls(text, found):
    """Rimette gli URL al posto dei segnaposto di protect_urls.

    Parametri:
        text: il testo con i segnaposto.
        found: la lista degli URL restituita da protect_urls.

    Restituisce:
        il testo con gli URL originali.
    """
    for i, url in enumerate(found):
        text = text.replace(f"\x00URL{i}\x00", url)
    return text


def pass_invisible(text, lex):
    """Passaggio 1: toglie i caratteri invisibili.

    Per ogni carattere del lessico "invisible" lo cancella o lo trasforma in
    spazio, come dice la voce. Poi cancella ogni altro carattere Unicode "di
    formato", che è invisibile per definizione.

    Parametri:
        text: il testo.
        lex: il lessico (chiave "invisible").

    Restituisce:
        una coppia (testo pulito, lista di cosa è stato trovato e quante volte).
    """
    hits = []
    for entry in lex["invisible"]:
        cp = _cp(entry["cp"])
        if isinstance(cp, tuple):
            pattern = "[" + re.escape(chr(cp[0])) + "-" + re.escape(chr(cp[1])) + "]"
        else:
            pattern = re.escape(chr(cp))
        n = len(re.findall(pattern, text))
        if n:
            hits.append({"name": entry["cp"] + " " + entry["name"], "count": n,
                         "action": entry["action"]})
            text = re.sub(pattern, "" if entry["action"] == "delete" else " ", text)
    # Ogni altro carattere Cf (formato) è invisibile per definizione.
    stray = [c for c in text if unicodedata.category(c) == "Cf"]
    if stray:
        hits.append({"name": "altri caratteri di formato invisibili", "count": len(stray),
                     "action": "delete"})
        text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return text, hits


def pass_typographic(text, lex):
    """Passaggio 2: riporta la tipografia a quella di una tastiera.

    Trattino lungo -> virgola, trattino medio -> trattino (o virgola se usato
    come lineetta), virgolette curve -> dritte, puntini -> tre punti, pallino ->
    trattino, secondo il lessico "typographic". Poi toglie le virgole rimaste
    davanti ad altra punteggiatura o a fine riga.

    Parametri:
        text: il testo.
        lex: il lessico (chiave "typographic").

    Restituisce:
        una coppia (testo corretto, lista di cosa è stato cambiato e quante
        volte).
    """
    hits = []
    for entry in lex["typographic"]:
        ch = entry["from"]
        n = text.count(ch)
        if not n:
            continue
        hits.append({"name": f"{ch} {entry['name']}", "count": n,
                     "to": entry["to"].strip() or "(spazio)"})
        if ch == "—":
            # " parola — parola " e "parola—parola" diventano virgola + spazio.
            text = re.sub(r"\s*—\s*", ", ", text)
        elif ch == "–":
            text = re.sub(r"\s*–\s*(?=\d)", "-", text)      # 5–10 -> 5-10
            text = re.sub(r"\s+–\s+", ", ", text)            # usato come lineetta
            text = text.replace("–", "-")
        else:
            text = text.replace(ch, entry["to"])
    # Una virgola inserita prima di altra punteggiatura si legge male.
    text = re.sub(r",\s*([,.;:!?])", r"\1", text)
    text = re.sub(r",\s*\n", "\n", text)
    return text, hits


def _match_case(src, repl):
    """Dà alla sostituzione le stesse maiuscole della parola originale.

    Se l'originale era tutto maiuscolo la sostituzione diventa tutta maiuscola;
    se iniziava con la maiuscola, anche la sostituzione.

    Parametri:
        src: il testo trovato nella bozza.
        repl: il testo da mettere al suo posto.

    Restituisce:
        repl con le maiuscole adattate (vuoto se repl è vuoto).
    """
    if not repl:
        return repl
    if src.isupper() and len(src) > 1:
        return repl.upper()
    if src[0].isupper():
        return repl[0].upper() + repl[1:]
    return repl


def _at_sentence_start(m):
    """Dice se una voce trovata sta all'inizio di una frase.

    Parametri:
        m: il match della voce nel testo.

    Restituisce:
        True se prima ci sono solo spazi oppure un . ! ? o un a capo.
    """
    before = m.string[:m.start()].rstrip(" \t")
    return not before or before[-1] in ".!?\n"


def _replacement(m, entry):
    """Decide cosa mettere al posto di una voce trovata.

    Una frase intera ("sentence") cancellata a inizio frase lascia la
    sostituzione; cancellata a metà lascia solo la punteggiatura che chiude la
    frase. Una voce "clause" lascia la sostituzione. Una voce da cancellare
    senza sostituto non lascia niente a inizio frase, altrimenti lascia la
    punteggiatura che la seguiva. Le altre voci lasciano la sostituzione con le
    maiuscole dell'originale.

    Parametri:
        m: il match della voce nel testo.
        entry: la voce del lessico.

    Restituisce:
        il testo da mettere al posto del match.
    """
    scope = entry.get("scope")
    if scope == "sentence":
        if _at_sentence_start(m):
            return entry["replace"]
        # Tolta la coda di una frase: chiudi quello che resta.
        return (m.group("end") or ".") + (" " if m.group("ws") else "")
    if scope == "clause":
        return entry["replace"]
    if not entry["replace"]:
        tail = m.group("tail") or ""
        return "" if _at_sentence_start(m) else tail.strip(" \t")
    return _match_case(m.group(0), entry["replace"])


def pass_lexical(text, lex):
    """Passaggio 3: sostituisce le parole e le frasi fatte del lessico.

    Prova le voci dalle più lunghe alle più corte, così una frase intera ha la
    precedenza sulle parole che contiene. Dopo le sostituzioni ripulisce la
    punteggiatura rimasta orfana (doppi spazi, righe che iniziano con una
    virgola, punti doppi) e, se una virgola è finita davanti a un connettivo
    ("quindi", "però"), la trasforma in un punto.

    Parametri:
        text: il testo.
        lex: il lessico (chiavi "phrases" e "words").

    Restituisce:
        una coppia (testo ripulito, lista delle voci trovate con il conteggio).
    """
    hits = []
    entries = sorted(lex["phrases"] + lex["words"],
                     key=lambda e: len(e["find"]), reverse=True)
    for entry in entries:
        pattern = phrase_regex(entry)
        found = pattern.findall(text)
        if not found:
            continue
        hits.append({"find": entry["find"], "replace": entry["replace"] or "(cancellato)",
                     "count": len(found), "family": entry["family"],
                     "scope": entry.get("scope", "parola")})
        text = pattern.sub(lambda m, e=entry: _replacement(m, e), text)
    # Pulizia dopo le cancellazioni: togliere una frase intera lascia
    # punteggiatura orfana ("barba. ." o una riga che inizia con una virgola),
    # e si legge peggio dello slop.
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"(?m)^[ \t]*(?:[,.;:!]+[ \t]*)+", "", text)
    text = re.sub(r"(?m)^[ \t](?=\S)", "", text)       # uno spazio lasciato da una
                                                      # cancellazione. I rientri più
                                                      # profondi sono voluti.
    text = re.sub(r"[ \t]+([,.;:!?])", r"\1", text)
    text = re.sub(r",\s*([,.;:!?])", r"\1", text)
    text = text.replace("...", "\x00ELL\x00")          # protegge i veri puntini
    text = re.sub(r"\.\s*\.+", ".", text)
    text = re.sub(r"([!?])\s*\.", r"\1", text)
    text = text.replace("\x00ELL\x00", "...")
    text = re.sub(r"(?m)^[ \t]+$", "", text)
    text = re.sub(r"(?m)[ \t]+$", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Un trattino lungo diventato virgola, seguito da un connettivo, lascia una
    # frase incollata ("è importante, quindi, è la prova"). Meglio un punto.
    text = re.sub(r",\s*(quindi|però|così|comunque|alla fine)\s*,\s*",
                  lambda m: ". " + m.group(1)[0].upper() + m.group(1)[1:] + ", ", text)
    return text, hits


def scan_structures(text, lex):
    """Segnala le strutture tipiche da AI, senza correggerle.

    Usa le regex del lessico "structures" ("non solo X ma anche Y", "Il
    risultato?", terne, muri di hashtag...) e controlla anche se le frasi sono
    tutte della stessa lunghezza (variazione sotto 0,35 con almeno 4 frasi).
    Cambiare la forma di una frase richiede giudizio: per questo si segnala e
    basta.

    Parametri:
        text: il testo.
        lex: il lessico (chiave "structures").

    Restituisce:
        la lista delle strutture trovate, con id, nome, quante volte e come
        correggerle.
    """
    flags = []
    for s in lex["structures"]:
        try:
            pattern = re.compile(s["regex"], re.MULTILINE)
        except re.error:
            continue
        found = pattern.findall(text)
        if found:
            flags.append({"id": s["id"], "name": s["name"], "count": len(found), "fix": s["fix"]})
    # Anche la lunghezza uniforme delle frasi è una struttura.
    lens = [len(s.split()) for s in SENT_RE.findall(text) if len(s.split()) > 2]
    if len(lens) >= 4:
        mean = sum(lens) / len(lens)
        var = sum((n - mean) ** 2 for n in lens) / len(lens)
        cv = (var ** 0.5) / mean if mean else 0
        if cv < 0.35:
            flags.append({
                "id": "lunghezza-uniforme",
                "name": f"Frasi tutte della stessa lunghezza (variazione {cv:.2f})",
                "count": len(lens),
                "fix": "Spezza una frase a metà. Lasciane correre un'altra. Le macchine scrivono pari.",
            })
    return flags


def restore_capitals(original, text):
    """Rimette la maiuscola a inizio frase dopo una cancellazione.

    Cancellare un'apertura ("Ciao ragazzi! oggi...") lascia la parola dopo in
    minuscolo. Si corregge solo se chi ha scritto inizia di solito le frasi con
    la maiuscola: uno stile tutto minuscolo è una scelta, non un difetto, e
    sovrascriverlo sarebbe proprio il tipo di cosa che questo script deve
    evitare.

    Parametri:
        original: la bozza com'era prima di humanize, per capire lo stile.
        text: il testo già ripulito.

    Restituisce:
        il testo con le maiuscole a inizio frase, oppure com'era.
    """
    starts = re.findall(rf"(?:^|[.!?]\s+|\n)\s*([{UPPER}{LOWER}])", original)
    if not starts or sum(1 for c in starts if c.isupper()) * 2 < len(starts):
        return text
    return re.sub(rf"(?:^|(?<=[.!?] )|(?<=[.!?]\n)|(?<=\n))\s*([{LOWER}])",
                  lambda m: m.group(0)[:-1] + m.group(1).upper(), text)


def humanize(text, lex):
    """Ripulisce una bozza: la funzione principale dello script.

    Mette da parte gli URL, fa i tre passaggi (caratteri invisibili,
    tipografia, lessico), rimette le maiuscole a inizio frase e gli URL, poi
    segnala le strutture rimaste.

    Parametri:
        text: la bozza.
        lex: il lessico caricato con load_lexicon.

    Restituisce:
        una coppia (testo pulito che finisce con un a capo, report con le chiavi
        invisible, typographic, lexical e structures).
    """
    raw_for_case = text
    text, urls = protect_urls(text)
    text, inv = pass_invisible(text, lex)
    text, typo = pass_typographic(text, lex)
    text, lexi = pass_lexical(text, lex)
    text = restore_capitals(raw_for_case, text)
    text = restore_urls(text, urls)
    return text.strip() + "\n", {
        "invisible": inv,
        "typographic": typo,
        "lexical": lexi,
        "structures": scan_structures(text, lex),
    }


def render_report(report, out=sys.stderr):
    """Stampa cosa ha cambiato humanize, sezione per sezione.

    Il totale delle tracce tolte, poi i caratteri invisibili, la tipografia, le
    frasi fatte (con la sostituzione e la famiglia) e le strutture da riscrivere
    a mano; "PULITO" se non c'era niente.

    Parametri:
        report: il report restituito da humanize.
        out: dove stampare (di default lo standard error, per non mescolarlo al
            testo pulito).

    Restituisce:
        niente.
    """
    def head(title):
        """Stampa il titolo di una sezione del report, sottolineato.

        Parametri:
            title: il titolo.

        Restituisce:
            niente.
        """
        print(f"\n{title}\n" + "-" * len(title), file=out)

    total = sum(h["count"] for h in report["invisible"]) \
        + sum(h["count"] for h in report["typographic"]) \
        + sum(h["count"] for h in report["lexical"])

    head("REPORT HUMANIZE")
    print(f"{total} tracce della macchina rimosse, "
          f"{len(report['structures'])} strutture segnalate da riscrivere", file=out)

    if report["invisible"]:
        head("1. CARATTERI INVISIBILI")
        for h in report["invisible"]:
            print(f"  {h['count']:>3}x  {h['name']}  -> {h['action']}", file=out)
    if report["typographic"]:
        head("2. TIPOGRAFIA")
        for h in report["typographic"]:
            print(f"  {h['count']:>3}x  {h['name']}  -> {h['to']}", file=out)
    if report["lexical"]:
        head("3. LESSICO DA AI")
        for h in report["lexical"]:
            extra = "  (frase intera)" if h["scope"] == "sentence" else (
                "  (fino alla virgola)" if h["scope"] == "clause" else "")
            print(f"  {h['count']:>3}x  {h['find']}  -> {h['replace']}{extra}   [{h['family']}]",
                  file=out)
    if report["structures"]:
        head("4. STRUTTURE  (non corrette in automatico: riscrivile tu)")
        for h in report["structures"]:
            print(f"  {h['count']:>3}x  {h['name']}\n        {h['fix']}", file=out)
    if not any(report.values()):
        head("PULITO")
        print("  Niente da togliere.", file=out)
    print("", file=out)


def main():
    """Punto d'ingresso da riga di comando.

    Legge la bozza da un file o dallo standard input, la ripulisce e scrive il
    testo pulito sullo schermo o, con -o, in un file. Con --report stampa anche
    cosa è cambiato; con --json emette testo e report in JSON. --lexicon
    permette di usare un altro lessico.

    Parametri:
        nessuno (legge sys.argv).

    Restituisce:
        niente.
    """
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Toglie da una bozza l'impronta della macchina.")
    ap.add_argument("input", nargs="?", default="-", help="file, oppure - per stdin")
    ap.add_argument("-o", "--out", help="scrive il testo pulito qui invece che su stdout")
    ap.add_argument("--report", action="store_true", help="stampa cosa è cambiato, su stderr")
    ap.add_argument("--json", action="store_true", help="emette {text, report} come JSON")
    ap.add_argument("--lexicon", default=LEX, help="percorso di slop.json")
    args = ap.parse_args()

    raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
    lex = load_lexicon(args.lexicon)
    clean, report = humanize(raw, lex)

    if args.json:
        print(json.dumps({"text": clean, "report": report}, indent=2, ensure_ascii=False))
        return
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(clean)
        print(f"scritto {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(clean)
    if args.report:
        render_report(report)


if __name__ == "__main__":
    main()
