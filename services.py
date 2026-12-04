"""API HTTP : POST /settle et POST /refund. NON TESTEE (fastapi absent a l'ecriture).

Demo sur chaine en memoire :  uvicorn services:app --port 8001
Ce /settle n'est PAS compatible avec le protocole facilitateur du SDK x402.
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from groupeb.acteurs import Provider, Refused
from groupeb.chaine import MemoryChain

chain = MemoryChain(window=1000)
provider = Provider(chain)
app = FastAPI()


class Settle(BaseModel):
    payer: str  # libelle de compte simule, ex. "alice"
    payee: str
    amount: int
    nonce: str


class Refund(BaseModel):
    paymentId: str
    destination: str
    amount: int


@app.post("/fund/{label}/{amount}")
def fund(label: str, amount: int):
    chain.fund(chain.account(label), amount)
    return {"address": chain.account(label)}


@app.post("/settle")
def settle(s: Settle):
    try:
        pid, rc = chain.settle(chain.account(s.payer), chain.account(s.payee), s.amount, s.nonce)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"paymentId": pid, "transaction": rc.tx}


@app.post("/refund")
def refund(r: Refund):
    try:
        transfer, _ = provider.refund(r.paymentId, r.destination, r.amount)
    except (Refused, ValueError) as e:
        raise HTTPException(403, str(e))
    return {"transaction": transfer.tx}


@app.get("/status/{pid}")
def status(pid: str):
    s, reason = chain.status(pid)
    return {"status": s, "reason": reason}
