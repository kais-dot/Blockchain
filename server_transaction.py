import base64
import json
from fastapi import FastAPI, Request, Response
from x402 import x402ResourceServerSync
from x402.http import HTTPFacilitatorClientSync
from x402.mechanisms.evm.exact import ExactEvmServerScheme

app = FastAPI()

try:
    from x402.http import FacilitatorConfig
    facilitator = HTTPFacilitatorClientSync(FacilitatorConfig(url="https://x402.org/facilitator"))
except Exception:
    facilitator = HTTPFacilitatorClientSync({"url": "https://x402.org/facilitator"})

server = x402ResourceServerSync(facilitator)
server.register("eip155:*", ExactEvmServerScheme())
server.initialize()

@app.get("/ressource-payante")
async def get_resource(request: Request):
    payment_signature = request.headers.get("PAYMENT-SIGNATURE")
    
    if not payment_signature:
        payment_requirement_data = {
            "x402Version": 2,
            "error": "Payment required",
            "accepts": [
                {
                    "scheme": "exact",
                    "network": "eip155:84532",
                    "amount": "1000000",
                    # Utilisation d'adresses valides de format hexadécimal (42 caractères)
                    "asset": "0x1234567890123456789012345678901234567890",
                    "payTo": "0xabcdef1234567890abcdef1234567890abcdef12",
                    "maxTimeoutSeconds": 60,
                    "extra": {
                        "name": "USD Coin",
                        "version": "1"
                    }
                }
            ]
        }
        
        json_str = json.dumps(payment_requirement_data)
        encoded_requirement = base64.b64encode(json_str.encode("utf-8")).decode("utf-8").strip()
        
        return Response(
            content="Paiement requis pour accéder à cette ressource.",
            status_code=402,
            headers={
                "PAYMENT-REQUIRED": encoded_requirement
            }
        )
    
    return {"status": "success", "data": "Voici votre contenu protégé par x402 !"}   
