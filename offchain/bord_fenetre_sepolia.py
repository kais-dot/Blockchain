"""Mesure 5 sur Base Sepolia : comportement au bord de la fenetre w.

Sur un vrai reseau, on ne choisit pas l'heure des blocs. On fait donc un paiement, on attend un peu
plus que w, puis on relit le registre tel qu'il etait au dernier bloc avant w et au premier bloc
apres w (lecture historique). La precision est celle des blocs (2 s sur Base Sepolia).

Usage : python offchain/bord_fenetre_sepolia.py   (RESULTATS : dossier ou completer resume_mesures.csv)
"""
import csv
import os
import time

from common import ROOT, w3
from scenario import SEED, W, pay, registre, D

STATUTS = ["UNKNOWN", "PROVISIONAL", "FINAL", "REVOKED"]


def statut(pid, bloc):
    return STATUTS[registre.functions.status(bytes.fromhex(pid[2:])).call(block_identifier=bloc)]


def main():
    print(f"Fenêtre w du registre : {W} s")
    _, pid, _, reg = pay("bord_fenetre", D["operator"])
    t0 = w3.eth.get_block(reg.blockNumber).timestamp
    print(f"Paiement inscrit au bloc {reg.blockNumber}, heure {t0} ; attente de w + quelques blocs…")
    while w3.eth.get_block("latest").timestamp < t0 + W + 6:
        time.sleep(3)

    n = reg.blockNumber
    while w3.eth.get_block(n + 1).timestamp < t0 + W:  # n = dernier bloc avant w
        n += 1
    avant, apres = n, n + 1
    ta, tp = (w3.eth.get_block(b).timestamp - t0 for b in (avant, apres))
    sa, sp = statut(pid, avant), statut(pid, apres)
    print(f"Dernier bloc avant w  : bloc {avant} (w {ta - W:+d} s) -> Vera lit {sa}")
    print(f"Premier bloc après w  : bloc {apres} (w {tp - W:+d} s) -> Vera lit {sp}")
    ok = (sa, sp) == ("PROVISIONAL", "FINAL")
    print("Conforme : PROVISIONAL juste avant w, FINAL dès w." if ok else "ÉCART avec l'attendu.")

    out = ROOT / os.environ.get("RESULTATS", "results")
    out.mkdir(parents=True, exist_ok=True)
    resume = out / "resume_mesures.csv"
    lignes = list(csv.reader(open(resume, encoding="utf-8"))) if resume.exists() else [["mesure", "valeur", "unite", "graine"]]
    lignes = [l for l in lignes if not l[0].startswith("statut_a_w")]
    lignes += [[f"statut_a_w_moins_1s (w={W}s)", f"{sa} (bloc à w{ta - W:+d} s)", "", SEED],
               [f"statut_a_w (w={W}s)", f"{sp} (bloc à w{tp - W:+d} s)", "", SEED]]
    with open(resume, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(lignes)
    print(f"Ajouté à {resume.relative_to(ROOT)}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
