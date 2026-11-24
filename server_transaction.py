import os
from dotenv import load_dotenv
from fastapi import FastAPI
from x402 import x402ResourceServer
from x402.http import HTTPFacilitatorClient
from x402.http.middleware.fastapi import payment_middleware
from x402.mechanisms.evm.exact import ExactEvmServerScheme

load_dotenv()

app = FastAPI()
server = x402ResourceServer(HTTPFacilitatorClient())  # facilitateur public x402.org
server.register("eip155:84532", ExactEvmServerScheme())  # Base Sepolia

routes = {
    "GET /ressource-payante": {
        "accepts": {
            "scheme": "exact",
            "payTo": os.environ["BOB_ADDRESS"],
            "price": "$0.10",
            "network": "eip155:84532",
        }
    }
}
x402_check = payment_middleware(routes, server)


@app.middleware("http")
async def x402_middleware(request, call_next):
    return await x402_check(request, call_next)


@app.get("/ressource-payante")
async def get_resource():
    return {"status": "success", "data": "Voici votre contenu protégé par x402 !"}
