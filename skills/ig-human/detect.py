#!/usr/bin/env python3
"""
detect.py - un pannello di cinque controlli che misura quanto una bozza
italiana sembra scritta da una macchina.

Cos'è:  cinque euristiche locali modellate sui segnali che i detector AI
pubblici misurano davvero - variazione nella lunghezza delle frasi,
concretezza, lessico fatto, impronta tipografica e voce. Ogni punteggio è
calcolato sul tuo computer, dal solo testo. Non viene caricato niente.

Cosa NON è:  GPTZero, Originality, Copyleaks, Winston o Turnitin. Non chiama
le loro API e non può promettere il loro verdetto. Misura le cose su cui
puntano tutti, ed è per questo che sistemarle tende a spostare anche i loro
numeri - ma l'unica affermazione onesta è quella di questa riga.

Adattato all'italiano: VOICE non conta le contrazioni inglesi (in italiano non
esistono) ma elisioni, prima/seconda persona, intercalari e imperativi
informali; SPECIFICITY conta anche i numeri in lettere, euro/€, giorni e mesi.

Ogni controllo restituisce un punteggio UMANO da 0 a 100. Più alto è meglio.

Uso
  python3 detect.py bozza.txt
  python3 detect.py - < bozza.txt
  python3 detect.py bozza.txt --json
  python3 detect.py prima.txt dopo.txt      # confronta due bozze
"""

import argparse
import json
import os
import re
import statistics
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LEX = os.path.join(HERE, "slop.json")
sys.path.insert(0, HERE)
from humanize import phrase_regex  # noqa: E402  (stessa cartella, stessa regex)

L = "A-Za-zÀ-ÖØ-öø-ÿ"
SENT_RE = re.compile(r"[^.!?\n]+[.!?]*")
WORD_RE = re.compile(rf"[{L}]+(?:['’][{L}]+)*['’]?")

# --- VOCE: segnali di italiano parlato -------------------------------------
# Elisioni e troncamenti: c'è, l'ho, dell', un', po', com'è, anch'io.
ELISIONS = re.compile(
    r"\b(?:c|l|m|t|s|v|n|d|un|dell|all|dall|nell|sull|coll|quell|quest|nessun|"
    r"anch|com|dov|cos|quand|tutt|bell|sant|mezz)['’](?=[A-Za-zÀ-ÿ])|\bpo['’]",
    re.IGNORECASE)
# Pronomi di prima e seconda persona (soggetto, complemento, possessivi).
# "nostro/vostro" restano fuori apposta: "il nostro salone, la nostra
# passione" è la voce da brochure aziendale, non quella di chi parla.
PRONOUNS = re.compile(
    r"\b(?:io|me|mi|mio|mia|miei|mie|noi|ci|ce|"
    r"tu|te|ti|tuo|tua|tuoi|tue|voi|vi|ve)\b",
    re.IGNORECASE)
# Verbi alla prima/seconda persona. L'italiano omette il soggetto, quindi la
# persona sta nel verbo: lista dei verbi più frequenti + ogni forma in -iamo.
PERSON_VERBS = re.compile(
    r"\b(?:ho|hai|sono|sei|faccio|fai|vado|vai|posso|puoi|devo|devi|voglio|vuoi|"
    r"so|sai|sto|stai|dico|dici|vedo|vedi|penso|pensi|credo|credi|metto|metti|"
    r"prendo|prendi|lavoro|lavori|taglio|tagli|uso|usi|apro|apri|chiudo|chiudi|"
    r"avevo|avevi|ero|eri|facevo|facevi|"
    r"avete|siete|fate|andate|potete|dovete|volete|sapete|state|dite|vedete|"
    r"[a-zà-ÿ]{2,}iamo)\b",
    re.IGNORECASE)
# Intercalari colloquiali.
FILLERS = re.compile(
    r"\b(?:tipo|cioè|dai|insomma|boh|beh|be'|vabbè|vabbe|mah|eh|oh|ecco|"
    r"praticamente|comunque|guarda|senti|raga|allora|niente|ok|okay|magari|"
    r"tanto|figurati|pazzesco)\b",
    re.IGNORECASE)
