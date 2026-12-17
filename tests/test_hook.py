#!/usr/bin/env python3
"""
Test di ig-reel (hookscore.py, hooks.json, beats.py, sillabe.py).

  (a) hookscore.py: gli hook scarsi prendono meno di quelli buoni.
      Si riporta l'AUC come fa l'autore originale: la probabilità che un
      hook buono preso a caso batta uno scarso (0.50 = moneta, 1.00 = perfetto).
      Si confronta anche con lo script originale inglese sullo stesso corpus.
      Se gli hook buoni hanno account e visualizzazioni (hook veri), misura
      anche i successi contro i flop dello stesso account.
      Le AUC sono misure: si stampano con un AVVISO se la versione italiana fa
      peggio dell'originale, ma non fanno fallire il test. Falliscono solo i
      controlli sul comportamento (preamboli scartati, hook di riferimento).
  (b) hooks.json: ogni esempio e ogni variante parlata viene riconosciuta
      come il suo formato, seguendo classify_order; quanti hook buoni del
      corpus riesce a classificare.
  (c) beats.py / sillabe.py: conteggio sillabe e durata.

Gli hook buoni in hook.json possono essere frasi semplici oppure oggetti
{"account", "follower", "mediana", "visualizzazioni", "hook", "tipo", "gruppo"}.
"gruppo" è "sviluppo" o "verifica": di default si usano solo quelli di
sviluppo (e quelli senza gruppo); il gruppo verifica si guarda una volta sola,
a regole finite.

Uso:  python tests/test_hook.py              # gruppo sviluppo
      python tests/test_hook.py --verifica   # gruppo verifica, una volta sola
      python tests/test_hook.py --tutti      # tutti gli account insieme
"""
import json
import os
import random
import re
import statistics
import sys

from _util import ROOT, Checker, auc, load_corpus, load_skill_module

hs = load_skill_module("ig-reel", "hookscore")
bt = load_skill_module("ig-reel", "beats")
sil = load_skill_module("ig-reel", "sillabe")


ORIGINAL = os.path.join(ROOT, "tests", "originale", "hookscore.py")


def original_scores(hooks):
    """Punteggi dello script originale inglese, dalla copia in tests/originale/."""
    with open(ORIGINAL, encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "hookscore_originale"}
    exec(compile(src, "hookscore_originale.py", "exec"), ns)
    return [ns["run"](h)[1] for h in hooks]


def hook_text(entry):
    return entry if isinstance(entry, str) else entry["hook"]


def is_screen(entry):
    """True se l'hook era solo testo a schermo (tipo "schermo" nel corpus)."""
    return isinstance(entry, dict) and entry.get("tipo") == "schermo"


def warn_if_worse(name, ours, original, indent="  "):
    """Stampa un avviso, senza far fallire il test, se la versione italiana
    fa peggio dell'originale o non fa meglio di una moneta."""
    if ours < original:
        print(f"{indent}AVVISO  {name}: la versione italiana ({ours:.2f}) fa peggio "
              f"dell'originale ({original:.2f})")
    if ours <= 0.50:
        print(f"{indent}AVVISO  {name}: {ours:.2f}, non meglio di una moneta")


def pair_auc(per_account, key):
    """AUC solo su coppie (successo, flop) dello stesso account."""
    wins, pairs = 0.0, 0
    for top, bottom in per_account.values():
        for a in top:
            for b in bottom:
                va, vb = key(a), key(b)
                wins += 1.0 if va > vb else 0.5 if va == vb else 0.0
                pairs += 1
    return (wins / pairs if pairs else None), pairs


def bootstrap_interval(per_account, key, rounds=2000, seed=42):
    """Intervallo al 95% dell'AUC successi contro flop, ricampionando prima gli
    account e poi i reel dentro ogni account. Seme fisso: stesso risultato a
    ogni giro."""
    rnd = random.Random(seed)
    accounts = sorted(per_account)
    values = []
    for _ in range(rounds):
        sample = {}
        for n, acc in enumerate(rnd.choice(accounts) for _ in accounts):
            top, bottom = per_account[acc]
            sample[(acc, n)] = ([rnd.choice(top) for _ in top], [rnd.choice(bottom) for _ in bottom])
        values.append(pair_auc(sample, key)[0])
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values))]


