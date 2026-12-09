#!/usr/bin/env bash
# Rejoue le scenario honnete sur Base Sepolia, avec l'escrow x402r et l'USDC de test officiels.
# Les autres chemins et les mesures restent faits sur Anvil (run_all.sh).
#   bash run_sepolia.sh                 vrai reseau public (fonds de test requis sur l'adresse du facilitateur)
#   DEMO=1 bash run_sepolia.sh          demo : reutilise les contrats deja deployes (results/sepolia), pause
#                                       entre les etapes, ~30 s et ~0,00001 ETH par demo.
#   CHEMINS=1 bash run_sepolia.sh       les 7 chemins et les 3 tentatives sur les contrats deja deployes (~15 min)
#   BORD=1 bash run_sepolia.sh          bord de la fenetre w, a la precision des blocs (~2 min)
#   REPETITION=1 bash run_sepolia.sh    repetition sur une copie locale de Base Sepolia (anvil --fork-url),
#                                       sans faucet : les fonds sont attribues localement, rien n'est publie.
# Resultats : results/sepolia/ (ou results/repetition_fork/). Duree : quelques minutes.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.foundry/bin:$PATH"
PY=${PY:-.venv/bin/python}
export ESCROW=0xBdEA0D1bcC5966192B070Fdf62aB4EF5b4420cff   # escrow x402r deja deploye sur Base Sepolia
export TOKEN=0x036CbD53842c5426634e7929541eC2318f3dCF7e    # USDC de test de Base Sepolia
SEPOLIA_RPC=${SEPOLIA_RPC:-https://sepolia.base.org}

[ -d lib/x402r-contracts ] && [ -d .venv ] || bash setup.sh
[ -f .env ] || $PY offchain/creer_comptes.py
set -a; . ./.env; set +a
trap 'kill $(jobs -p) 2>/dev/null' EXIT

if [ "${REPETITION:-0}" = 1 ]; then
  RPC=http://127.0.0.1:8545; SORTIE=results/repetition_fork
  # --block-time 2 : un bloc toutes les 2 s comme Base Sepolia, sinon l'heure de la chaine reste figee
  anvil --silent --fork-url "$SEPOLIA_RPC" --block-time 2 &
  sleep 6
  # Fonds locaux : 1 ETH, et 2 USDC pris a un detenteur existant (0x...dEaD), imite sur la copie locale.
  cast rpc anvil_setBalance "$FACILITATEUR_ADDRESS" 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null
  DETENTEUR=0x000000000000000000000000000000000000dEaD
  cast rpc anvil_setBalance $DETENTEUR 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null
  cast rpc anvil_impersonateAccount $DETENTEUR --rpc-url $RPC >/dev/null
  cast send $TOKEN "transfer(address,uint256)" "$FACILITATEUR_ADDRESS" 2000000 \
    --from $DETENTEUR --unlocked --rpc-url $RPC >/dev/null
else
  RPC=$SEPOLIA_RPC; SORTIE=results/sepolia
fi
DEMO=${DEMO:-0}; CHEMINS=${CHEMINS:-0}; BORD=${BORD:-0}
REUTILISE=0; [ "$DEMO" = 1 ] || [ "$CHEMINS" = 1 ] || [ "$BORD" = 1 ] && REUTILISE=1
if [ "$REUTILISE" = 1 ]; then
  [ -f results/sepolia/deployment.json ] || { echo "Aucun deploiement : lancer d'abord bash run_sepolia.sh"; exit 1; }
  cp results/sepolia/deployment.json deployment.json
  SORTIE=results/demo_sepolia
  [ "$CHEMINS" = 1 ] || [ "$BORD" = 1 ] && SORTIE=results/sepolia_chemins
fi
export RPC_URL=$RPC
[ "$(cast chain-id --rpc-url $RPC)" = 84532 ] || { echo "RPC $RPC : ce n'est pas Base Sepolia"; exit 1; }

SANS_DEPLOIEMENT=$REUTILISE CHEMINS=$CHEMINS $PY offchain/financer.py

mkdir -p "$SORTIE"
if [ "$REUTILISE" != 1 ]; then
PRIVATE_KEY=$FACILITATEUR_PRIVATE_KEY ARBITRE=$ARBITRE_ADDRESS W=${W:-60} \
  forge script script/Deploy.s.sol:Deploy --rpc-url $RPC --broadcast --slow >"$SORTIE/deploiement.log" 2>&1 \
  || { tail -20 "$SORTIE/deploiement.log"; exit 1; }
cp deployment.json "$SORTIE/"
fi

.venv/bin/uvicorn facilitateur:app --app-dir offchain --port 8001 >"$SORTIE/services.log" 2>&1 &
.venv/bin/uvicorn serveur:app --app-dir offchain --port 8000 >>"$SORTIE/services.log" 2>&1 &
for _ in $(seq 30); do curl -s -o /dev/null http://127.0.0.1:8000/docs && curl -s -o /dev/null http://127.0.0.1:8001/docs && break; sleep 1; done

if [ "$BORD" = 1 ]; then
  # Bord de la fenetre w : lecture du registre aux blocs juste avant et juste apres w (~2 min).
  RESULTATS="$SORTIE" SEED=${SEED:-1} $PY -u offchain/bord_fenetre_sepolia.py
elif [ "$CHEMINS" = 1 ]; then
  # Tous les chemins et les 3 tentatives, avec la vraie fenetre w (~15 min). Pas de bord de w ici.
  RESULTATS="$SORTIE" SEED=${SEED:-1} $PY -u offchain/scenario.py
else
  PAUSE=$DEMO RESULTATS="$SORTIE" SEED=${SEED:-1} $PY -u offchain/scenario_honnete.py
fi
