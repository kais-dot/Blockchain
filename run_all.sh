#!/usr/bin/env bash
# Une commande rejoue tout en local : tests Foundry, anvil, deploiement (P2), scenario (P3 + P4),
# lecture par Vera (P1), et ecrit results/mesures.csv. Graine fixe : SEED (defaut 1).
# Prerequis : git, Foundry, Python 3.11+ (setup.sh installe le reste au premier lancement).
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.foundry/bin:$PATH"
PY=${PY:-.venv/bin/python}
RPC=http://127.0.0.1:8545

[ -d lib/x402r-contracts ] && [ -d .venv ] || bash setup.sh

forge test --gas-report | tee results_gas.txt | grep -E "Suite result|FAIL" || true

# Horloge fixe (1er janvier 2026) et +1 s par bloc : les dates, donc les paymentId et le gas,
# sont identiques a chaque execution.
anvil --silent --timestamp 1767225600 & ANVIL=$!
trap 'kill $(jobs -p) 2>/dev/null' EXIT
sleep 2
cast rpc anvil_setBlockTimestampInterval 1 --rpc-url $RPC >/dev/null

# Comptes publics d'anvil : 0 = facilitateur et deployeur, 1 = arbitre.
PRIVATE_KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80 \
ARBITRE=$(cast wallet address 0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d) W=${W:-60} \
  forge script script/Deploy.s.sol:Deploy --rpc-url $RPC --broadcast >deploy.log 2>&1 \
  || { cat deploy.log; exit 1; }
rm -f deploy.log
# forge script regroupe ses transactions dans un nombre de blocs variable : on recale l'heure.
cast rpc evm_setNextBlockTimestamp 1767229200 --rpc-url $RPC >/dev/null
cast rpc evm_mine --rpc-url $RPC >/dev/null

mkdir -p results
export RPC_URL=$RPC
# Services x402 : facilitateur (8001) et serveur de Bob (8000), pour le scenario honnete en HTTP.
.venv/bin/uvicorn facilitateur:app --app-dir offchain --port 8001 >results/services.log 2>&1 &
.venv/bin/uvicorn serveur:app --app-dir offchain --port 8000 >>results/services.log 2>&1 &
for _ in $(seq 30); do curl -s -o /dev/null http://127.0.0.1:8000/docs && curl -s -o /dev/null http://127.0.0.1:8001/docs && break; sleep 1; done

SEED=${SEED:-1} $PY offchain/scenario.py
mv results_gas.txt results/gas.txt
