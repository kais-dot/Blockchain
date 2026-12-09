"""
vera.py - Bibliotheque verificateur (Vera).

Vera est tierce : elle ne parle ni a l'acheteur ni au vendeur.
Elle lit UNIQUEMENT le registre sur la blockchain : status(paymentId).

Usage en ligne de commande :
    python vera.py <adresse_registre> <paymentId_hex> [--rpc URL]

Usage en bibliotheque :
    from vera import Vera
    v = Vera(rpc_url, adresse_registre)
    v.status("0x...")         -> "REVOKED"
    v.details("0x...")        -> dict complet (statut, motif, preuve, blocs)
"""

import argparse
import json
import os

from web3 import Web3

STATUTS = ["UNKNOWN", "PROVISIONAL", "FINAL", "REVOKED"]
MOTIFS = ["NONE", "REFUND", "DISPUTE", "AUTHORIZATION_CANCELLED", "DUPLICATE_USE", "COLLUSION", "OTHER"]

# Seules les deux fonctions de lecture du registre : Vera ne peut rien ecrire.
ABI = json.loads("""[
  {"type":"function","name":"status","stateMutability":"view",
   "inputs":[{"name":"paymentId","type":"bytes32"}],
   "outputs":[{"name":"","type":"uint8"}]},
  {"type":"function","name":"details","stateMutability":"view",
   "inputs":[{"name":"paymentId","type":"bytes32"}],
   "outputs":[{"name":"st","type":"uint8"},{"name":"reason","type":"uint8"},
              {"name":"evidence","type":"bytes32"},{"name":"registeredAt","type":"uint64"},
              {"name":"registeredBlock","type":"uint64"},{"name":"revokedBlock","type":"uint64"}]}
]""")


class Vera:
    def __init__(self, rpc_url, adresse_registre):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not self.w3.is_connected():
            raise ConnectionError(f"blockchain injoignable : {rpc_url}")
        self.registre = self.w3.eth.contract(
            address=Web3.to_checksum_address(adresse_registre), abi=ABI
        )

    @staticmethod
    def _id(payment_id):
        """Accepte '0x...' (32 octets) ou des bytes."""
        if isinstance(payment_id, (bytes, bytearray)):
            return bytes(payment_id)
        return bytes.fromhex(payment_id.removeprefix("0x"))

    def status(self, payment_id):
        """Statut lu par Vera : UNKNOWN, PROVISIONAL, FINAL ou REVOKED."""
        return STATUTS[self.registre.functions.status(self._id(payment_id)).call()]

    def details(self, payment_id):
        """Statut + motif + preuve + blocs (utile pour les mesures de delai)."""
        st, reason, evidence, reg_at, reg_block, rev_block = (
            self.registre.functions.details(self._id(payment_id)).call()
        )
        return {
            "status": STATUTS[st],
            "reason": MOTIFS[reason] if st == 3 else None,
            "evidence": "0x" + evidence.hex() if st == 3 else None,
            "registeredAt": reg_at,
            "registeredBlock": reg_block,
            "revokedBlock": rev_block,
            "delaiBlocs": (rev_block - reg_block) if st == 3 and reg_block else None,
        }

    def accepte(self, payment_id, accepter_inconnu=False):
        """Decision de Vera : la preuve de paiement est-elle valable ?
        - FINAL : oui ; REVOKED : non ; PROVISIONAL : non (fenetre pas finie)
        - UNKNOWN : selon la politique (le cahier des charges demande de tester les deux)."""
        st = self.status(payment_id)
        if st == "FINAL":
            return True
        if st == "UNKNOWN":
            return accepter_inconnu
        return False


def main():
    p = argparse.ArgumentParser(description="Vera lit le statut d'un paiement dans le registre.")
    p.add_argument("registre", help="adresse du contrat Registre")
    p.add_argument("payment_id", help="identifiant du paiement (0x + 64 caracteres hex)")
    p.add_argument("--rpc", default=os.environ.get("RPC_URL", "http://127.0.0.1:8545"))
    a = p.parse_args()
    print(json.dumps(Vera(a.rpc, a.registre).details(a.payment_id), indent=2))


if __name__ == "__main__":
    main()
