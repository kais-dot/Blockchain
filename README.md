# Révocation des preuves de paiement x402 avec escrow (Groupe A)

Alice paie Bob via x402r (paiement bloqué dans un escrow). Si Bob rembourse, un registre
public le signale, et Vera, une vérificatrice tierce, lit `REVOKED` sans parler à Alice ni à Bob.

## Contenu du dépôt

```
├── README.md
├── setup.sh                   installe les contrats x402r et l'environnement Python
├── run_all.sh                 rejoue tout sur Anvil (local) en une commande et produit le CSV
├── run_sepolia.sh             rejoue sur Base Sepolia (réseau public) : démo, chemins, bord de w
├── demo.sh                    démonstration pas à pas sur Anvil
├── foundry.toml               configuration Foundry
├── requirements.txt           dépendances Python
├── src/
│   ├── Registre.sol           le registre (register, revoke, status, details)
│   ├── IRegistre.sol          interface du registre, utilisée par le hook
│   └── RevokeHook.sol         le hook qui prévient le registre après refund / void
├── script/Deploy.s.sol        déploiement complet, écrit deployment.json
├── test/
│   ├── Registre.t.sol         14 tests du registre
│   └── Chemins.t.sol          16 tests des chemins de remboursement
├── offchain/
│   ├── client.py              client d'Alice, paie via les en-têtes x402
│   ├── serveur.py             serveur de Bob, répond 402 puis la ressource
│   ├── facilitateur.py        /verify et /settle (authorize puis register)
│   ├── vera.py                Vera, lit uniquement le registre
│   ├── common.py              outils partagés (réseau, comptes, contrats)
│   ├── scenario.py            joue les 7 chemins et les mesures, écrit results/mesures.csv
│   ├── demo.py                démonstration pas à pas (appelée par demo.sh)
│   ├── scenario_honnete.py    scénario honnête seul, pour Base Sepolia (démo pas à pas)
│   ├── bord_fenetre_sepolia.py  bord de la fenêtre w sur Base Sepolia
│   ├── creer_comptes.py       crée les 4 comptes de test Base Sepolia dans .env (jamais partagé)
│   ├── financer.py            vérifie et redistribue les fonds de test du facilitateur
│   ├── demo_remboursement.sh  première démonstration, en cast uniquement
│   └── demo_registre.sh       démonstration du registre seul
└── results/sepolia/deployment.json   adresses de nos contrats déployés sur Base Sepolia
```

Les résultats (`results/*.csv`) ne sont pas versionnés : `run_all.sh` et `run_sepolia.sh` les régénèrent.

## Installation sur une nouvelle machine

Dans Ubuntu, WSL (Windows) ou Linux. Une seule fois :

```bash
sudo apt update && sudo apt install -y git curl python3-venv python3-pip
curl -L https://foundry.paradigm.xyz | bash    # puis fermer et rouvrir le terminal
foundryup                                      # installe forge, anvil et cast
```

Puis récupérer le dépôt et installer ses dépendances (contrats x402r et environnement Python) :

```bash
git clone <adresse du dépôt> && cd <dossier du dépôt>
bash setup.sh
```

## Lancer le projet sur Anvil (local)

Sans fonds ni compte :

```bash
bash run_all.sh     # 30 tests, anvil, déploiement, 7 chemins, mesures, CSV
bash demo.sh        # démonstration pas à pas (chemin : refund par défaut)
```

Autres chemins de la démonstration : `bash demo.sh void`, `arbitre`, `reclaim` ou `transfert`.
`AUTO=1` devant une commande retire les pauses.

## Lancer le projet sur Base Sepolia (réseau public)

Avec l'escrow x402r et l'USDC de test officiels. Les comptes de test sont dans `.env`, qui n'est
jamais versionné (il contient des clés privées de test). Deux cas :

* **Reprendre nos comptes et nos contrats déjà déployés** (`results/sepolia/deployment.json`) :
  placer à la racine le fichier `.env` du groupe, transmis en privé. Seul notre facilitateur peut
  inscrire des paiements dans notre registre.
* **Partir de ses propres comptes** : sans `.env`, le premier lancement crée 4 comptes et affiche
  l'adresse du facilitateur. L'alimenter sur les faucets de Base Sepolia (environ 0,0005 ETH via
  portal.cdp.coinbase.com, rubrique Faucet ; 1 USDC via faucet.circle.com), puis déployer avec
  `bash run_sepolia.sh`. S'il manque des fonds, le script indique quoi envoyer et à quelle adresse.

```bash
bash run_sepolia.sh             # déploie les contrats et joue le scénario honnête
DEMO=1 bash run_sepolia.sh      # démo pas à pas, sur les contrats déjà déployés (~30 s)
CHEMINS=1 bash run_sepolia.sh   # les 7 chemins et les 3 tentatives (~13 min)
BORD=1 bash run_sepolia.sh      # bord de la fenêtre w (~2 min)
```

Ne pas lancer `run_all.sh` et `run_sepolia.sh` en même temps : ils utilisent les mêmes ports.

## Résultats (identiques sur Anvil et sur Base Sepolia)

| # | Situation | Vera lit |
|---|---|---|
| 1 | Alice paie via HTTP x402, Bob encaisse puis la rembourse | REVOKED / REFUND |
| 2 | Bob annule avant d'encaisser | REVOKED / AUTHORIZATION_CANCELLED |
| 3 | Bob encaisse la moitié, puis annule le reste | REVOKED (tout le paiement) |
| 4 | Alice conteste, l'arbitre la rembourse | REVOKED / REFUND |
| 5 | Alice reprend son argent seule (reclaim) | FINAL : trou |
| 6 | Remboursement via un opérateur sans hook (E1) | FINAL : trou |
| 7 | Remboursement par simple virement (E7) | FINAL : trou |

Surcoût du hook sur un remboursement : +54 989 gas (+61 %) sur Anvil, +55 141 gas (+50 %) sur Base Sepolia.