# Imperativi informali (tu), soprattutto con il pronome attaccato.
# "Prenota ora", "Vieni a scoprire", "Lasciati conquistare" restano fuori:
# sono gli imperativi da volantino che il modello usa di default.
IMPERATIVES = re.compile(
    r"\b(?:passa|scrivi|chiama|prova|guarda|dimmi|fammi|dammi|"
    r"vai|fai|entra|siediti|fidati|pensaci|mandami|"
    r"scrivimi|chiamami|passaci|vienici|ricordati|tienilo|segnati|"
    r"provalo|provala|guardalo|guardala|dillo|fallo)\b",
    re.IGNORECASE)

# --- SPECIFICITÀ ------------------------------------------------------------
NUMBERS = re.compile(r"\d[\d.,:]*%?")
CURRENCY = re.compile(r"€|\$|\beuro\b", re.IGNORECASE)
# Numeri in lettere. "uno" e "sei" sono esclusi da soli (articolo e verbo),
# "sei" conta solo davanti a un'unità di misura.
NUM_WORDS = re.compile(
    r"\b(?:due|tre|quattro|cinque|sette|otto|nove|dieci|undici|dodici|tredici|"
    r"quattordici|quindici|sedici|diciassette|diciotto|diciannove|"
    r"(?:vent|trent|quarant|cinquant|sessant|settant|ottant|novant)"
    r"(?:a|i|uno|otto|due|tre|quattro|cinque|sei|sette|nove)|"
    r"(?:due|tre|quattro|cinque|sei|sette|otto|nove|dieci|venti|trenta|cento)?(?:cento|mila|mille)|"
    r"mezzo|mezza|dozzina|decina|decine|centinaia|migliaia|"
    r"sei(?=\s+(?:mesi|anni|giorni|ore|minuti|settimane|euro|persone|clienti|volte|tagli)))\b",
    re.IGNORECASE)
# Giorni e mesi: in italiano si scrivono minuscoli, quindi PROPER non li vede.
CALENDAR = re.compile(
    r"\b(?:lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica|gennaio|"
    r"febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|"
    r"novembre|dicembre)\b",
    re.IGNORECASE)
PROPER = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-ZÀ-Ý][a-zà-ÿ]{2,}\b", re.MULTILINE)


def clamp(n):
    """Tiene un punteggio tra 0 e 100.

    Parametri:
        n: il punteggio calcolato, anche fuori scala.

    Restituisce:
        n riportato nell'intervallo 0-100.
    """
    return max(0.0, min(100.0, n))


def scale(value, human, machine):
    """Trasforma una misura in un punteggio da 0 a 100.

    Il valore tipico di un testo umano vale 100, quello tipico di un testo da
    macchina vale 0, e in mezzo si va in proporzione. Funziona in tutte e due le
    direzioni: per la variazione delle frasi "umano" è il valore alto, per la
    densità di frasi fatte è il valore basso.

    Parametri:
        value: la misura del testo (per esempio frasi fatte ogni 100 parole).
        human: il valore che corrisponde a un testo umano (punteggio 100).
        machine: il valore che corrisponde a un testo da macchina (punteggio 0).

    Restituisce:
        il punteggio 0-100; 50 se human e machine coincidono.
    """
    if human == machine:
        return 50.0
    return clamp((value - machine) / (human - machine) * 100)


def sentences(text):
    """Divide un testo in frasi, scartando i pezzi troppo corti.

    Una frase finisce con . ! ? o con un a capo. I pezzi di due parole o meno
    ("Ciao!", "Sabato.") non contano: falserebbero la variazione delle lunghezze.

    Parametri:
        text: il testo.

    Restituisce:
        la lista delle frasi con più di due parole.
    """
    return [s.strip() for s in SENT_RE.findall(text) if len(s.split()) > 2]


def words(text):
    """Divide un testo in parole, apostrofi compresi (c'è, l'ho, po').

    Parametri:
        text: il testo.

    Restituisce:
        la lista delle parole.
    """
    return WORD_RE.findall(text)


