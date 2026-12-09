"""Outils partages par facilitateur.py et scenario.py (repris du zip GroupeA, adaptes a P1 + P2).

Lit deployment.json (ecrit par script/Deploy.s.sol) et les ABI compilees par forge dans out/.
Reseau : RPC_URL (defaut anvil local). Cles : .env (Base Sepolia) ou comptes publics d'anvil.
"""
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from eth_account import Account
from web3 import Web3

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PRICE = 100_000  # 0,10 USDC (6 decimales)
ZERO = "0x0000000000000000000000000000000000000000"
DEPLOYMENT = ROOT / "deployment.json"
ANVIL_CHAIN_ID = 31337

# Comptes de test publics d'anvil (cles connues de tous, sans valeur). Jamais utilises hors anvil.
ANVIL_KEYS = {
    "FACILITATEUR": "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80",
    "ARBITRE": "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
    "ALICE": "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
    "BOB": "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
}

w3 = Web3(Web3.HTTPProvider(os.environ.get("RPC_URL", "http://127.0.0.1:8545")))
SUR_ANVIL = w3.eth.chain_id == ANVIL_CHAIN_ID


def deployment():
    return json.loads(DEPLOYMENT.read_text())


def account(name):
    key = os.environ.get(f"{name}_PRIVATE_KEY")
    if key is None and SUR_ANVIL:
        key = ANVIL_KEYS[name]
    if key is None:
        raise SystemExit(f"{name}_PRIVATE_KEY manquant dans .env")
    return Account.from_key(key)


def contract(name, address, source=None):
    abi = json.loads((ROOT / "out" / f"{source or name}.sol" / f"{name}.json").read_text())["abi"]
    return w3.eth.contract(address=Web3.to_checksum_address(address), abi=abi)


def token():
    # USDC sur Base Sepolia et MockERC3009Token sur anvil exposent les memes fonctions utiles ici.
    return contract("MockERC3009Token", deployment()["token"])


def frais():
    """Frais EIP-1559 hors anvil local : pourboire plafonne au prix de base du reseau.
    Base Sepolia a un prix de base tres bas ; le pourboire par defaut (1 gwei) viderait les comptes de test."""
    if SUR_ANVIL:
        return {}
    base = w3.eth.get_block("latest")["baseFeePerGas"]
    pourboire = min(w3.eth.max_priority_fee, max(base, 1))
    return {"maxPriorityFeePerGas": pourboire, "maxFeePerGas": 2 * base + pourboire}


def send(sender, call):
    tx = call.build_transaction({
        "from": sender.address, "chainId": w3.eth.chain_id,
        "nonce": w3.eth.get_transaction_count(sender.address, "pending"), **frais(),
    })
    tx_hash = w3.eth.send_raw_transaction(sender.sign_transaction(tx).raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    if receipt.status != 1:
        raise RuntimeError(f"transaction echouee : {tx_hash.to_0x_hex()}")
    if not SUR_ANVIL:
        time.sleep(2)  # les RPC publics mettent parfois du temps a voir le nouvel etat
    return receipt


def now():
    return w3.eth.get_block("latest").timestamp


def avancer_jusqua(t):
    """Fait passer le temps de la chaine jusqu'a t : instantane sur anvil, attente reelle sinon."""
    if SUR_ANVIL:
        if now() < t:
            w3.provider.make_request("evm_setNextBlockTimestamp", [t])
            w3.provider.make_request("evm_mine", [])
        return
    while now() < t:
        time.sleep(3)


def info_tuple(p):
    """Ordre des champs de AuthCaptureEscrow.PaymentInfo."""
    return tuple(p[k] for k in (
        "operator", "payer", "receiver", "token", "maxAmount", "preApprovalExpiry",
        "authorizationExpiry", "refundExpiry", "minFeeBps", "maxFeeBps", "feeReceiver", "salt"))
