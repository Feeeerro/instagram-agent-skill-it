#!/usr/bin/env python3
"""
hookscore.py - dà un punteggio alla prima frase di un Reel sulle cinque cose
che gli hook forti hanno in comune, e mette in classifica un gruppo di hook.

Cos'è:  cinque euristiche locali, calcolate sul tuo computer dal solo testo.
Misurano proprietà che gli hook che tengono l'attenzione tendono ad avere:
una durata che si dice in meno di tre-quattro secondi, un elemento concreto,
qualcosa in gioco, il contenuto all'inizio invece che in fondo, e una persona
a cui è rivolto.

Cosa NON è:  un predittore di visualizzazioni. La versione originale inglese
è stata provata su 74 hook veri: distingue bene un hook vero da uno scritto
apposta male (AUC 0.83) e quasi per niente le hit di un creator dai suoi flop
(AUC 0.56, dove 0.50 è una moneta). Questa versione italiana è stata provata
su 160 hook veri trascritti a mano da 10 account italiani di attività locali
(tests/corpus/hook.json): successi contro flop dello stesso account AUC 0.53
(originale sugli stessi hook: 0.50), cioè una moneta; hook veri contro 12
scritti apposta male AUC 0.65 (originale: 0.70). Sui 4 account tenuti da
parte e guardati una volta sola: 0.43 e 0.61. Dettagli nel README.

Usalo per quello che misura bene: becca saluti, preamboli, hook senza niente
di concreto e hook che durano cinque secondi. Non ti dirà quale di due hook
decenti girerà di più, e niente che legge il testo può farlo: lo decidono la
tua faccia, il montaggio, l'audio e a chi lo mostra Instagram. Fidati del
grafico di retention più che di questo script.

Adattato all'italiano: la durata si stima a sillabe (vedi sillabe.py); i numeri
contano anche in lettere ("trenta", "duemila") e con € / euro; "Ciao ragazzi",
"Oggi vi parlo di" e "In questo video" fanno scartare l'hook subito.

Ogni controllo va da 0 a 100. Più alto è meglio.

Uso
  python3 hookscore.py hook.txt                 # un hook per riga, in classifica
  python3 hookscore.py --hook "Ho perso 600 euro a ottobre per gli appuntamenti saltati."
  python3 hookscore.py - < hook.txt
  python3 hookscore.py hook.txt --json
  python3 hookscore.py --hook "Il taglio che chiedono tutti a dicembre" --schermo
                                                # hook solo scritto a schermo
"""

import argparse
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sillabe  # noqa: E402

SPS = 6.0                  # sillabe al secondo, come beats.py
L = "A-Za-zÀ-ÖØ-öø-ÿ"
WORD_RE = re.compile(rf"[{L}0-9€$%]+(?:['’][{L}0-9]+)*['’]?")
NUMBER_RE = re.compile(
    r"€\s?\d[\d.]*(?:,\d+)?"                          # prezzo con il simbolo davanti
    r"|\b\d[\d.,:]*\s?"                                # una cifra, con o
    r"(?:%|€|euro\b|k\b|mila\b|ore\b|ora\b|min\b|minuti\b|secondi\b"  # senza unità
    r"|giorni\b|giorno\b|settimane\b|settimana\b|mesi\b|mese\b|anni\b|anno\b|volte\b)?",
    re.IGNORECASE)
PROPER_RE = re.compile(r"(?<!^)\b[A-ZÀ-Ý][a-zà-ÿ]{2,}\b")
HASHTAG_RE = re.compile(r"(?:^|\s)#\w+")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27bf]")

# Gli hook parlati dicono i numeri a voce: "trenta euro" e "duemila clienti"
# sono concreti quanto "30 €" e "2.000". "uno", "sei" e "primo" restano fuori:
# sono articolo, verbo e riempitivo molto più spesso che quantità.
SPOKEN_NUMBER_RE = re.compile(
    r"(?:zero|due|tre|quattro|cinque|sette|otto|nove|dieci|undici|dodici|tredici|"
    r"quattordici|quindici|sedici|diciassette|diciotto|diciannove|"
    r"(?:vent|trent|quarant|cinquant|sessant|settant|ottant|novant)"
    r"(?:a|i|uno|otto|due|tre|quattro|cinque|sei|sette|nove)|"
    r"\w*cento\w*|\w*mila|mille|milion[ei]|miliard[oi]|dozzina|decina|ventina|trentina|"
    r"centinaia|migliaia|mezz[oa]|metà|doppio|triplo|"
    r"(?:vent|trent|quarant|cinquant)['’]\w+)")