def check_burstiness(text):
    """Controllo BURSTINESS: quanto varia la lunghezza delle frasi.

    Le persone alternano frasi brevi e lunghe, i modelli scrivono frasi tutte
    simili. Misura il coefficiente di variazione delle lunghezze (deviazione
    standard diviso media): 0,70 o più vale 100, 0,22 o meno vale 0.
    Servono almeno 4 frasi.

    Parametri:
        text: il testo da controllare.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione); 50 se il testo è troppo corto.
    """
    lens = [len(s.split()) for s in sentences(text)]
    if len(lens) < 4:
        return 50.0, "troppo corto per giudicare"
    mean = statistics.mean(lens)
    cv = statistics.pstdev(lens) / mean if mean else 0
    score = scale(cv, human=0.70, machine=0.22)
    return score, f"variazione {cv:.2f} su {len(lens)} frasi (meglio 0.55+)"


def check_specificity(text):
    """Controllo SPECIFICITY: quanti elementi concreti ci sono.

    Conta numeri (anche in lettere), prezzi ed euro, giorni e mesi, nomi propri,
    e li rapporta a 100 parole: 6 o più ogni 100 parole vale 100, 0,5 o meno
    vale 0. Le frasi fatte sono astratte, chi scrive davvero cita cose precise.
    Servono almeno 25 parole.

    Parametri:
        text: il testo da controllare.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con i conteggi); 50 se il
        testo è troppo corto.
    """
    w = words(text)
    if len(w) < 25:
        return 50.0, "troppo corto per giudicare"
    per100 = 100 / len(w)
    nums = len(NUMBERS.findall(text)) + len(NUM_WORDS.findall(text))
    money = len(CURRENCY.findall(text))
    cal = len(CALENDAR.findall(text))
    names = len(set(PROPER.findall(text)))
    hits = nums + money + cal + names
    density = hits * per100
    score = scale(density, human=6.0, machine=0.5)
    return score, (f"{hits} elementi concreti ({nums} numeri, {money} prezzi, {cal} giorni/mesi, "
                   f"{names} nomi), {density:.1f} ogni 100 parole (meglio 4+)")


def _count_entry(entry):
    """Costruisce la regex per contare una voce del lessico.

    Usa la stessa phrase_regex di humanize.py, ma solo per la voce cercata,
    senza allargarla al resto della frase come fa la sostituzione.

    Parametri:
        entry: una voce del lessico slop.json, con almeno la chiave "find".

    Restituisce:
        la regex compilata.
    """
    return phrase_regex({"find": entry["find"], "replace": "x"})


def check_slop(text, lex):
    """Controllo SLOP DENSITY: quante frasi fatte del lessico ci sono.

    Cerca le parole e le frasi di slop.json, dalle più lunghe alle più corte, e
    conta ogni occorrenza una volta sola ("è fondamentale" non conta anche come
    "fondamentale"). Nessuna frase fatta vale 100, 4 o più ogni 100 parole
    valgono 0.

    Parametri:
        text: il testo da controllare.
        lex: il lessico caricato da slop.json (chiavi "words" e "phrases").

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con le prime frasi trovate);
        50 se il testo è vuoto.
    """
    w = words(text)
    if not w:
        return 50.0, "vuoto"
    hits, found = 0, []
    # Prima le voci più lunghe, e ogni occorrenza si conta una volta sola:
    # "è fondamentale" non deve contare anche come "fondamentale".
    work = text
    for entry in sorted(lex["words"] + lex["phrases"], key=lambda e: len(e["find"]), reverse=True):
        pattern = _count_entry(entry)
        n = len(pattern.findall(work))
        if n:
            hits += n
            found.append(entry["find"])
            work = pattern.sub(" \x00 ", work)
    density = hits * 100 / len(w)
    score = scale(density, human=0.0, machine=4.0)
    detail = f"{hits} frasi fatte, {density:.1f} ogni 100 parole"
    if found:
        detail += " (" + ", ".join(sorted(found)[:4]) + (", ..." if len(found) > 4 else "") + ")"
    return score, detail


