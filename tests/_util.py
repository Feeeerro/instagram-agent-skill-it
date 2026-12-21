"""Piccoli aiuti condivisi dai test. Solo libreria standard."""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "tests", "corpus")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_skill_module(skill, name):
    """Importa uno script di una skill senza installare niente.

    Aggiunge la cartella della skill al percorso di ricerca (così lo script trova
    i suoi vicini, come sillabe.py) e carica il file come modulo.

    Parametri:
        skill: il nome della cartella della skill (per esempio "ig-reel").
        name: il nome dello script senza ".py" (per esempio "hookscore").

    Restituisce:
        il modulo caricato, da usare come hs.run(...).
    """
    folder = os.path.join(ROOT, "skills", skill)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    spec = importlib.util.spec_from_file_location(f"{skill}_{name}", os.path.join(folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_corpus(name):
    """Legge un file di dati di prova dalla cartella tests/corpus.

    Parametri:
        name: il nome del file JSON (per esempio "hook.json").

    Restituisce:
        il contenuto del file come dizionario.
    """
    with open(os.path.join(CORPUS, name), encoding="utf-8") as fh:
        return json.load(fh)


class Checker:
    """Conta i controlli passati e falliti, stampa ogni fallimento."""

    def __init__(self, title):
        """Prepara un gruppo di controlli e ne stampa il titolo.

        Parametri:
            title: il titolo del gruppo, ripetuto anche nel riepilogo finale.

        Restituisce:
            niente.
        """
        self.title = title
        self.ok = 0
        self.failed = []
        print(f"\n{title}\n" + "=" * len(title))

    def check(self, cond, label):
        """Registra un controllo: passato se la condizione è vera.

        Se fallisce, stampa subito il messaggio.

        Parametri:
            cond: la condizione da verificare.
            label: il messaggio da stampare se fallisce.

        Restituisce:
            la condizione stessa, così si può usare anche dentro un if.
        """
        if cond:
            self.ok += 1
        else:
            self.failed.append(label)
            print(f"  FALLITO  {label}")
        return cond

    def summary(self):
        """Stampa quanti controlli del gruppo sono passati.

        Parametri:
            nessuno.

        Restituisce:
            True se non ne è fallito nessuno.
        """
        total = self.ok + len(self.failed)
        print(f"\n  {self.ok}/{total} controlli passati  ({self.title})")
        return not self.failed


def auc(pos, neg):
    """Calcola l'AUC: quanto un punteggio separa i "buoni" dagli "scarsi".

    È la probabilità che un elemento buono preso a caso prenda più di uno
    scarso preso a caso: confronta tutte le coppie, un pareggio vale mezzo
    punto. 0,50 è una moneta, 1,00 è separazione perfetta.

    Parametri:
        pos: i punteggi degli elementi buoni.
        neg: i punteggi degli elementi scarsi.

    Restituisce:
        l'AUC, tra 0 e 1.
    """
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(pos) * len(neg))
