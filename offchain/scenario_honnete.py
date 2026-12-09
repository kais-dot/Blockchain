"""Scenario honnete seul, pour Base Sepolia : paiement via HTTP x402, encaissement, remboursement,
puis Vera lit le registre. Aucune attente de la fenetre w : un paiement revoque se lit tout de suite.
Les autres chemins et les mesures restent faits sur Anvil (run_all.sh).

Usage : python offchain/scenario_honnete.py   (RESULTATS : dossier de sortie ; PAUSE=1 : pause entre etapes)
"""
import csv
import os
import sys

from common import ROOT, contract, send, token, w3
from scenario import D, SEED, alice, bob, capture, pay_http, refund, revoke_appele, vera

PUBLIC = "127.0.0.1" not in w3.provider.endpoint_uri  # vrai reseau : liens vers l'explorateur
EXPLORATEUR = "https://sepolia.basescan.org"
COULEUR = sys.stdout.isatty()


def c(texte, code):
    return f"\033[{code}m{texte}\033[0m" if COULEUR else texte


GRAS, VERT, JAUNE, GRIS, BLEU = "1", "1;32", "1;33", "90", "36"
STATUT = {"UNKNOWN": GRIS, "PROVISIONAL": JAUNE, "FINAL": JAUNE, "REVOKED": VERT}
SENS = {
    "UNKNOWN": "le registre ne connaît pas encore ce paiement",
    "PROVISIONAL": "paiement enregistré, encore provisoire (fenêtre w en cours)",
    "REVOKED": "le paiement ne compte plus : Vera sait qu'il a été remboursé",
}


def court(adresse):
    return f"{adresse[:6]}…{adresse[-4:]}"


def pause():
    if os.environ.get("PAUSE") == "1":
        input(c("\n   Entrée pour continuer… ", GRIS))


def etape(n, titre, explication):
    print(f"\n{c(f'Étape {n}/3', BLEU)}  {c(titre, GRAS)}")
    print(c(f"   {explication}", GRIS))


def lire_soldes():
    coffre = contract("AuthCaptureEscrow", D["escrow"]).functions.getTokenStore(D["operator"]).call()
    usdc = token().functions.balanceOf
    return [usdc(a).call() for a in (alice.address, bob.address, coffre)]


DEPART = None


def soldes():
    # Mouvements depuis le debut de la demo : les soldes bruts gardent la trace des essais precedents.
    global DEPART
    actuels = lire_soldes()
    DEPART = DEPART or actuels
    a, b, e = ((x - y) / 1e6 for x, y in zip(actuels, DEPART))
    print(f"   USDC depuis le début   Alice {a:+.2f}   Bob {b:+.2f}   escrow {e:+.2f}")


def transactions(*recus):
    for nom, recu in recus:
        h = recu.transactionHash.to_0x_hex()
        lien = f"{EXPLORATEUR}/tx/{h}" if PUBLIC else court(h)
        print(f"   {nom:<28} {c(lien, BLEU)}")


def vera_lit(payment_id):
    d = vera.details(payment_id)
    texte = d["status"] + (f" / {d['reason']}" if d["reason"] else "")
    print(f"   {c('Vera lit', GRAS)}      {c(texte, STATUT.get(d['status'], GRAS))}   {c(SENS.get(d['status'], ''), GRIS)}")
    return d


def main():
    send(bob, token().functions.approve(D["refundCollector"], 2**256 - 1))
    global DEPART
    DEPART = lire_soldes()
    reseau = "Base Sepolia, réseau public" if PUBLIC else "copie locale de Base Sepolia"
    ligne = "═" * 78
    print(f"\n{c(ligne, BLEU)}\n  {c('Démo : rendre un remboursement visible pour Vera', GRAS)}   ({reseau})\n{c(ligne, BLEU)}")
    print(f"   Alice {court(alice.address)}   Bob {court(bob.address)}   registre {court(D['registre'])}")
    if PUBLIC:
        print(c(f"   Registre sur l'explorateur : {EXPLORATEUR}/address/{D['registre']}", GRIS))

    etape(1, "Alice paie 0,10 USDC à Bob via HTTP x402",
          "Le serveur de Bob répond 402, Alice signe, le facilitateur bloque l'argent dans l'escrow et l'inscrit.")
    p, payment_id, paid, reg = pay_http("honnete_refund")
    print(f"   paymentId     {court(payment_id)}")
    transactions(("authorize (escrow)", paid), ("register (registre)", reg))
    soldes()
    vera_lit(payment_id)
    pause()

    etape(2, "Bob encaisse le paiement", "L'escrow verse les 0,10 USDC à Bob. Pour Vera, rien ne change.")
    cap = capture(p)
    transactions(("capture", cap))
    soldes()
    vera_lit(payment_id)
    pause()

    etape(3, "Bob rembourse Alice",
          "Une seule transaction : l'escrow rend l'argent à Alice et le hook prévient le registre.")
    r = refund(p)
    transactions(("refund + hook + revoke", r))
    soldes()
    lu = vera_lit(payment_id)

    out = ROOT / os.environ.get("RESULTATS", "results")
    out.mkdir(parents=True, exist_ok=True)
    resultat = {
        "mecanisme": "escrow", "chemin": "honnete_refund", "reseau": "Base Sepolia" if PUBLIC else "copie locale",
        "paymentId": payment_id, "action_acceptee": "oui", "revoke_appele": revoke_appele(r),
        "statut_vera": lu["status"], "motif": lu["reason"] or "", "gas_authorize": paid.gasUsed,
        "gas_register": reg.gasUsed, "gas_capture": cap.gasUsed, "gas_action": r.gasUsed,
        "delai_blocs": lu["revokedBlock"] - r.blockNumber, "graine": SEED,
        "tx_authorize": paid.transactionHash.to_0x_hex(), "tx_action": r.transactionHash.to_0x_hex(),
    }
    with open(out / "mesures.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=resultat.keys())
        w.writeheader()
        w.writerow(resultat)

    ok = (lu["status"], lu["reason"]) == ("REVOKED", "REFUND")
    print(f"\n{c(ligne, BLEU)}")
    if ok:
        print(f"  {c('Réussi', VERT)} : Vera lit REVOKED / REFUND, inscrit dans le même bloc que le remboursement.")
    else:
        print(f"  {c('ÉCART', JAUNE)} : Vera ne lit pas REVOKED / REFUND.")
    print(c(f"  Gas du remboursement avec le hook : {r.gasUsed}.   Résultat : "
            f"{(out / 'mesures.csv').relative_to(ROOT)}", GRIS))
    print(c(ligne, BLEU))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
