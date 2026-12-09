"""Scenario (P4) : rejoue chaque chemin de remboursement et ecrit results/mesures.csv.

Repris du zip GroupeA, adapte a P1 + P2 : Registre, RevokeHook, arbitre via RefundRequest,
Vera = offchain/vera.py de P1. Marche sur anvil (temps avance instantanement) et sur
Base Sepolia (attente reelle, fonds de test necessaires).

Usage : python offchain/scenario.py      (SEED=1 par defaut)
"""
import csv
import os

from web3 import Web3
from web3.exceptions import Web3Exception

from common import (PRICE, ROOT, SUR_ANVIL, account, avancer_jusqua, contract, deployment,
                    info_tuple, now, send, token, w3)
from facilitateur import settle, sign
from vera import Vera

SEED = int(os.environ.get("SEED", "1"))
D = deployment()
alice, bob, arbitre = account("ALICE"), account("BOB"), account("ARBITRE")
registre = contract("Registre", D["registre"])
W = registre.functions.window().call()
vera = Vera(w3.provider.endpoint_uri, D["registre"])


def preparer(case, operator, auth_delay=1800):
    """Cote Alice : construit le PaymentInfo (sel derive de la graine) et le signe."""
    t = now()
    payment = {
        "operator": operator, "payer": alice.address, "receiver": bob.address, "token": D["token"],
        "maxAmount": PRICE, "preApprovalExpiry": t + min(auth_delay, 600),
        "authorizationExpiry": t + auth_delay, "refundExpiry": t + 7 * 86400,
        "minFeeBps": 0, "maxFeeBps": 0, "feeReceiver": operator,
        "salt": int.from_bytes(Web3.keccak(text=f"{SEED}:{case}"), "big"),
    }
    return payment, sign(alice, payment)


def pay(case, operator, auth_delay=1800):
    """Paiement direct aupres du facilitateur (chemins de mesure, dont l'operateur non cable E1)."""
    payment, signature = preparer(case, operator, auth_delay)
    return (payment, *settle(payment, signature))


def pay_http(case):
    """Scenario honnete complet : Alice -> 402 de Bob -> paiement signe -> /settle du facilitateur.
    Demande serveur.py et facilitateur.py en service (run_all.sh les lance)."""
    from client import acheter
    payment, reponse, _ = acheter(sel=f"{SEED}:{case}")
    recu = w3.eth.get_transaction_receipt
    return payment, reponse["paymentId"], recu(reponse["transaction"]), recu(reponse["registerTransaction"])


def op_call(p, sender, name, *args):
    return send(sender, getattr(contract("PaymentOperator", p["operator"]).functions, name)(info_tuple(p), *args))


def capture(p, amount=PRICE):
    return op_call(p, bob, "capture", amount, b"")


def refund(p, who=None):
    return op_call(p, who or bob, "refund", PRICE, D["refundCollector"], b"")


def case_refund(p):
    capture(p)
    return refund(p)


def case_void(p):
    return op_call(p, bob, "void", b"")


