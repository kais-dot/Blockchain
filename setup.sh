#!/usr/bin/env bash
# Installe les dependances : contrats officiels x402r (commit 8345776) et environnement Python.
# Prerequis : git, Foundry (forge, anvil, cast), Python 3.11+ avec venv.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d lib/x402r-contracts ]; then
  git clone https://github.com/BackTrackCo/x402r-contracts lib/x402r-contracts
  git -C lib/x402r-contracts checkout 8345776e99d68555634589bfa2a141149410d8a1
  git -C lib/x402r-contracts submodule update --init --recursive
fi
if [ ! -d .venv ]; then
  python3 -m venv .venv || { echo "Installer venv : sudo apt install python3-venv"; exit 1; }
fi
.venv/bin/pip install -q -r requirements.txt
