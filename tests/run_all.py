#!/usr/bin/env python3
"""Esegue tutti i test e la calibrazione. Esce con 1 se un test fallisce.

Uso:  python tests/run_all.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = ["test_human.py", "test_hook.py", "test_caption.py", "calibra_durata.py"]


def main():
    """Lancia uno dopo l'altro tutti i test e la calibrazione.

    Ogni file gira come programma a parte, con l'uscita in UTF-8. Alla fine
    stampa "TUTTI I TEST PASSATI" oppure l'elenco di quelli falliti.

    Parametri:
        nessuno.

    Restituisce:
        0 se sono passati tutti, 1 se ne è fallito almeno uno.
    """
    failed = []
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for name in TESTS:
        code = subprocess.call([sys.executable, os.path.join(HERE, name)], cwd=HERE, env=env)
        if code:
            failed.append(name)
    print("\n" + ("TUTTI I TEST PASSATI" if not failed else "FALLITI: " + ", ".join(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