CALENDAR_RE = re.compile(
    r"\b(?:lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica|gennaio|febbraio|"
    r"marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre|"
    r"natale|pasqua|ferragosto|capodanno)\b", re.IGNORECASE)
MONEY_WORDS = {
    "euro", "€", "soldi", "prezzo", "prezzi", "listino", "sconto", "gratis",
    "incasso", "incassi", "affitto", "stipendio", "fattura", "conto", "mancia",
    "guadagno", "guadagnato", "costo",
}

# Parole che mettono qualcosa in gioco. Un hook senza nessuna è
# un'affermazione; con una è un motivo per continuare a guardare.
# Niente congiunzioni e avverbi di tutti i giorni (ma, però, non, solo, sempre,
# già, ancora, prima, invece, davvero): stanno in quasi ogni frase parlata, e
# contarli misurava la lunghezza dell'hook, non la tensione.
STAKES = {
    "smetti", "smettila", "smettere", "basta", "mai", "sbagliato", "sbagliata",
    "sbagliati", "sbagliate", "sbagli", "sbagliando", "errore", "errori", "perso",
    "persa", "persi", "perdere", "perdi", "perdo", "costa", "costano", "costato",
    "costata", "costati", "rovinato", "rovinata", "rovina", "rovinare", "fallito",
    "nessuno", "nessun", "nessuna", "niente", "nulla", "licenziato",
    "cancellato", "buttato", "buttati", "sprecato", "sprecati", "truffa", "bugia",
    "falso", "verità", "segreto", "nascosto", "rubato", "finché",
    "tranne", "problema", "rischio", "pericolo",
    "attenzione", "occhio", "dovresti",
    "senza", "contro", "vs", "gratis", "pagato", "pagare", "odio",
    "odiavo", "odiano", "peggio", "peggiore", "vietato", "colpa", "chiuso",
    "chiudere", "vuoto", "vuota", "saltato", "saltati", "disdetto", "scappano",
    "rifiutato", "ultimo", "ultimi", "troppo", "mancava", "manca",
}

# La tensione parlata più comune non è una parola ma una frase rivolta a chi
# guarda: una negazione su di lui ("non ti vergogni", "non hai mai") o una
# domanda in seconda persona ("Ti vuoi sbrigare a prenotare?").
NEG_YOU_RE = re.compile(
    r"(?i)\bnon (?:ti|te|vi|ve|hai|sei|devi|puoi|sai|vuoi|fai|stai|avete|siete|"
    r"dovete|potete|volete|sapete|fate|state)\b")

# Aperture che spendono il primo secondo a non dire niente.
WEAK_OPENERS = [
    "allora", "dunque", "ok", "okay", "ciao", "ehi", "hey", "salve", "buongiorno",
    "buonasera", "raga", "ragazzi", "benvenuti", "bentornati", "oggi",
    "praticamente", "sinceramente", "volevo", "voglio", "vorrei", "uno dei",
    "una delle", "avete mai", "hai mai", "sapevi", "sapete", "lo sapevi",
    "in questo", "nel video", "la cosa", "c'è", "ci sono", "questo è", "questa è",
    "diciamo", "beh", "eh", "parliamo", "vediamo", "immagina", "immaginate",
    "quando si", "se avete", "vi volevo", "ti volevo", "come sapete",
]

# Imperativi che si guadagnano la prima posizione.
IMPERATIVES = {
    "smetti", "smettila", "ruba", "rubate", "copia", "copiati", "copiate",
    "salvati", "salvatevi", "cancella", "prova", "provate", "guarda", "guardate",
    "leggi", "salva", "usa", "fai", "fate", "scrivi", "manda", "prendi", "inizia",
    "comincia", "metti", "controlla", "passa", "prenota", "segnati", "evita",
    "evitate", "occhio", "ascolta", "ascoltate", "chiedi", "togli", "mai",
}

