# Groupe B : remboursements sans escrow

## Lancer
    pip install -r requirements.txt
    python run_all.py                  # chaine simulee en memoire, pas de gas
    # chaine locale (Foundry) : deux terminaux "anvil -p 8545" et "anvil -p 8546", puis
    python run_all.py --backend anvil --graines 1   # commencer petit

## Etat
- Teste : logique en memoire (acteurs, detecteur, simulation, mesures, tests).
- NON teste : `contracts/*.sol` (jamais compiles), `groupeb/evm.py`, `services.py`.
- `client_transaction.py` / `server_transaction.py` : inchanges. Ils utilisent le facilitateur
  public et ne sont PAS relies au registre.

## Hypotheses a faire valider
- Registre : statuts unknown / pending / final / revoked ; seul le facilitateur enregistre ;
  seuls le vendeur et le prestataire revoquent ; revoke impossible apres la fenetre w (en blocs).
- reason : 1 = REFUND.
- Prestataire : accepte theta*montant <= remboursement <= montant (theta = 0,9) ; un seul
  remboursement par paiement ; un partiel accepte revoque tout le paiement.
- Detecteur : vendeur vers payeur, dans la fenetre, montant a 5 % pres, un transfert par paiement.
- Courbes : vendeurs tous en autogestion (part de geres = 0).
- E5 : frais de 10 % ; E4 : 4 fractions.

## Jeu de donnees et injection
Graine fixe. Bruit = transferts vendeur vers payeur, montant uniforme entre 90 % et 100 %,
meles aux remboursements. Etiquettes dans `verite_terrain.csv`, jamais lues par le detecteur.

## Reste a faire
- Executer sur Anvil (necessaire pour le gas : mesures 1 et 5).
- Mesure 5 : comportement au bord de la fenetre.
- `evasions.csv` ne contient qu'une execution par cas.
- Rapport, controle d'anonymat avant de rendre le depot (.env, historique git).