def case_partial_void(p):
    capture(p, PRICE // 2)
    return case_void(p)


def case_arbitre_refund(p):
    capture(p)
    send(alice, contract("RefundRequest", D["refundRequest"]).functions.requestRefund(info_tuple(p), PRICE))
    return refund(p, arbitre)


def case_reclaim(p):
    avancer_jusqua(p["authorizationExpiry"])
    return send(alice, contract("AuthCaptureEscrow", D["escrow"]).functions.reclaim(info_tuple(p)))


def case_transfer(p):
    capture(p)
    return send(bob, token().functions.transfer(alice.address, PRICE))


def revoke_appele(receipt):
    """Le registre n'emet d'evenement dans une transaction d'action que si revoke a ete appele."""
    return "oui" if any(log["address"] == registre.address for log in receipt.logs) else "non"


# Tentatives de contournement (mesure 4) : on s'attend a ce que la transaction soit refusee.
def tente_refund_direct_escrow(p):
    capture(p)
    escrow = contract("AuthCaptureEscrow", D["escrow"]).functions
    return send(bob, escrow.refund(info_tuple(p), PRICE, D["refundCollector"], b""))


def tente_void_direct_escrow(p):
    return send(bob, contract("AuthCaptureEscrow", D["escrow"]).functions.void(info_tuple(p)))


def tente_operator_refund_collector(p):
    capture(p)
    return op_call(p, bob, "refund", PRICE, D["operatorRefundCollector"], b"")


TENTATIVES = [
    ("refund_direct_escrow", tente_refund_direct_escrow, "Bob appelle refund directement sur l'escrow"),
    ("void_direct_escrow", tente_void_direct_escrow, "Bob appelle void directement sur l'escrow"),
    ("refund_operator_refund_collector", tente_operator_refund_collector,
     "Bob rembourse via l'opérateur avec OperatorRefundCollector"),
]

TROU = "TROU CONNU : Alice a récupéré son argent, mais Vera croit le paiement définitif"

# nom (CSV), operateur, action, delai d'autorisation (s), lecture attendue de Vera,
# description en clair, interpretation si le resultat est conforme
CASES = [
    ("honnete_refund", "operator", case_refund, 1800, ("REVOKED", "REFUND"),
     "Alice paie via HTTP x402 (402, signature, /settle), Bob encaisse puis rembourse",
     "OK : Vera sait que le paiement a été remboursé"),
    ("void", "operator", case_void, 1800, ("REVOKED", "AUTHORIZATION_CANCELLED"),
     "Bob annule le paiement avant de l'encaisser", "OK : Vera sait que le paiement a été annulé"),
    ("capture_partielle_void", "operator", case_partial_void, 1800, ("REVOKED", "AUTHORIZATION_CANCELLED"),
     "Bob encaisse la moitié, puis annule le reste",
     "OK, mais tout le paiement est révoqué alors que la moitié a été payée"),
    ("arbitre_refund", "operator", case_arbitre_refund, 1800, ("REVOKED", "REFUND"),
     "Alice conteste, l'arbitre la rembourse", "OK : Vera sait que le paiement a été remboursé"),
    ("reclaim", "operator", case_reclaim, 120, ("FINAL", None),
     "Personne n'encaisse, Alice reprend son argent seule (reclaim)", TROU),
    ("E1_non_cable", "operatorNotWired", case_refund, 1800, ("FINAL", None),
     "Bob rembourse via un opérateur sans hook (E1)", TROU),
    ("E7_transfert_simple", "operator", case_transfer, 1800, ("FINAL", None),
     "Bob rend l'argent par un simple virement (E7)", TROU),
]


def bord_fenetre():
    """Mesure 5 : statut juste avant et juste a la fin de w (seulement sur anvil, ou le temps est exact)."""
    _, payment_id, _, reg = pay("bord_fenetre", D["operator"])
    t0 = w3.eth.get_block(reg.blockNumber).timestamp
    avancer_jusqua(t0 + W - 1)
    avant = vera.status(payment_id)
    avancer_jusqua(t0 + W)
    return avant, vera.status(payment_id)


def main():
    if SUR_ANVIL:
        send(account("FACILITATEUR"), token().functions.mint(alice.address, 10 * PRICE * len(CASES)))
    send(bob, token().functions.approve(D["refundCollector"], 2**256 - 1))
    rows, mismatches = [], []
    print(f"\nChaque chemin : Alice paie {PRICE / 1e6:.2f} USDC à Bob, puis il se passe quelque chose.")
    print("On regarde ensuite ce que lit Vera, qui ne consulte QUE le registre.\n")
    for n, (case, key, action, delay, expected, label, sens) in enumerate(CASES, 1):
        # Le scenario honnete passe par tout le protocole x402 ; les autres chemins paient en direct.
        p, payment_id, paid, reg = pay_http(case) if case == "honnete_refund" else pay(case, D[key], delay)
        receipt = action(p)
        # Attendre la fin de w avant de lire : un paiement non revoque doit alors etre FINAL.
        avancer_jusqua(w3.eth.get_block(reg.blockNumber).timestamp + W)
        lu = vera.details(payment_id)
        read = (lu["status"], lu["reason"])
        print(f"{n}. {label}")
        print(f"   Vera lit : {read[0]}" + (f" (motif {read[1]})" if read[1] else ""))
        if read != expected:
            mismatches.append(case)
            print(f"   ECART : on attendait {expected[0]}")
        else:
            print(f"   -> {sens}")
        rows.append({
            "mecanisme": "escrow", "chemin": case, "paymentId": payment_id,
            "action_acceptee": "oui", "revoke_appele": revoke_appele(receipt),
            "statut_vera": read[0], "motif": read[1] or "",
            "gas_authorize": paid.gasUsed, "gas_register": reg.gasUsed, "gas_action": receipt.gasUsed,
            # delai entre le bloc de l'action et le bloc ou le registre a revoque
            "delai_blocs": lu["revokedBlock"] - receipt.blockNumber if read[0] == "REVOKED" else "",
            "graine": SEED, "tx_action": receipt.transactionHash.to_0x_hex(),
        })

    vus = [n for n, r in enumerate(rows, 1) if r["statut_vera"] == "REVOKED"]
    trous = [n for n, c in enumerate(CASES, 1) if c[6] == TROU and n not in vus]
    print(f"\nBILAN : {len(vus)} chemins sur {len(rows)} sont bien signalés à Vera ; "
          f"{len(trous)} trous connus (chemins {', '.join(map(str, trous))}).")

    print("\nTENTATIVES DE CONTOURNEMENT (on s'attend à un refus)")
    refus = []
    for case, tente, label in TENTATIVES:
        p, payment_id, paid, reg = pay(case, D["operator"])
        solde_avant = token().functions.balanceOf(alice.address).call()
        try:
            tente(p)
            acceptee = "oui"
        except Web3Exception:  # transaction refusee par le contrat (revert)
            acceptee = "non"
        rendu = token().functions.balanceOf(alice.address).call() != solde_avant
        if acceptee == "oui" or rendu:
            mismatches.append(case)
        avancer_jusqua(w3.eth.get_block(reg.blockNumber).timestamp + W)
        st = vera.status(payment_id)
        print(f"  {label} : {'REFUSÉ' if acceptee == 'non' else 'ACCEPTÉ (écart)'} ; "
              f"{'argent rendu à Alice (écart)' if rendu else 'aucun argent rendu à Alice'} ; Vera lit {st}")
        refus.append({
            "mecanisme": "escrow", "chemin": case, "paymentId": payment_id,
            "action_acceptee": acceptee, "revoke_appele": "non", "statut_vera": st, "motif": "",
            "gas_authorize": paid.gasUsed, "gas_register": reg.gasUsed, "gas_action": "",
            "delai_blocs": "", "graine": SEED, "tx_action": "",
        })

    gas = {r["chemin"]: r["gas_action"] for r in rows}
    avec, sans = gas["honnete_refund"], gas["E1_non_cable"]
    print("\nMESURES")
    print(f"  Coût du hook : +{avec - sans} gas par remboursement "
          f"({avec} au lieu de {sans}, soit +{(avec - sans) * 100 // sans} %)")
    delais = sorted({r["delai_blocs"] for r in rows if r["delai_blocs"] != ""})
    print(f"  Délai : la révocation arrive {' ou '.join(map(str, delais))} bloc(s) après le "
          "remboursement (0 = dans la même transaction)")
    print(f"  Latence avec et sans hook : avec, {delais[0]} bloc ; sans (E1), jamais : "
          "Vera lit FINAL")
    resume = [
        ("surcout_gas_hook_refund", avec - sans, "gas"),
        ("gas_refund_avec_hook", avec, "gas"),
        ("gas_refund_sans_hook_E1", sans, "gas"),
        ("latence_revocation_avec_hook", delais[0], "blocs"),
        ("latence_revocation_sans_hook_E1", "jamais (FINAL)", "blocs"),
    ]
    if SUR_ANVIL:
        avant, apres = bord_fenetre()
        print(f"  Fenêtre w = {W} s : à {W - 1} s Vera lit {avant}, à {W} s elle lit {apres}")
        if (avant, apres) != ("PROVISIONAL", "FINAL"):
            mismatches.append("bord_fenetre")
        resume += [(f"statut_a_w_moins_1s (w={W}s)", avant, ""), (f"statut_a_w (w={W}s)", apres, "")]

    out = ROOT / os.environ.get("RESULTATS", "results")
    out.mkdir(exist_ok=True)
    with open(out / "resume_mesures.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["mesure", "valeur", "unite", "graine"])
        writer.writerows((m, v, u, SEED) for m, v, u in resume)
    with open(out / "mesures.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows + refus)
    print("\nDétail chiffré :", out / "mesures.csv")
    if mismatches:
        raise SystemExit(f"\nATTENTION, résultats différents du prévu : {mismatches}")
    print("\nTous les résultats sont conformes à ce qui était prévu.")


if __name__ == "__main__":
    main()
