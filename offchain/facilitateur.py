"""Facilitateur (P3) : /verify verifie le paiement signe, /settle l'autorise puis l'inscrit au registre.

Repris du zip GroupeA, adapte a P1 + P2 : c'est le facilitateur (et non un hook) qui appelle
registre.register(paymentId), comme prevu dans la repartition du travail.

Service : uvicorn facilitateur:app --app-dir offchain     (ou import direct depuis scenario.py)
"""
from eth_account import Account
from eth_account.messages import encode_typed_data
from fastapi import FastAPI, HTTPException

from common import PRICE, ZERO, account, contract, deployment, info_tuple, send, token

# Domaines EIP-712 connus : USDC de Base Sepolia, puis MockERC3009Token (anvil).
DOMAINES = [("USDC", "2"), ("USD Coin", "2"), ("USD Coin", "1")]
_domaine = None


def _payment_id(payment):
    return contract("AuthCaptureEscrow", deployment()["escrow"]).functions.getHash(info_tuple(payment)).call()


def typed_data(payment, collector, domaine):
    """Message ERC-3009 qu'Alice signe. Le nonce est le hash du paiement sans le payeur."""
    nonce = _payment_id({**payment, "payer": ZERO})
    name, version = domaine
    t = token()
    return {
        "domain": {"name": name, "version": version, "chainId": t.w3.eth.chain_id,
                   "verifyingContract": t.address},
        "types": {"ReceiveWithAuthorization": [
            {"name": "from", "type": "address"}, {"name": "to", "type": "address"},
            {"name": "value", "type": "uint256"}, {"name": "validAfter", "type": "uint256"},
            {"name": "validBefore", "type": "uint256"}, {"name": "nonce", "type": "bytes32"}]},
        "primaryType": "ReceiveWithAuthorization",
        "message": {"from": payment["payer"], "to": collector, "value": payment["maxAmount"],
                    "validAfter": 0, "validBefore": payment["preApprovalExpiry"], "nonce": nonce},
    }


def message(payment, collector):
    """Message a signer, avec le domaine EIP-712 verifie contre celui du jeton."""
    global _domaine
    if _domaine is None:
        attendu = token().functions.DOMAIN_SEPARATOR().call()
        for d in DOMAINES:
            if encode_typed_data(full_message=typed_data(payment, collector, d)).header == attendu:
                _domaine = d
                break
        else:
            raise RuntimeError("domaine EIP-712 du jeton inconnu")
    return encode_typed_data(full_message=typed_data(payment, collector, _domaine))


def sign(payer, payment):
    """Cote Alice (client) : signe receiveWithAuthorization."""
    return payer.sign_message(message(payment, deployment()["payCollector"])).signature


def verify(payment, signature):
    """/verify : operateur, jeton, montant, destinataire, dates, nonce et signature."""
    d = deployment()
    if payment["operator"] not in (d["operator"], d["operatorNotWired"]):
        raise ValueError("operateur inconnu")
    if payment["token"] != d["token"] or payment["maxAmount"] != PRICE:
        raise ValueError("jeton ou montant incorrect")
    if payment["receiver"] != account("BOB").address:
        raise ValueError("destinataire incorrect")
    if payment["preApprovalExpiry"] <= _now():  # heure de la chaine, pas de la machine
        raise ValueError("autorisation expiree")
    nonce = _payment_id({**payment, "payer": ZERO})
    if token().functions.authorizationState(payment["payer"], nonce).call():
        raise ValueError("nonce deja utilise")
    if Account.recover_message(message(payment, d["payCollector"]), signature=signature) != payment["payer"]:
        raise ValueError("signature invalide")


def _now():
    return token().w3.eth.get_block("latest").timestamp


def settle(payment, signature):
    """/settle : operator.authorize(...) puis registre.register(paymentId).

    Renvoie (paymentId, recu authorize, recu register)."""
    verify(payment, signature)
    d = deployment()
    fac = account("FACILITATEUR")
    operator = contract("PaymentOperator", payment["operator"])
    paid = send(fac, operator.functions.authorize(info_tuple(payment), PRICE, d["payCollector"], signature))
    payment_id = _payment_id(payment)
    registered = send(fac, contract("Registre", d["registre"]).functions.register(payment_id))
    return "0x" + payment_id.hex(), paid, registered


app = FastAPI()


@app.post("/verify")
def verify_route(body: dict):
    try:
        verify(body["paymentInfo"], bytes.fromhex(body["signature"].removeprefix("0x")))
    except (ValueError, KeyError) as e:
        return {"isValid": False, "invalidReason": str(e)}
    return {"isValid": True}


@app.post("/settle")
def settle_route(body: dict):
    try:
        payment_id, paid, reg = settle(body["paymentInfo"], bytes.fromhex(body["signature"].removeprefix("0x")))
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e))
    return {"paymentId": payment_id, "transaction": paid.transactionHash.to_0x_hex(),
            "registerTransaction": reg.transactionHash.to_0x_hex()}
