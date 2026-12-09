"""Verifie les fonds du facilitateur et les redistribue a Alice, Bob et l'arbitre (Base Sepolia).

Seule l'adresse du facilitateur est a alimenter sur les faucets. S'il manque des fonds, le script
s'arrete en indiquant quoi envoyer et ou. Usage : python offchain/financer.py
"""
import os

from web3 import Web3

from common import account, frais, send, w3

USDC = Web3.to_checksum_address(os.environ.get("TOKEN", "0x036CbD53842c5426634e7929541eC2318f3dCF7e"))
ERC20 = [{"type": "function", "name": n, "stateMutability": m, "inputs": i, "outputs": o} for n, m, i, o in [
    ("balanceOf", "view", [{"name": "a", "type": "address"}], [{"name": "", "type": "uint256"}]),
    ("transfer", "nonpayable", [{"name": "a", "type": "address"}, {"name": "v", "type": "uint256"}],
     [{"name": "", "type": "bool"}]),
]]
usdc = w3.eth.contract(address=USDC, abi=ERC20)

# Base Sepolia : prix de base ~0,005 gwei. Deploiement mesure : ~17,3 M gas (~0,0001 ETH).
CHEMINS = os.environ.get("CHEMINS") == "1"  # tous les chemins : 10 paiements, Bob fait ~25 transactions
ETH_PAR_COMPTE = Web3.to_wei(0.0001 if CHEMINS else 0.00003, "ether")
USDC_ALICE = 1_100_000 if CHEMINS else 200_000  # 0,10 par paiement et une marge
# Sans deploiement (mode demo), seuls authorize/register et la redistribution sont a payer.
ETH_MIN_FACI = Web3.to_wei(0.00003 if os.environ.get("SANS_DEPLOIEMENT") == "1" else 0.0003, "ether")

fac = account("FACILITATEUR")
autres = {n: account(n).address for n in ("ALICE", "BOB", "ARBITRE")}


def envoyer_eth(dest, montant):
    tx = {"from": fac.address, "to": dest, "value": montant, "chainId": w3.eth.chain_id,
          "nonce": w3.eth.get_transaction_count(fac.address, "pending"), "gas": 21000, **frais()}
    h = w3.eth.send_raw_transaction(fac.sign_transaction(tx).raw_transaction)
    if w3.eth.wait_for_transaction_receipt(h, timeout=180).status != 1:
        raise SystemExit(f"envoi d'ETH echoue : {h.to_0x_hex()}")


besoin_usdc = max(0, USDC_ALICE - usdc.functions.balanceOf(autres["ALICE"]).call())
besoin_eth = sum(max(0, ETH_PAR_COMPTE - w3.eth.get_balance(a)) for a in autres.values())
eth_fac, usdc_fac = w3.eth.get_balance(fac.address), usdc.functions.balanceOf(fac.address).call()
print(f"Facilitateur {fac.address} : {Web3.from_wei(eth_fac, 'ether')} ETH, {usdc_fac / 1e6} USDC")

manque = []
if eth_fac < ETH_MIN_FACI + besoin_eth:
    manque.append(f"{Web3.from_wei(ETH_MIN_FACI + besoin_eth - eth_fac, 'ether')} ETH de test")
if usdc_fac < besoin_usdc:
    manque.append(f"{(besoin_usdc - usdc_fac) / 1e6} USDC de test")
if manque:
    raise SystemExit(f"Fonds insuffisants. Envoyer a {fac.address} (Base Sepolia) : " + " et ".join(manque))

for nom, adresse in autres.items():
    manque_eth = ETH_PAR_COMPTE - w3.eth.get_balance(adresse)
    if manque_eth > 0:
        envoyer_eth(adresse, manque_eth)
if besoin_usdc:
    send(fac, usdc.functions.transfer(autres["ALICE"], besoin_usdc))
print("Comptes prets :", ", ".join(f"{n} {a}" for n, a in autres.items()))