def check_fingerprint(text):
    """Controllo FINGERPRINT: caratteri che una tastiera di telefono non produce.

    Conta caratteri invisibili (pesano 4), trattini lunghi (pesano 2),
    virgolette curve, puntini di sospensione come carattere unico e spazi
    indivisibili, ogni 1.000 caratteri: nessuno vale 100, 12 o più valgono 0.

    Parametri:
        text: il testo da controllare.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con i conteggi).
    """
    invisible = sum(1 for c in text if unicodedata.category(c) == "Cf")
    em = text.count("—")
    curly = sum(text.count(c) for c in "‘’“”")
    ellip = text.count("…")
    nbsp = sum(text.count(c) for c in "\u00a0\u202f\u2009")
    total = invisible * 4 + em * 2 + curly + ellip + nbsp
    per1k = total * 1000 / max(len(text), 1)
    score = scale(per1k, human=0.0, machine=12.0)
    detail = (f"{invisible} invisibili, {em} trattini lunghi, {curly} virgolette curve, "
              f"{ellip} puntini, {nbsp} spazi indivisibili")
    return score, detail


def check_voice(text, lex):
    """Controllo VOICE: il testo suona come italiano parlato?

    Niente contrazioni, che in italiano non esistono. Si guarda invece a:
      - elisioni e troncamenti (c'è, l'ho, dell', po'), peso 15%;
      - prima e seconda persona, pronomi e verbi coniugati (l'italiano omette
        il soggetto, quindi "ho tagliato" vale quanto "io"), peso 30%;
      - intercalari colloquiali (tipo, cioè, dai) e imperativi informali
        (passa, scrivimi, fidati), peso 25%;
      - le strutture tipiche da AI del lessico ("non solo... ma anche",
        domande retoriche...), che tolgono 22 punti l'una, peso 30%.
    Un elenco puntato di 3 o più voci tutte lunghe uguali toglie altri 12 punti.
    Servono almeno 25 parole.

    Parametri:
        text: il testo da controllare.
        lex: il lessico caricato da slop.json (chiave "structures").

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con le misure e le strutture
        trovate); 50 se il testo è troppo corto.
    """
    w = words(text)
    if len(w) < 25:
        return 50.0, "troppo corto per giudicare"
    per100 = 100 / len(w)
    elis = len(ELISIONS.findall(text)) * per100
    person = (len(PRONOUNS.findall(text)) + len(PERSON_VERBS.findall(text))) * per100
    colloq = (len(FILLERS.findall(text)) + len(IMPERATIVES.findall(text))) * per100
    tells = 0
    names = []
    for s in lex["structures"]:
        try:
            n = len(re.compile(s["regex"], re.MULTILINE).findall(text))
        except re.error:
            continue
        if n:
            tells += n
            names.append(s["id"])
    bullets = [len(b.split()) for b in re.findall(r"(?m)^\s*[-*•]\s+(.+)$", text)]
    uniform = (len(bullets) >= 3 and statistics.pstdev(bullets) < 1.6)
    score = (scale(elis, human=4.0, machine=0.5) * 0.15
             + scale(person, human=10.0, machine=2.0) * 0.30
             + scale(colloq, human=3.0, machine=0.0) * 0.25
             + clamp(100 - tells * 22) * 0.30)
    if uniform:
        score -= 12
        names.append("elenco-uniforme")
    detail = (f"ogni 100 parole: {elis:.1f} elisioni, {person:.1f} prima/seconda persona, "
              f"{colloq:.1f} intercalari/imperativi; {tells} strutture")
    if names:
        detail += " [" + ", ".join(names[:4]) + "]"
    return clamp(score), detail


CHECKS = ["BURSTINESS", "SPECIFICITY", "SLOP DENSITY", "FINGERPRINT", "VOICE"]


def run(text, lex):
    """Fa tutti e cinque i controlli su un testo e dà il verdetto.

    Il punteggio finale è 0,6 x la media dei cinque + 0,4 x il più basso: a un
    detector basta un segnale. Il verdetto è PASS (almeno 70 e nessun controllo
    sotto 55), REVIEW (almeno 50) o FLAGGED.

    Parametri:
        text: il testo da controllare.
        lex: il lessico caricato da slop.json.

    Restituisce:
        una terna (risultati dei cinque controlli come dizionario nome ->
        (punteggio, spiegazione), punteggio finale, verdetto).
    """
    results = {}
    results["BURSTINESS"] = check_burstiness(text)
    results["SPECIFICITY"] = check_specificity(text)
    results["SLOP DENSITY"] = check_slop(text, lex)
    results["FINGERPRINT"] = check_fingerprint(text)
    results["VOICE"] = check_voice(text, lex)
    scores = [results[c][0] for c in CHECKS]
    # Il controllo più debole pesa sul verdetto: a un detector basta un segnale.
    overall = statistics.mean(scores) * 0.6 + min(scores) * 0.4
    verdict = "PASS" if overall >= 70 and min(scores) >= 55 else (
        "REVIEW" if overall >= 50 else "FLAGGED")
    return results, overall, verdict


