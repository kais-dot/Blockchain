"""Cree les 4 comptes de test pour Base Sepolia (facilitateur, arbitre, Alice, Bob) dans .env.

Ne remplace jamais un .env existant (les fonds recus seraient perdus). Les cles ne servent qu'au test :
ne jamais y envoyer de vrais fonds, ne jamais les partager. N'affiche que les adresses publiques.
Usage : python offchain/creer_comptes.py
"""
from pathlib import Path

from eth_account import Account

env = Path(__file__).resolve().parent.parent / ".env"
if env.exists():
    raise SystemExit(f"{env} existe deja : je ne l'ecrase pas.")

lignes = []
for nom in ("FACILITATEUR", "ARBITRE", "ALICE", "BOB"):
    compte = Account.create()
    lignes += [f"{nom}_PRIVATE_KEY={compte.key.to_0x_hex()}", f"{nom}_ADDRESS={compte.address}"]
    print(f"{nom:13} {compte.address}")
env.write_text("\n".join(lignes) + "\n")
print(f"\nCles ecrites dans {env} (fichier exclu de git).")
print("A alimenter sur les faucets : l'adresse FACILITATEUR uniquement.")
