import os
from dotenv import load_dotenv
from eth_account import Account
from x402 import x402ClientSync
from x402.http import decode_payment_required_header, decode_payment_response_header
from x402.http.clients import x402_requests
from x402.mechanisms.evm.exact import ExactEvmScheme

load_dotenv()
alice = Account.from_key(os.environ["ALICE_PRIVATE_KEY"])
print("Alice :", alice.address)

client = x402ClientSync()
client.register("eip155:*", ExactEvmScheme(signer=alice))
session = x402_requests(client)

r = session.get("http://127.0.0.1:8000/ressource-payante", timeout=60)
print("HTTP", r.status_code, r.text)

refus = r.headers.get("PAYMENT-REQUIRED")
if r.status_code == 402 and refus:
    print("Paiement refuse :", decode_payment_required_header(refus).error)

header = r.headers.get("PAYMENT-RESPONSE")
if header:
    settle = decode_payment_response_header(header)
    print("Transaction :", settle.transaction)
    print("https://sepolia.basescan.org/tx/" + settle.transaction)
