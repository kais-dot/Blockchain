#!/usr/bin/env bash
# Demo pas a pas P1 + P2 sur anvil : Alice paie Bob, Bob rembourse, Vera lit le registre.
# Usage (depuis la racine du projet) : bash offchain/demo_remboursement.sh
#   AUTO=1 bash offchain/demo_remboursement.sh   -> sans pause entre les etapes
set -e
cd "$(dirname "$0")/.."
export PATH="$HOME/.foundry/bin:$PATH"

RPC=http://127.0.0.1:8545
W=60                       # fenetre de contestation w, en secondes
MONTANT=100000000000000000000   # 100 USDC de test (18 decimales)

# Comptes de test publics d'anvil (cles connues de tous, sans valeur)
PK_FACI=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80   # deployeur = facilitateur
ARBITRE=$(cast wallet address 0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d)
PK_ALICE=0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a
PK_BOB=0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6
ALICE=$(cast wallet address $PK_ALICE)
BOB=$(cast wallet address $PK_BOB)

STATUTS=(UNKNOWN PROVISIONAL FINAL REVOKED)
MOTIFS=(NONE REFUND DISPUTE AUTHORIZATION_CANCELLED DUPLICATE_USE COLLUSION OTHER)

etape() { echo; echo "================ $1"; }
pause() { [ -n "$AUTO" ] || read -rp "   (Entree pour continuer) " _; }
envoyer() {  # envoie une transaction et affiche hash + gas
  local pk=$1; shift
  local out; out=$(cast send "$@" --rpc-url $RPC --private-key "$pk")
  echo "   tx  : $(echo "$out" | awk '/^transactionHash/{print $2}')"
  echo "   gas : $(echo "$out" | awk '/^gasUsed/{print $2}')"
}
solde() { cast from-wei "$(cast call $TOKEN 'balanceOf(address)(uint256)' "$1" --rpc-url $RPC | awk '{print $1}')" | awk '{printf "%g", $1}'; }
soldes() { echo "   Alice : $(solde $ALICE) USDC | Bob : $(solde $BOB) USDC | escrow : $(solde $TOKENSTORE) USDC"; }
vera() {  # Vera ne lit QUE le registre
  local r; r=$(cast call $REG 'details(bytes32)(uint8,uint8,bytes32,uint64,uint64,uint64)' $ID --rpc-url $RPC)
  local st mo ev rb vb
  st=$(echo "$r" | sed -n 1p); mo=$(echo "$r" | sed -n 2p); ev=$(echo "$r" | sed -n 3p)
  rb=$(echo "$r" | sed -n 5p | awk '{print $1}'); vb=$(echo "$r" | sed -n 6p | awk '{print $1}')
  echo "   Vera lit : ${STATUTS[$st]}$( [ "$st" = 3 ] && echo " / motif ${MOTIFS[$mo]} / preuve $ev / bloc register $rb -> bloc revoke $vb" )"
}

etape "0. Demarrage d'anvil (blockchain locale)"
anvil --silent & ANVIL=$!
trap 'kill $ANVIL 2>/dev/null' EXIT
sleep 2
echo "   Alice = $ALICE"; echo "   Bob   = $BOB"

etape "1. Deploiement (script de P2) : escrow, Registre de P1, hooks, operateur"
OUT=$(PRIVATE_KEY=$PK_FACI ARBITRE=$ARBITRE W=$W forge script script/Deploy.s.sol:Deploy --rpc-url $RPC --broadcast 2>&1)
adr() { echo "$OUT" | awk -v n="$1" '$0 ~ "^ +"n" 0x" {print $NF; exit}'; }
ESCROW=$(adr Escrow); REG=$(adr Registre); OP=$(adr PaymentOperator)
HOOK=$(adr "RevokeHook refund"); REFUNDCOL=$(adr ReceiverRefundCollector)
echo "   Escrow          $ESCROW"
echo "   Registre (P1)   $REG   (fenetre w = $W s)"
echo "   RevokeHook (P2) $HOOK"
echo "   PaymentOperator $OP"
echo "   Le hook est-il autorise a revoquer ? $(cast call $REG 'isRevoker(address)(bool)' $HOOK --rpc-url $RPC)"
pause

etape "2. Jeton USDC de test : 1000 pour Alice"
TOKEN=$(forge create lib/x402r-contracts/test/mocks/MockERC20.sol:MockERC20 --rpc-url $RPC --private-key $PK_FACI --broadcast --constructor-args "USDC test" "USDC" | awk '/Deployed to/{print $3}')
COLLECTEUR=$(forge create lib/x402r-contracts/lib/commerce-payments/src/collectors/PreApprovalPaymentCollector.sol:PreApprovalPaymentCollector --rpc-url $RPC --private-key $PK_FACI --broadcast --constructor-args $ESCROW | awk '/Deployed to/{print $3}')
TOKENSTORE=$(cast call $ESCROW 'getTokenStore(address)(address)' $OP --rpc-url $RPC)
cast send $TOKEN 'mint(address,uint256)' $ALICE 1000000000000000000000 --rpc-url $RPC --private-key $PK_FACI >/dev/null
cast send $TOKEN 'approve(address,uint256)' $COLLECTEUR $MONTANT --rpc-url $RPC --private-key $PK_ALICE >/dev/null
cast send $TOKEN 'approve(address,uint256)' $REFUNDCOL $MONTANT --rpc-url $RPC --private-key $PK_BOB >/dev/null
soldes
pause

etape "3. Alice prepare le paiement de 100 USDC a Bob"
T=$(cast block latest -f timestamp --rpc-url $RPC)
INFO="($OP,$ALICE,$BOB,$TOKEN,$MONTANT,$((T+3600)),$((T+172800)),$((T+2592000)),0,0,$OP,1)"
TUPLE="(address,address,address,address,uint120,uint48,uint48,uint48,uint16,uint16,address,uint256)"
ID=$(cast call $ESCROW "getHash($TUPLE)(bytes32)" "$INFO" --rpc-url $RPC)
echo "   paymentId = escrow.getHash(paymentInfo) = $ID"
envoyer $PK_ALICE $COLLECTEUR "preApprove($TUPLE)" "$INFO"
vera
pause

etape "4. Le facilitateur autorise : l'argent d'Alice part dans l'escrow"
envoyer $PK_FACI $OP "authorize($TUPLE,uint256,address,bytes)" "$INFO" $MONTANT $COLLECTEUR 0x
soldes
pause

etape "5. Le facilitateur inscrit le paiement au registre"
envoyer $PK_FACI $REG 'register(bytes32)' $ID
vera
pause

etape "6. Bob encaisse (capture) : l'escrow lui verse les 100 USDC"
envoyer $PK_BOB $OP "capture($TUPLE,uint256,bytes)" "$INFO" $MONTANT 0x
soldes
vera
pause

etape "7. Bob rembourse Alice (refund) : escrow + hook + registre dans la MEME transaction"
envoyer $PK_BOB $OP "refund($TUPLE,uint256,address,bytes)" "$INFO" $MONTANT $REFUNDCOL 0x
soldes
pause

etape "8. Vera lit le registre (sans parler a Alice ni a Bob)"
vera
pause

etape "9. On avance le temps au-dela de w : le paiement reste REVOKED (pas FINAL)"
cast rpc evm_increaseTime $((W+1)) --rpc-url $RPC >/dev/null; cast rpc evm_mine --rpc-url $RPC >/dev/null
vera
echo; echo "Fin de la demo."