YOU_RE = re.compile(
    r"\b(?:tu|te|ti|tuo|tua|tuoi|tue|voi|vi|ve|vostro|vostra|vostri|vostre|"
    r"hai|sei|fai|vai|puoi|devi|vuoi|sai|stai|avete|siete|fate|potete|dovete|"
    r"volete|sapete|state)\b|\b\w{3,}(?:arti|erti|irti|arvi|ervi|irvi)\b",
    re.IGNORECASE)
ME_RE = re.compile(
    r"\b(?:io|me|mi|mio|mia|miei|mie|noi|ci|nostro|nostra|nostri|nostre|ho|"
    r"abbiamo|faccio|facciamo|ero|eravamo|avevo|avevamo|\w{2,}iamo)\b|\b[lm]['’]ho\b",
    re.IGNORECASE)

# Da scartare subito: chi apre così ha perso il primo secondo.
DISCARD = re.compile(
    r"(?i)^\s*(?:ciao|salve|buongiorno|buonasera|ehi|hey|bentornat[io]|benvenut[io])\b"
    r"|\bciao (?:ragazzi|a tutti|raga)\b"
    r"|\boggi (?:vi|ti) (?:parlo|parlerò|voglio parlare|mostro|spiego|racconto|faccio vedere)\b"
    r"|\b(?:in|nel) (?:questo|quest['’]|il) (?:video|reel|post)\b|\bnel video di oggi\b")
DEALBREAKERS = [
    (DISCARD,
     "Saluto o preambolo (\"Ciao ragazzi\", \"Oggi vi parlo di\", \"In questo video\"). "
     "Scartalo: parti dalla frase a cui arriveresti al sesto secondo."),
    (re.compile(r"(?i)^\s*(?:non scorrere|non scrollare|fermati|aspetta[,!.]? non)"),
     "Apre con \"non scorrere\". Chiedere attenzione dimostra che non te la sei guadagnata."),
    (HASHTAG_RE,
     "Hashtag nell'hook. Gli hashtag vanno in fondo alla caption, se proprio."),
    (EMOJI_RE,
     "Emoji nell'hook. A schermo, a dimensione da hook, c'è spazio per le parole o per un'emoji, non per entrambe."),
]


def clamp(n):
    """Tiene un punteggio tra 0 e 100.

    Parametri:
        n: il punteggio calcolato, anche fuori scala.

    Restituisce:
        n riportato nell'intervallo 0-100.
    """
    return max(0.0, min(100.0, n))


