#!/usr/bin/env bash
# Demo pas a pas sur anvil, avec le facilitateur et Vera en Python.
# Usage : bash demo.sh [refund|void|arbitre|reclaim|transfert]     (AUTO=1 : sans pause)
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.foundry/bin:$PATH"
RPC=http://127.0.0.1:8545

anvil --silent & ANVIL=$!
trap 'kill $ANVIL 2>/dev/null' EXIT
sleep 2

# Comptes publics d'anvil : 0 = facilitateur et deployeur, 1 = arbitre.
PRIVATE_KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80 \
ARBITRE=$(cast wallet address 0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d) W=${W:-60} \
  forge script script/Deploy.s.sol:Deploy --rpc-url $RPC --broadcast >deploy.log 2>&1 \
  || { cat deploy.log; exit 1; }
rm -f deploy.log

RPC_URL=$RPC ${PY:-.venv/bin/python} offchain/demo.py "${1:-refund}"
