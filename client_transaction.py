import sys
print("[DEBUG] 1. Debut du script", flush=True)

from eth_account import Account
print("[DEBUG] 2. eth_account importe", flush=True)

from x402 import x402ClientSync
from x402.http.clients import x402_requests
from x402.mechanisms.evm.exact import ExactEvmScheme
print("[DEBUG] 3. Modules x402 importes", flush=True)

my_signer = Account.create()
print(f"[*] Adresse du compte de test : {my_signer.address}", flush=True)

client = x402ClientSync()
client.register("eip155:*", ExactEvmScheme(signer=my_signer))

# Désactivation des contrôles de dépenses pour accepter l'actif de test personnalisé
client.set_spend_controls(False)
print("[DEBUG] 4. Client x402 configure (spend_controls desactives)", flush=True)

session = x402_requests(client)
url = "http://127.0.0.1:8000/ressource-payante"

print(f"[*] Envoi de la requête vers {url}...", flush=True)
try:
    response = session.get(url, timeout=10)
    print(f"[*] Code HTTP final reçu : {response.status_code}", flush=True)
    print(f"[*] Contenu de la réponse : {response.text}", flush=True)
except Exception as e:
    print(f"[!] Erreur réseau ou client : {e}", flush=True)    
