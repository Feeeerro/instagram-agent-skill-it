#!/usr/bin/env python3
"""
sillabe.py - conta le sillabe di un testo italiano come verrebbe detto ad alta
voce. Lo usano beats.py (durata delle battute) e hookscore.py (lunghezza
dell'hook).

Perché le sillabe e non le parole: l'italiano ha parole più lunghe
dell'inglese ("prenotazione" sono 5 sillabe, "booking" 2), quindi una stima a
parole al minuto presa dall'inglese sbaglia di molto. Le sillabe misurano
quello che la bocca deve fare davvero.

Come conta, in breve:
  - i numeri si leggono come si dicono: "200" -> duecento (4), "9:30" ->
    nove e trenta (5), "€" -> euro (2), "%" -> per cento (3);
  - ogni gruppo di vocali vale una sillaba per ogni vocale "forte"
    (a, e, o, e le vocali accentate); i e u non accentate accanto a un'altra
    vocale fanno dittongo e non contano a parte ("piede" 2, "buono" 2);
  - ci/gi/sci/gli davanti a vocale: la i è solo grafica ("ciao" 1, "figlio" 2);
  - due vocali forti vicine sono iato ("paese" 3, "poeta" 3).

È un'approssimazione. Sbaglia gli iati con la i o la u accentate e non
scritte ("mio" lo conta 1 invece di 2, "paura" 2 invece di 3). Su un testo di
qualche frase gli errori si compensano abbastanza da pianificare un montaggio,
non da sostituire il cronometro.

Uso
  python3 sillabe.py "Abbiamo venduto 200 zaini in 3 giorni"
"""

import re
import sys

VOWELS = "aeiouàèéìíòóùú"
STRONG = set("aeoàèéìíòóùú")
WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’][A-Za-zÀ-ÖØ-öø-ÿ]+)*|\d+(?:[.,:]\d+)*|[€%$]")

_UNITS = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove",
          "dieci", "undici", "dodici", "tredici", "quattordici", "quindici", "sedici",
          "diciassette", "diciotto", "diciannove"]
_TENS = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta",
         "ottanta", "novanta"]


def number_words(n):
    """Scrive un numero intero in lettere, come si dice in italiano.

    Serve a contare le sillabe dei numeri: "200" scritto è una parola, detto è
    "duecento", quattro sillabe. Copre quanto basta per prezzi, orari e quantità,
    fino ai milioni. Si chiama da sola per le parti del numero (centinaia,
    migliaia).

    Parametri:
        n: intero da 0 in su.

    Restituisce:
        la stringa in lettere, per esempio 21 -> "ventuno", 1500 ->
        "millecinquecento".
    """
    if n < 20:
        return _UNITS[n]
    if n < 100:
        t, u = divmod(n, 10)
        word = _TENS[t]
        if u in (1, 8):
            word = word[:-1]                      # ventuno, trentotto
        return word + (_UNITS[u] if u else "")
    if n < 1000:
        h, rest = divmod(n, 100)
        return ("" if h == 1 else _UNITS[h]) + "cento" + (number_words(rest) if rest else "")
    if n < 1_000_000:
        th, rest = divmod(n, 1000)
        head = "mille" if th == 1 else number_words(th) + "mila"
        return head + (number_words(rest) if rest else "")
    mil, rest = divmod(n, 1_000_000)
    head = "un milione" if mil == 1 else number_words(mil) + " milioni"
    return head + (" " + number_words(rest) if rest else "")


def spell_number(token):
    """Legge ad alta voce un numero così come compare nel testo.

    Riconosce i formati che si trovano in un hook o in uno script: orari
    ("9:30" -> "nove e trenta"), migliaia con il punto ("2.000" -> "duemila"),
    decimali ("1,20" -> "uno e venti") e numeri di telefono, che si leggono cifra
    per cifra.

    Parametri:
        token: il numero com'è scritto, solo cifre e separatori (. , :).

    Restituisce:
        la stringa in lettere, parole separate da spazi.
    """
    if ":" in token:                                  # orario
        parts = [p for p in token.split(":") if p]
        return " e ".join(number_words(int(p)) for p in parts if p.isdigit())
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):  # 2.000, 1.200.000
        return number_words(int(token.replace(".", "")))
    if "," in token or "." in token:                  # decimale: 1,20  2.5
        a, b = re.split(r"[.,]", token, maxsplit=1)
        return number_words(int(a)) + " e " + number_words(int(b.lstrip("0") or "0"))
    if len(token) > 9:                                # un telefono si legge cifra per cifra
        return " ".join(_UNITS[int(c)] for c in token)
    return number_words(int(token))


def word_syllables(word):
    """Conta le sillabe di una sola parola italiana.

    Ogni gruppo di vocali vale una sillaba per ogni vocale "forte" (a, e, o e le
    accentate); i e u non accentate accanto a un'altra vocale fanno dittongo.
    Prima toglie le lettere solo grafiche: la i di ci/gi/sci/gli davanti a vocale
    ("ciao" 1) e la u di qu/gu ("quando" 2). È un'approssimazione: "mio" lo conta
    1 invece di 2.

    Parametri:
        word: la parola, maiuscole e apostrofi ammessi.

    Restituisce:
        il numero di sillabe (almeno 1 se la parola ha lettere, 0 se non ne ha).
    """
    w = word.lower().replace("’", "'")
    w = re.sub(r"[^a-zà-ÿ]", "", w)
    if not w:
        return 0
    # Digrammi in cui la i è solo grafica.
    w = re.sub(r"(sc|c|g)i(?=[aeouàèéòóù])", r"\1", w)
    w = re.sub(r"gli(?=[aeouàèéòóù])", "gl", w)
    # qu/gu + vocale: la u è semiconsonante.
    w = re.sub(r"([qg])u(?=[aeioàèéìòó])", r"\1", w)
    count = 0
    for run in re.findall(f"[{VOWELS}]+", w):
        strong = sum(1 for c in run if c in STRONG)
        count += max(1, strong)
    return max(1, count)


def tokens(text):
    """Divide un testo nelle parole che si pronunciano davvero.

    I simboli diventano parole ("€" -> "euro", "%" -> "per cento") e i numeri
    vengono scritti in lettere con spell_number, così il conteggio delle sillabe
    segue il parlato e non la scrittura. Se un numero non si riesce a leggere,
    resta com'è.

    Parametri:
        text: il testo da dividere.

    Restituisce:
        la lista delle parole, nell'ordine in cui si dicono.
    """
    out = []
    for t in WORD_RE.findall(text):
        if t == "€":
            out.append("euro")
        elif t == "$":
            out.append("dollari")
        elif t == "%":
            out.extend(["per", "cento"])
        elif t[0].isdigit():
            try:
                out.extend(spell_number(t).split())
            except (ValueError, IndexError):
                out.append(t)
        else:
            out.append(t)
    return out


def count(text):
    """Conta le sillabe di un testo come verrebbe detto ad alta voce.

    È la funzione che usano beats.py e hookscore.py: divide il testo con tokens e
    somma le sillabe di ogni parola con word_syllables.

    Parametri:
        text: il testo (una frase, un hook, uno script).

    Restituisce:
        il totale delle sillabe.
    """
    return sum(word_syllables(t) for t in tokens(text))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    text = " ".join(sys.argv[1:]) or sys.stdin.read()
    print(f"{count(text)} sillabe  ({' '.join(tokens(text))})")
