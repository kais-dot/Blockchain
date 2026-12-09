"""Client d'Alice (P3) : recoit le 402, construit le PaymentInfo, signe receiveWithAuthorization
(EIP-712) et renvoie la requete avec l'en-tete PAYMENT-SIGNATURE.

Usage : python offchain/client.py [url]      (defaut http://127.0.0.1:8000/ressource)
"""
import os
import sys

import httpx
from web3 import Web3

from common import account, now
from facilitateur import sign  # signature EIP-712 cote client (domaine verifie contre le jeton)
from serveur import b64, unb64

URL = os.environ.get("SERVEUR_URL", "http://127.0.0.1:8000/ressource")


def acheter(url=URL, sel="1:client"):
    """Achete la ressource. Renvoie (paymentInfo, PAYMENT-RESPONSE decode, corps de la reponse)."""
    alice = account("ALICE")
    r = httpx.get(url, timeout=120)
    if r.status_code != 402:
        raise RuntimeError(f"attendu 402, recu {r.status_code}")
    offre = unb64(r.headers["PAYMENT-REQUIRED"])["accepts"][0]
    e, t = offre["extra"], now()
    payment = {
        "operator": e["operator"], "payer": alice.address, "receiver": offre["payTo"],
        "token": offre["asset"], "maxAmount": offre["amount"],
        "preApprovalExpiry": t + e["preApprovalSeconds"], "authorizationExpiry": t + e["authorizationSeconds"],
        "refundExpiry": t + e["refundSeconds"], "minFeeBps": 0, "maxFeeBps": 0,
        "feeReceiver": e["operator"], "salt": int.from_bytes(Web3.keccak(text=sel), "big"),
    }
    signature = "0x" + sign(alice, payment).hex()
    r = httpx.get(url, headers={"PAYMENT-SIGNATURE": b64({"paymentInfo": payment, "signature": signature})},
                  timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"paiement refuse ({r.status_code}) : {r.text}")
    return payment, unb64(r.headers["PAYMENT-RESPONSE"]), r.json()


if __name__ == "__main__":
    _, reponse, corps = acheter(sys.argv[1] if len(sys.argv) > 1 else URL)
    print("Ressource :", corps["data"])
    print("paymentId :", reponse["paymentId"])
    print("tx authorize :", reponse["transaction"])
