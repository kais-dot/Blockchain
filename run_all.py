"""Une commande rejoue tout : tests, scenario honnete, mesures, CSV.

  python run_all.py                    chaine en memoire (sans gas)
  python run_all.py --backend anvil    anvil sur 8545 et 8546 (pour E6)
"""
import argparse
import csv
import statistics
import subprocess
import sys
from pathlib import Path

from groupeb.chaine import MemoryChain
from groupeb.mesures import evasion, false_refusals
from groupeb.simulation import simulate, window_for


def write(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["memory", "anvil"], default="memory")
    ap.add_argument("--vendeurs", type=int, default=20)
    ap.add_argument("--paiements", type=int, default=10)
    ap.add_argument("--graines", type=int, default=10)
    a = ap.parse_args()
    subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)

    def make_chain(name="principale", window=50):
        if a.backend == "memory":
            return MemoryChain(window, name)
        from groupeb.evm import EvmChain
        port = 8545 if name == "principale" else 8546
        return EvmChain(f"http://127.0.0.1:{port}", window, name)

    out = Path("resultats") / a.backend
    out.mkdir(parents=True, exist_ok=True)

    rows, truth, stats = [], [], []
    for noise in (0.2, 1.0):
        for step in range(11):
            for seed in range(a.graines):
                chain = make_chain(window=window_for(a.vendeurs, a.paiements, noise))
                r, t, s = simulate(chain, step / 10, seed, a.vendeurs, a.paiements, noise=noise)
                rows += r
                truth += t
                stats.append(s)
            print(f"bruit={noise} p={step / 10:.1f} termine", flush=True)
    # Mesure 2 : la moitie des paiements n'est PAS remboursee, sinon pas de faux positif possible
    det = []
    for noise in (0.2, 1.0):
        for seed in range(a.graines):
            chain = make_chain(window=window_for(a.vendeurs, a.paiements, noise))
            det.append(simulate(chain, 0.0, seed, a.vendeurs, a.paiements, noise=noise, refund_share=0.5)[2])
    write(out / "detecteur_mixte.csv", det)
    write(out / "paiements.csv", rows)
    write(out / "verite_terrain.csv", truth)
    write(out / "detecteur.csv", stats)

    summary = []
    for noise in (0.2, 1.0):
        for step in range(11):
            sel = [s for s in stats if s["bruit"] == noise and s["p"] == step / 10]
            line = {"bruit": noise, "p": step / 10}
            for key in ("courbe1", "courbe2", "rappel", "attribution"):
                values = [s[key] for s in sel]
                line[f"{key}_moy"] = round(statistics.mean(values), 4)
                line[f"{key}_ecart_type"] = round(statistics.stdev(values), 4) if len(values) > 1 else 0
            summary.append(line)
    write(out / "courbes.csv", summary)
    write(out / "evasions.csv", [evasion(make_chain, c) for c in ("E1", "E2", "E3", "E4", "E5", "E6", "E9")])
    write(out / "faux_refus.csv", [row for theta in (0.5, 0.8, 0.9, 0.95, 1.0)
                                   for seed in range(a.graines)
                                   for row in false_refusals(make_chain, theta, seed)])
    print("Resultats dans", out)


if __name__ == "__main__":
    main()