def hits_vs_flops(entries):
    """Per ogni account: metà dei reel con più visualizzazioni contro metà con
    meno. Con un numero dispari, quello in mezzo resta fuori."""
    by_acc = {}
    for e in entries:
        if isinstance(e, dict) and e.get("account") and e.get("visualizzazioni") is not None:
            by_acc.setdefault(e["account"], []).append(e)
    out = {}
    for acc, rows in by_acc.items():
        rows = sorted(rows, key=lambda r: -r["visualizzazioni"])
        half = len(rows) // 2
        if half:
            out[acc] = (rows[:half], rows[-half:])
    return out


def main():
    verifica = "--verifica" in sys.argv[1:]
    tutti = "--tutti" in sys.argv[1:]
    data = load_corpus("hook.json")
    wanted = "sviluppo e verifica" if tutti else "verifica" if verifica else "sviluppo"
    good_entries = [e for e in data["buoni"]
                    if tutti or (e.get("gruppo", "sviluppo") if isinstance(e, dict) else "sviluppo") == wanted]
    good = [hook_text(e) for e in good_entries]
    bad = [hook_text(e) for e in data["scarsi"]]
    if verifica or tutti:
        print("\nATTENZIONE: include il gruppo verifica. Va guardato una volta sola, a regole finite.")

    c = Checker(f"ig-reel: hookscore.py sul corpus ({len(good)} buoni, {len(bad)} scarsi, gruppo {wanted})")
    gs = [hs.run(hook_text(e), is_screen(e))[1] for e in good_entries]
    bs = [hs.run(h)[1] for h in bad]
    a = auc(gs, bs)
    med = statistics.median(gs)
    below = sum(1 for b in bs if b < med)
    print(f"  AUC buoni vs scarsi:            {a:.2f}")
    print(f"  scarsi sotto la mediana buoni:  {below}/{len(bs)}  (mediana buoni {med:.1f})")
    print(f"  media buoni {statistics.mean(gs):.1f}, media scarsi {statistics.mean(bs):.1f}")
    orig = original_scores(good + bad)
    oa = auc(orig[:len(good)], orig[len(good):])
    print(f"  stesso corpus, script originale inglese: AUC {oa:.2f}")
    # Il confronto non deve più sparire in silenzio: se l'originale manca, il test fallisce.
    c.check(len(orig) == len(good) + len(bad), "punteggi dello script originale mancanti")
    # Le AUC sugli hook veri sono misure, non interruttori: si stampano sempre,
    # con un avviso se la versione italiana fa peggio dell'originale, ma non
    # fanno fallire il test. Falliscono solo i controlli sul comportamento.
    warn_if_worse("buoni vs scarsi", a, oa)
    if statistics.mean(gs) <= statistics.mean(bs):
        print("  AVVISO  la media dei buoni non supera quella degli scarsi")

    for h in ["Ciao ragazzi, oggi vi parlo di barba.", "Oggi vi parlo di prenotazioni.",
              "In questo video vi mostro la sfumatura.", "Ciao ragazzi, sono Marco.",
              "Ciao, sono Marco e oggi vi parlo di barba.", "Ciao, benvenuti nel salone."]:
        c.check(hs.run(h)[2] == "SCARTA", f"non scartato subito: {h!r}")
    ref = hs.run("Abbiamo venduto 200 zaini in 3 giorni senza fare pubblicità")
    print(f"  hook di riferimento (zaini): {ref[1]:.1f} {ref[2]}, STAKES {ref[0]['STAKES'][0]:.0f}")
    c.check(ref[1] >= 70, f"hook di riferimento sotto 70: {ref[1]:.1f}")

    print("\n  buoni più bassi / scarsi più alti:")
    for s, h in sorted(zip(gs, good))[:3]:
        print(f"    buono  {s:5.1f}  {h}")
    for s, h in sorted(zip(bs, bad), reverse=True)[:3]:
        print(f"    scarso {s:5.1f}  {h}")

    # Successi contro flop dello stesso account (solo con hook veri).
    per_acc = hits_vs_flops(good_entries)
    if per_acc:
        scores = {id(e): hs.run(e["hook"], is_screen(e)) for top, bottom in per_acc.values() for e in top + bottom}
        flat = [e for top, bottom in per_acc.values() for e in top + bottom]
        orig_map = dict(zip([id(e) for e in flat], original_scores([e["hook"] for e in flat])))
        a_it, pairs = pair_auc(per_acc, lambda e: scores[id(e)][1])
        a_or, _ = pair_auc(per_acc, lambda e: orig_map[id(e)])
        print(f"\n  SUCCESSI CONTRO FLOP DELLO STESSO ACCOUNT ({len(per_acc)} account, {pairs} coppie)")
        lo, hi = bootstrap_interval(per_acc, lambda e: scores[id(e)][1])
        print(f"    AUC versione italiana  {a_it:.2f}   (intervallo al 95%: {lo:.2f} – {hi:.2f})")
        print(f"    AUC script originale   {a_or:.2f}   (l'autore, in inglese: 0.56)")
        warn_if_worse("successi contro flop", a_it, a_or, indent="    ")
        print("    per controllo: " + "  ".join(
            f"{k} {pair_auc(per_acc, lambda e, k=k: scores[id(e)][0][k][0])[0]:.2f}" for k in hs.CHECKS))
        for acc, (top, bottom) in sorted(per_acc.items()):
            a_acc, _ = pair_auc({acc: (top, bottom)}, lambda e: scores[id(e)][1])
            print(f"    {acc:<24} {a_acc:.2f}  ({len(top)} alti, {len(bottom)} bassi)")
        if len(per_acc) < 3 or len(flat) < 30:
            print("    Pochi dati (servono almeno 3 account e 30 reel): non reggono una conclusione.")
    ok1 = c.summary()

    # (b) Formati.
    c2 = Checker("ig-reel: riconoscimento dei 26 formati (hooks.json)")
    hooks = json.load(open(os.path.join(ROOT, "skills", "ig-reel", "hooks.json"), encoding="utf-8"))
    by_id = {h["id"]: h for h in hooks["hooks"]}
    order = [(i, re.compile(by_id[i]["match"], re.IGNORECASE)) for i in hooks["classify_order"]]

    def classify(text):
        for i, rx in order:
            if rx.search(text):
                return i
        return None

    c2.check(len(by_id) == 26, f"i formati non sono 26: {len(by_id)}")
    for h in hooks["hooks"]:
        for field in ("template", "example", "on_screen", "best_for", "trap", "match"):
            c2.check(bool(h.get(field)), f"formato {h['id']}: manca {field}")
        c2.check(len(h["on_screen"].split()) <= 6, f"formato {h['id']}: testo a schermo oltre 6 parole")
        c2.check(classify(h["example"]) == h["id"],
                 f"formato {h['id']}: esempio classificato come {classify(h['example'])}")
    var = load_corpus("hook_formati.json")["varianti"]
    right = 0
    for v in var:
        got = classify(v["testo"])
        right += got == v["id"]
        c2.check(got == v["id"], f"variante del formato {v['id']} classificata come {got}: {v['testo']!r}")
    print(f"  varianti parlate riconosciute: {right}/{len(var)}")
    unclassified = [h for h in good if classify(h) is None]
    print(f"  hook buoni del corpus classificati: {len(good) - len(unclassified)}/{len(good)}"
          f" = {(len(good) - len(unclassified)) * 100 / max(len(good), 1):.0f}%"
          "   (l'autore, in inglese, su hook veri: 49%)")
    for h in unclassified[:10]:
        print(f"    non classificato: {h[:90]}")
    ok2 = c2.summary()

    # (c) Sillabe e durata.
    c3 = Checker("ig-reel: sillabe e durata (sillabe.py, beats.py)")
    for word, n in [("prenotazione", 5), ("barbiere", 3), ("sfumatura", 4), ("piede", 2),
                    ("paese", 3), ("figlio", 2), ("giorni", 2), ("scienza", 2), ("quando", 2),
                    ("aiuola", 3), ("ciao", 2)]:
        c3.check(sil.count(word) == n, f"{word}: {sil.count(word)} sillabe invece di {n}")
    for num, spelled in [("200", "duecento"), ("21", "ventuno"), ("38", "trentotto"),
                         ("2.000", "duemila"), ("1.500", "millecinquecento"), ("9:30", "nove e trenta")]:
        c3.check(sil.spell_number(num) == spelled, f"{num} -> {sil.spell_number(num)}")
    a1 = bt.analyse("Ho perso 600 euro a ottobre.\nEcco perché.", sps=6.0)
    c3.check(abs(a1["total_seconds"] - a1["total_syllables"] / 6.0) < 0.01, "durata != sillabe / sps")
    long_hook = bt.analyse("Volevo raccontarvi oggi la storia di come abbiamo deciso di rinnovare completamente il nostro salone.\nFine.")
    c3.check(any("oltre i 3s" in f for f in long_hook["beats"][0]["flags"]), "hook lungo non segnalato")
    loop = bt.analyse("Gli appuntamenti saltati mi costavano 600 euro.\nScrivimi APPUNTAMENTO.")
    c3.check(any(n.startswith("Loop") for n in loop["notes"]), "loop non riconosciuto tra singolare e plurale")
    ok3 = c3.summary()
    return ok1 and ok2 and ok3


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
