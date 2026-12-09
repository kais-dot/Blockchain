"""Demo pas a pas d'un paiement x402r : P1 (Registre, vera.py) + P2 (hook, operateur)
+ facilitateur et scenario Python. Une pause apres chaque etape pour expliquer.

Usage : bash demo.sh [chemin]        (lance anvil et deploie, puis ce script)
        chemin = refund (defaut), void, arbitre, reclaim, transfert
        AUTO=1 bash demo.sh           -> sans pause
"""
import os
import sys

from common import PRICE, account, contract, deployment, info_tuple, send, token, w3
from facilitateur import settle, verify
from scenario import W, arbitre, capture, case_reclaim, case_void, preparer, refund, vera

def case_transfer_seul(p):
    return send(bob, token().functions.transfer(alice.address, PRICE))


def contester(p):
    return send(alice, contract("RefundRequest", D["refundRequest"]).functions.requestRefund(info_tuple(p), PRICE))


ENCAISSE = ("Bob encaisse (capture) : l'escrow lui verse les 0,10 USDC", capture)
# chemin -> (description, etapes) ; chaque etape = (titre, action sur le paiement)
CHEMINS = {
    "refund": ("Bob encaisse, puis rembourse Alice", [
        ENCAISSE,
        ("Bob rembourse Alice (refund) : escrow + hook + registre dans la MEME transaction", refund)]),
    "void": ("Bob annule le paiement avant de l'encaisser", [
        ("Bob annule (void) : l'escrow rend l'argent a Alice, le hook previent le registre", case_void)]),
    "arbitre": ("Bob encaisse, Alice conteste, l'arbitre la rembourse", [
        ENCAISSE,
        ("Alice conteste aupres de l'arbitre (RefundRequest)", contester),
        ("L'arbitre rembourse Alice (refund) : le hook previent le registre", lambda p: refund(p, arbitre))]),
    "reclaim": ("Personne n'encaisse, Alice reprend son argent seule (reclaim)", [
        ("Le delai d'autorisation expire, Alice reprend son argent (reclaim, sans l'operateur)", case_reclaim)]),
    "transfert": ("Bob encaisse, puis rend l'argent par un simple virement (E7)", [
        ENCAISSE,
        ("Bob renvoie 0,10 USDC a Alice par un simple virement, hors operateur", case_transfer_seul)]),
}

D = deployment()
alice, bob, fac = account("ALICE"), account("BOB"), account("FACILITATEUR")
escrow = contract("AuthCaptureEscrow", D["escrow"])
numero = 0


def etape(titre):
    global numero
    numero += 1
    print(f"\n================ {numero}. {titre}")


def pause():
    if not os.environ.get("AUTO"):
        input("   (Entree pour continuer) ")


def usdc(x):
    return f"{token().functions.balanceOf(x).call() / 1e6:.2f}"


def soldes():
    coffre = escrow.functions.getTokenStore(D["operator"]).call()
    print(f"   Alice : {usdc(alice.address)} USDC | Bob : {usdc(bob.address)} USDC | escrow : {usdc(coffre)} USDC")


def lire_vera(payment_id):
    d = vera.details(payment_id)
    print(f"   Vera lit : {d['status']}" + (f" / motif {d['reason']}" if d["reason"] else ""))
    if d["reason"]:
        print(f"   preuve : {d['evidence']}")
        print(f"   bloc d'enregistrement {d['registeredBlock']} -> bloc de revocation {d['revokedBlock']}")


def tx(r):
    print(f"   tx  : {r.transactionHash.to_0x_hex()}")
    print(f"   gas : {r.gasUsed}")


def main():
    nom = sys.argv[1] if len(sys.argv) > 1 else "refund"
    if nom not in CHEMINS:
        raise SystemExit(f"chemin inconnu : {nom} (choix : {', '.join(CHEMINS)})")
    description, etapes = CHEMINS[nom]
    print(f"Chemin joue : {description}")
    print(f"Alice = {alice.address}\nBob   = {bob.address}")

    etape("Deploiement (Deploy.s.sol de P2) : escrow, Registre de P1, hooks, operateur")
    print(f"   Registre (P1)   {D['registre']}   (fenetre w = {W} s)")
    print(f"   PaymentOperator {D['operator']}")
    print(f"   Facilitateur autorise a inscrire ? {contract('Registre', D['registre']).functions.isRegistrar(fac.address).call()}")
    pause()

    etape("Alice recoit 1 USDC de test, Bob autorise le collecteur de remboursement")
    send(fac, token().functions.mint(alice.address, 10 * PRICE))
    send(bob, token().functions.approve(D["refundCollector"], 2**256 - 1))
    soldes()
    pause()

    etape("Alice prepare le paiement de 0,10 USDC et le signe (EIP-712, receiveWithAuthorization)")
    p, signature = preparer(nom, D["operator"])
    payment_id = "0x" + escrow.functions.getHash(info_tuple(p)).call().hex()
    print(f"   paymentId = escrow.getHash(paymentInfo) = {payment_id}")
    print(f"   signature d'Alice : {signature.hex()[:20]}...")
    lire_vera(payment_id)
    pause()

    etape("Le facilitateur verifie (/verify) : operateur, montant, dates, nonce, signature")
    verify(p, signature)
    print("   paiement valide")
    pause()

    etape("Le facilitateur regle (/settle) : operator.authorize puis registre.register")
    _, paid, reg = settle(p, signature)
    print("   authorize (l'argent d'Alice part dans l'escrow) :"); tx(paid)
    print("   register (le paiement est inscrit au registre) :"); tx(reg)
    soldes()
    lire_vera(payment_id)
    pause()

    for titre, action in etapes:
        etape(titre)
        tx(action(p))
        soldes()
        lire_vera(payment_id)
        pause()

    etape(f"On avance le temps au-dela de w ({W} s), puis Vera relit le registre")
    w3.provider.make_request("evm_increaseTime", [W + 1])
    w3.provider.make_request("evm_mine", [])
    lire_vera(payment_id)
    final = vera.status(payment_id)
    print("\n   -> " + ("Vera sait que le paiement ne compte plus." if final == "REVOKED"
                         else "TROU : Alice a recupere son argent, mais Vera croit le paiement definitif."))
    print("\nFin de la demo.")


if __name__ == "__main__":
    main()
