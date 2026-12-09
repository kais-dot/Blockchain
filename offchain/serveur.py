"""Serveur de Bob (P3) : renvoie 402 avec ses conditions de paiement, puis la ressource une fois le
paiement regle par le facilitateur. En-tetes x402 v2 (JSON encode en base64) :
PAYMENT-REQUIRED (402), PAYMENT-SIGNATURE (requete payee), PAYMENT-RESPONSE (reponse).

Service : uvicorn serveur:app --app-dir offchain --port 8000
"""
import base64
import json
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from common import PRICE, account, deployment, w3

FACILITATEUR_URL = os.environ.get("FACILITATEUR_URL", "http://127.0.0.1:8001")
app = FastAPI()


def b64(obj):
    return base64.b64encode(json.dumps(obj).encode()).decode()


def unb64(texte):
    return json.loads(base64.b64decode(texte))


def conditions():
    """Ce que Bob accepte : 0,10 USDC, schema escrow, via l'operateur cable sur le registre."""
    d = deployment()
    return {"x402Version": 2, "accepts": [{
        "scheme": "escrow", "network": f"eip155:{w3.eth.chain_id}",
        "asset": d["token"], "amount": PRICE, "payTo": account("BOB").address,
        "extra": {"escrow": d["escrow"], "operator": d["operator"], "tokenCollector": d["payCollector"],
                  "preApprovalSeconds": 600, "authorizationSeconds": 1800, "refundSeconds": 7 * 86400},
    }]}


def paiement_requis(erreur):
    return JSONResponse({"error": erreur}, status_code=402, headers={"PAYMENT-REQUIRED": b64(conditions())})


@app.get("/ressource")
def ressource(request: Request):
    entete = request.headers.get("PAYMENT-SIGNATURE")
    if entete is None:
        return paiement_requis("paiement requis")
    try:
        paiement = unb64(entete)
        info = paiement["paymentInfo"]
    except (ValueError, KeyError, TypeError):
        return paiement_requis("en-tete PAYMENT-SIGNATURE illisible")
    offre = conditions()["accepts"][0]
    if (info.get("receiver"), info.get("maxAmount"), info.get("operator")) != (
            offre["payTo"], offre["amount"], offre["extra"]["operator"]):
        return paiement_requis("paiement different des conditions de Bob")
    # Bob ne touche pas a la chaine : le facilitateur verifie, regle et inscrit au registre.
    r = httpx.post(f"{FACILITATEUR_URL}/settle", json=paiement, timeout=120)
    if r.status_code != 200:
        return paiement_requis(r.json().get("detail", "reglement refuse"))
    return JSONResponse({"data": "Contenu protege par x402r"}, headers={"PAYMENT-RESPONSE": b64(r.json())})