def bar(score, width=24):
    """Disegna una barra di testo proporzionale a un punteggio.

    Parametri:
        score: il punteggio 0-100.
        width: quanti caratteri è lunga la barra piena (di default 24).

    Restituisce:
        una stringa di "#" (parte piena) e "." (parte vuota).
    """
    filled = round(score / 100 * width)
    return "#" * filled + "." * (width - filled)


def render(results, overall, verdict, label=None, out=sys.stdout):
    """Stampa il pannello dei cinque controlli per un testo.

    Una riga per controllo con barra, punteggio e spiegazione, poi il punteggio
    finale con il verdetto e, se non è PASS, il segnale più debole da cui
    partire.

    Parametri:
        results: i risultati dei cinque controlli (dal primo valore di run).
        overall: il punteggio finale.
        verdict: il verdetto (PASS, REVIEW, FLAGGED).
        label: un'etichetta da mettere nel titolo (il nome del file nel
            confronto), oppure None.
        out: dove stampare (di default lo schermo).

    Restituisce:
        niente.
    """
    title = "PANNELLO RILEVAMENTO AI" + (f"  -  {label}" if label else "")
    print("\n" + title, file=out)
    print("=" * max(len(title), 62), file=out)
    for name in CHECKS:
        score, detail = results[name]
        print(f"  {name:<13} {bar(score)} {score:5.1f}", file=out)
        print(f"  {'':<13} {detail}", file=out)
    print("-" * 62, file=out)
    print(f"  {'PUNTEGGIO':<13} {bar(overall)} {overall:5.1f}   {verdict}", file=out)
    if verdict != "PASS":
        weakest = min(CHECKS, key=lambda c: results[c][0])
        print(f"\n  Segnale più debole: {weakest}. Parti da lì.", file=out)
    print("", file=out)


def main():
    """Punto d'ingresso da riga di comando.

    Legge una bozza da un file o dallo standard input e stampa il pannello, o il
    JSON con --json. Se si passano due file, li controlla tutti e due e mostra
    la differenza di punteggio tra prima e dopo. --lexicon permette di usare un
    altro lessico.

    Parametri:
        nessuno (legge sys.argv).

    Restituisce:
        niente: esce con 0 se l'ultima bozza controllata è PASS, con 1 se no.
    """
    ap = argparse.ArgumentParser(description="Quanto sembra scritta da una macchina una bozza.")
    ap.add_argument("input", nargs="?", default="-", help="file, oppure - per stdin")
    ap.add_argument("compare", nargs="?", help="secondo file, per mostrare prima/dopo")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lexicon", default=LEX)
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    lex = json.load(open(args.lexicon, encoding="utf-8"))
    read = lambda p: sys.stdin.read() if p == "-" else open(p, encoding="utf-8").read()

    targets = [(args.input, read(args.input))]
    if args.compare:
        targets.append((args.compare, read(args.compare)))

    payload = []
    for name, text in targets:
        results, overall, verdict = run(text, lex)
        payload.append({
            "source": name,
            "checks": {k: {"score": round(v[0], 1), "detail": v[1]} for k, v in results.items()},
            "human_score": round(overall, 1),
            "verdict": verdict,
        })

    if args.json:
        print(json.dumps(payload if args.compare else payload[0], indent=2, ensure_ascii=False))
        return

    for (name, text), p in zip(targets, payload):
        results, overall, verdict = run(text, lex)
        render(results, overall, verdict, label=os.path.basename(name) if args.compare else None)
    if args.compare:
        a, b = payload
        delta = b["human_score"] - a["human_score"]
        print(f"  {a['human_score']:.1f} {a['verdict']}  ->  "
              f"{b['human_score']:.1f} {b['verdict']}   ({delta:+.1f})\n")

    sys.exit(0 if payload[-1]["verdict"] == "PASS" else 1)


if __name__ == "__main__":
    main()
