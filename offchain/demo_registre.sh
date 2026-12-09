#!/usr/bin/env bash
# Demo de la partie 1 sur une blockchain locale (anvil) :
# deploie le Registre, enregistre un paiement, le revoque, et Vera lit le statut a chaque etape.
# Usage (depuis la racine du projet) : bash offchain/demo_registre.sh
set -e
cd "$(dirname "$0")/.."

RPC=http://127.0.0.1:8545
# Comptes de test publics d'anvil (cle connue de tous, sans valeur)
OWNER_PK=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
FACILITATEUR_PK=0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d
HOOK_PK=0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a
FACILITATEUR=$(cast wallet address $FACILITATEUR_PK)
HOOK=$(cast wallet address $HOOK_PK)
W=60   # fenetre de contestation : 60 secondes pour la demo

anvil --silent & ANVIL=$!
trap 'kill $ANVIL' EXIT
sleep 2

REG=$(forge create src/Registre.sol:Registre --rpc-url $RPC --private-key $OWNER_PK \
      --broadcast --constructor-args $W | grep "Deployed to" | awk '{print $3}')
echo "Registre deploye : $REG"

cast send $REG "setRegistrar(address,bool)" $FACILITATEUR true --rpc-url $RPC --private-key $OWNER_PK >/dev/null
cast send $REG "setRevoker(address,bool)"   $HOOK true         --rpc-url $RPC --private-key $OWNER_PK >/dev/null

ID=$(cast keccak "paiement d'Alice")
echo "paymentId : $ID"
echo; echo "--- Vera avant tout :";                python3 offchain/vera.py $REG $ID --rpc $RPC | head -2

cast send $REG "register(bytes32)" $ID --rpc-url $RPC --private-key $FACILITATEUR_PK >/dev/null
echo; echo "--- Vera apres le paiement :";          python3 offchain/vera.py $REG $ID --rpc $RPC | head -2

cast rpc evm_increaseTime $((W+1)) --rpc-url $RPC >/dev/null; cast rpc evm_mine --rpc-url $RPC >/dev/null
echo; echo "--- Vera apres la fenetre w :";        python3 offchain/vera.py $REG $ID --rpc $RPC | head -2

cast send $REG "revoke(bytes32,uint8,bytes32)" $ID 1 $(cast keccak "tx remboursement") \
     --rpc-url $RPC --private-key $HOOK_PK >/dev/null
echo; echo "--- Vera apres le remboursement :";    python3 offchain/vera.py $REG $ID --rpc $RPC