def words(text):
    # "2.000" detto è una parola sola, quindi qui è una parola sola.
    """Divide un testo in parole, numeri e simboli (€, $, %).

    I numeri con il punto delle migliaia ("2.000") restano una parola sola,
    perché si dicono come una parola sola.

    Parametri:
        text: il testo dell'hook.

    Restituisce:
        la lista delle parole, con maiuscole e apostrofi originali.
    """
    return WORD_RE.findall(re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", text))


def _low(w):
    """Mette una parola in minuscolo e uniforma l'apostrofo tipografico (’ -> ').

    Serve a confrontare le parole dell'hook con i lessici (STAKES, WEAK_OPENERS,
    IMPERATIVES) senza badare a come sono scritte.

    Parametri:
        w: la parola.

    Restituisce:
        la parola normalizzata.
    """
    return w.lower().replace("’", "'")


def check_length(text, schermo=False):
    """Controllo LENGTH: l'hook si dice in tre-quattro secondi?

    Conta le sillabe con sillabe.count. Tra 11 e 26 sillabe (circa 1,8-4,4
    secondi a 6 sillabe al secondo) vale 100; sotto perde 9 punti per sillaba
    mancante, sopra 5 per sillaba in più. Se l'hook è solo testo a schermo e
    supera i 60 caratteri (più di due righe grandi) perde altri 12 punti.

    Parametri:
        text: il testo dell'hook.
        schermo: True se l'hook è solo scritto a schermo e non detto a voce.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con parole, sillabe, caratteri
        e secondi stimati).
    """
    syl = sillabe.count(text)
    secs = syl / SPS
    chars = len(text.strip())
    # Finestra buona: 11-26 sillabe, cioè ~1,8-4,4 secondi a 6 sillabe/s
    # (la stessa finestra in secondi delle 5-12 parole dell'originale).
    if 11 <= syl <= 26:
        score = 100.0
    elif syl < 11:
        score = clamp(100 - (11 - syl) * 9)
    else:
        score = clamp(100 - (syl - 26) * 5)
    if schermo and chars > 60:           # più di due righe di testo grande a schermo
        score -= 12
    return clamp(score), (f"{len(words(text))} parole, {syl} sillabe, {chars} caratteri, "
                          f"~{secs:.1f}s detto (meglio 11-26 sillabe)")


def _spoken(low):
    """Trova i numeri detti a parole e le parole di soldi.

    Per esempio "trenta", "duemila", "metà", "euro", "sconto": sono concreti
    quanto una cifra scritta.

    Parametri:
        low: la lista delle parole dell'hook, già in minuscolo.

    Restituisce:
        la lista delle parole trovate.
    """
    return [w for w in low if SPOKEN_NUMBER_RE.fullmatch(w) or w in MONEY_WORDS]


def check_specificity(text):
    """Controllo SPECIFICITY: l'hook contiene qualcosa di concreto?

    Conta gli elementi verificabili: cifre (con o senza unità, come "3 giorni" o
    "15 €"), nomi propri, numeri detti a parole, parole di soldi, giorni e mesi.
    Nessun elemento vale 15; ogni elemento aggiunge 30 punti a partire da 45.

    Parametri:
        text: il testo dell'hook.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con gli elementi trovati).
    """
    nums = [n.strip() for n in NUMBER_RE.findall(text) if n.strip()]
    propers = set(PROPER_RE.findall(text))
    low = [_low(w) for w in words(text)]
    spoken = [w for w in _spoken(low) if not any(w in n.lower() for n in nums)]
    # Giorni e mesi si scrivono minuscoli in italiano, ma sono concreti quanto un nome.
    cal = [c.lower() for c in CALENDAR_RE.findall(text) if c not in propers]
    hits = len(nums) + len(propers) + len(spoken) + len(cal)
    score = 15.0 if hits == 0 else clamp(45 + hits * 30)
    found = ", ".join(nums[:2] + sorted(propers)[:2] + spoken[:2] + cal[:1])
    return score, (f"{hits} elementi concreti" + (f": {found}" if found else
                   " - niente numero, niente nome, niente di verificabile"))


def check_stakes(text):
    """Controllo STAKES: c'è qualcosa in gioco per chi guarda?

    Cerca le parole di tensione del lessico STAKES (errore, perso, costa,
    senza, mai...), un prezzo scritto in cifre, e una negazione o una domanda
    rivolta a chi guarda ("non ti vergogni...?"). Nessun segnale vale 20, uno
    70, due o più 100.

    Parametri:
        text: il testo dell'hook.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con i segnali trovati).
    """
    w = [_low(x).strip("'") for x in words(text)]
    markers = sorted({x for x in w if x in STAKES})
    if re.search(r"€\s?\d|\d\s?(?:€|euro\b)", text, re.IGNORECASE):
        markers.append("un prezzo")
    domande = re.findall(r"[^.!?]*\?", text)
    if NEG_YOU_RE.search(text) or any(YOU_RE.search(d) for d in domande):
        markers.append("si rivolge a chi guarda")
    n = len(markers)
    score = {0: 20.0, 1: 70.0}.get(n, 100.0)
    detail = f"{n} elementi di tensione" + (f": {', '.join(markers[:4])}" if markers else
                                            " - in questa frase non c'è niente in gioco")
    return clamp(score), detail


def check_frontload(text):
    """Controllo FRONTLOAD: la parola interessante arriva subito?

    Cerca la posizione della prima "parola chiave" (una parola di tensione, un
    numero, una parola di soldi o un nome proprio): entro la quarta parola vale
    100, entro la settima 70, dopo 40, se manca 30. Toglie 30 punti se l'hook apre
    con una parola debole del lessico WEAK_OPENERS ("allora", "oggi", "ciao"...).

    Parametri:
        text: il testo dell'hook.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione con la posizione trovata).
    """
    w = words(text)
    if not w:
        return 0.0, "vuoto"
    low = [_low(x) for x in w]
    opener = " ".join(low[:2])
    penalty = 0
    hit_opener = None
    for weak in WEAK_OPENERS:
        if opener == weak or opener.startswith(weak + " ") or low[0] == weak:
            penalty, hit_opener = 30, weak
            break
    payload = None
    for i, token in enumerate(low):
        if (token.strip("'") in STAKES or SPOKEN_NUMBER_RE.fullmatch(token) or token in MONEY_WORDS
                or NUMBER_RE.match(w[i]) or (i and PROPER_RE.match(w[i]))):
            payload = i
            break
    if payload is None:
        base = 30.0
        where = "nessuna parola-chiave in tutta la frase"
    elif payload <= 3:
        base = 100.0
        where = f"parola-chiave alla posizione {payload + 1}"
    elif payload <= 6:
        base = 70.0
        where = f"parola-chiave alla posizione {payload + 1}, si può anticipare"
    else:
        base = 40.0
        where = f"parola-chiave alla posizione {payload + 1}, troppo tardi"
    detail = where + (f"; apertura debole \"{hit_opener}\"" if hit_opener else "")
    return clamp(base - penalty), detail


def check_address(text):
    """Controllo ADDRESS: l'hook parla a qualcuno?

    Vale 100 se si rivolge a chi guarda (tu, voi, verbi in seconda persona),
    90 se apre con un imperativo ("Prova", "Smetti", "Non fare"), 70 se è in
    prima persona, 35 se è tutto in terza persona.

    Parametri:
        text: il testo dell'hook.

    Restituisce:
        una coppia (punteggio 0-100, spiegazione).
    """
    w = [_low(x) for x in words(text)]
    if YOU_RE.search(text):
        return 100.0, "parla a chi guarda"
    if w and (w[0] in IMPERATIVES or (w[0] == "non" and len(w) > 1
                                       and re.search(r"(?:are|ere|ire)$", w[1]))):
        return 90.0, f"apre con un imperativo (\"{' '.join(w[:2]) if w[0] == 'non' else w[0]}\")"
    if ME_RE.search(text):
        return 70.0, "prima persona, nessuno a cui è rivolto"
    return 35.0, "terza persona, non c'è nessuno nella stanza"


CHECKS = ["LENGTH", "SPECIFICITY", "STAKES", "FRONTLOAD", "ADDRESS"]


def run(text, schermo=False):
    """Valuta un hook su tutte e cinque le proprietà e dà il verdetto.

    Il punteggio finale è 0,6 x la media dei cinque controlli + 0,4 x il più
    basso, meno 15 punti per ogni bloccante (saluti e preamboli, "non
    scorrere", hashtag, emoji). Un saluto o un preambolo ("Ciao ragazzi", "Oggi
    vi parlo di", "In questo video") porta il punteggio a 25 al massimo e il
    verdetto a SCARTA. Altrimenti il verdetto è FORTE (almeno 70, nessun
    controllo sotto 55, nessun bloccante), OK (almeno 50) o DEBOLE.

    Parametri:
        text: il testo dell'hook.
        schermo: True se l'hook è solo scritto a schermo (vedi check_length).

    Restituisce:
        una quaterna (risultati dei cinque controlli come dizionario nome ->
        (punteggio, spiegazione), punteggio finale, verdetto, lista dei
        messaggi dei bloccanti).
    """
    results = {
        "LENGTH": check_length(text, schermo),
        "SPECIFICITY": check_specificity(text),
        "STAKES": check_stakes(text),
        "FRONTLOAD": check_frontload(text),
        "ADDRESS": check_address(text),
    }
    flags = [msg for pattern, msg in DEALBREAKERS if pattern.search(text)]
    scores = [results[c][0] for c in CHECKS]
    # La proprietà più debole fa da tetto, come in detect.py: ne basta una
    # sbagliata perché il pollice continui a scorrere.
    overall = statistics.mean(scores) * 0.6 + min(scores) * 0.4 - len(flags) * 15
    overall = clamp(overall)
    if DISCARD.search(text):
        overall = min(overall, 25.0)
        verdict = "SCARTA"
    else:
        verdict = "FORTE" if overall >= 70 and min(scores) >= 55 and not flags else (
            "OK" if overall >= 50 else "DEBOLE")
    return results, overall, verdict, flags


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


def render_one(text, results, overall, verdict, flags, out=sys.stdout):
    """Stampa la scheda completa di un solo hook.

    Una riga per controllo con barra, punteggio e spiegazione; poi il punteggio
    finale, il verdetto, i bloccanti e, se l'hook non è FORTE, la proprietà più
    debole da sistemare.

    Parametri:
        text: il testo dell'hook.
        results: i risultati dei cinque controlli (dal primo valore di run).
        overall: il punteggio finale.
        verdict: il verdetto (FORTE, OK, DEBOLE, SCARTA).
        flags: i messaggi dei bloccanti.
        out: dove stampare (di default lo schermo).

    Restituisce:
        niente.
    """
    print("\nPUNTEGGIO HOOK", file=out)
    print("=" * 62, file=out)
    print(f"  \"{text.strip()}\"\n", file=out)
    for name in CHECKS:
        score, detail = results[name]
        print(f"  {name:<13} {bar(score)} {score:5.1f}", file=out)
        print(f"  {'':<13} {detail}", file=out)
    print("-" * 62, file=out)
    print(f"  {'PUNTEGGIO':<13} {bar(overall)} {overall:5.1f}   {verdict}", file=out)
    for f in flags:
        print(f"\n  BLOCCANTE  {f}", file=out)
    if verdict != "FORTE":
        weakest = min(CHECKS, key=lambda c: results[c][0])
        print(f"\n  Proprietà più debole: {weakest}. Sistema quella e riprova.", file=out)
    print("", file=out)


def render_table(rows, out=sys.stdout):
    """Stampa la classifica di più hook, dal punteggio più alto.

    Per ogni hook: punteggio, verdetto, testo (accorciato oltre 62 caratteri),
    proprietà più debole e bloccanti. In fondo ricorda che il punteggio trova gli
    errori evidenti ma non prevede le visualizzazioni.

    Parametri:
        rows: la lista degli hook già valutati e ordinati (dizionari con hook,
            score, verdict, weakest, checks, flags).
        out: dove stampare (di default lo schermo).

    Restituisce:
        niente.
    """
    print("\nCLASSIFICA HOOK\n" + "=" * 78, file=out)
    for i, r in enumerate(rows, 1):
        mark = "->" if i == 1 else "  "
        hook = r["hook"] if len(r["hook"]) <= 62 else r["hook"][:59] + "..."
        print(f"{mark} {r['score']:5.1f} {r['verdict']:<7} {hook}", file=out)
        print(f"        più debole: {r['weakest']} ({r['checks'][r['weakest']]['score']:.0f})", file=out)
        for f in r["flags"]:
            print(f"        bloccante: {f}", file=out)
    print("\nIl punteggio trova gli errori evidenti, non prevede le visualizzazioni.\n"
          "Scarta i SCARTA e sistema i bloccanti; tra gli altri scegli tu.\n",
          file=out)


def main():
    """Punto d'ingresso da riga di comando.

    Legge gli hook da --hook (uno solo), da un file o dallo standard input (uno
    per riga), li valuta con run e stampa la scheda (un hook), la classifica
    (più hook) o il JSON (--json). Con --schermo li valuta come testo a schermo.

    Parametri:
        nessuno (legge sys.argv).

    Restituisce:
        niente: esce con 0 se il migliore arriva a 70, con 1 se no, con 2 se non
        c'è niente da valutare.
    """
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Punteggio di un hook su cinque proprietà.")
    ap.add_argument("input", nargs="?", default="-", help="file con un hook per riga, oppure -")
    ap.add_argument("--hook", help="valuta un solo hook passato da riga di comando")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--schermo", action="store_true",
                    help="l'hook è solo testo a schermo, non detto a voce")
    args = ap.parse_args()

    if args.hook:
        lines = [args.hook]
    else:
        raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
    if not lines:
        print("niente da valutare", file=sys.stderr)
        sys.exit(2)

    payload = []
    for line in lines:
        results, overall, verdict, flags = run(line, args.schermo)
        payload.append({
            "hook": line,
            "checks": {k: {"score": round(v[0], 1), "detail": v[1]} for k, v in results.items()},
            "weakest": min(CHECKS, key=lambda c: results[c][0]),
            "flags": flags,
            "score": round(overall, 1),
            "verdict": verdict,
        })

    if args.json:
        print(json.dumps(payload if len(payload) > 1 else payload[0], indent=2, ensure_ascii=False))
        return

    if len(payload) == 1:
        results, overall, verdict, flags = run(lines[0], args.schermo)
        render_one(lines[0], results, overall, verdict, flags)
    else:
        render_table(sorted(payload, key=lambda r: -r["score"]))

    sys.exit(0 if max(p["score"] for p in payload) >= 70 else 1)


if __name__ == "__main__":
    main()
