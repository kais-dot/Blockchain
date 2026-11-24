import hashlib
import json
import time

etats = {}    # hash du paiement -> argent bloque, argent verse, deja encaisse ?
soldes = {}   # adresse -> solde en USDC (simule la blockchain)


# Donne un identifiant unique au paiement, calcule a partir de toutes ses infos.
# Les autres fonctions s'en servent pour retrouver le paiement.
def get_hash(info):
    donnees = json.dumps(info, sort_keys=True).encode()
    return hashlib.sha256(donnees).hexdigest()


# Le client paie : son argent est bloque dans la boite, pas encore donne au marchand.
# On verifie que le montant est correct et que le paiement n'a pas deja été fait.
def authorize(appelant, info, amount):
    if appelant != info["operator"]:
        raise Exception("seul l'operator peut autoriser")
    if time.time() >= info["pre_approval_expiry"]:
        raise Exception("autorisation expiree")
    if amount <= 0 or amount > info["max_amount"]:
        raise Exception("montant invalide")

    h = get_hash(info)
    if h in etats:
        raise Exception("paiement deja encaisse")
    if soldes.get(info["payer"], 0) < amount:
        raise Exception("solde insuffisant")

    soldes[info["payer"]] -= amount                  # l'argent quitte le client
    soldes["sequestre"] = soldes.get("sequestre", 0) + amount   # et reste dans la boite
    etats[h] = {"capturable": amount, "refundable": 0}


# Paiement direct : l'argent passe dans la boite et va tout de suite au marchand.
# Sert quand il n'y a pas de periode d'attente.
def charge(info, amount, fee):

    # 1) memes verifications que authorize
    if time.time() >= info["pre_approval_expiry"]:
        raise Exception("autorisation expiree")
    if amount <= 0 or amount > info["max_amount"]:
        raise Exception("montant invalide")
    if fee < 0 or fee > 10000:
        raise Exception("frais invalides")
 
    h = get_hash(info)
    if h in etats:
        raise Exception("paiement deja encaisse")  
    if soldes.get(info["payer"], 0) < amount:
        raise Exception("solde insuffisant")
 
    # 2) calcul des frais (arrondi vers le bas : le marchand garde le reste)
    frais = amount * fee // 10000
    net = amount - frais
 
    # 3) le client paie : l'argent entre dans la boite ...
    soldes[info["payer"]] -= amount
    soldes["sequestre"] = soldes.get("sequestre", 0) + amount
 
    # 4) ... et en ressort tout de suite : marchand (net) + destinataire des frais
    soldes["sequestre"] -= amount
    soldes[info["receiver"]] = soldes.get(info["receiver"], 0) + net
    receveur_frais = info.get("fee_receiver", "frais")
    soldes[receveur_frais] = soldes.get(receveur_frais, 0) + frais
 
    # 5) rien n'est bloque, mais le marchand a recu "net" : c'est le maximum remboursable
    etats[h] = {"capturable": 0, "refundable": net}
 
 
# Le marchand recupere l'argent de la boite (moins les frais).
# Se fait quand tout s'est bien passe, avant la date limite.
# fee = frais en points de base (250 = 2,5 %). Capture partielle possible :
# on peut recuperer l'argent en plusieurs fois, tant qu'il en reste dans la boite.
def capture(info, amount, fee):
    # 1) verifications
    if time.time() >= info["authorization_expiry"]:
        raise Exception("date limite depassee")      
    if amount <= 0:
        raise Exception("montant invalide")
    if fee < 0 or fee > 10000:
        raise Exception("frais invalides")
 
    h = get_hash(info)
    if h not in etats:
        raise Exception("paiement inconnu")          
    if amount > etats[h]["capturable"]:
        raise Exception("montant superieur a l'argent bloque")
 
    # 2) calcul des frais (arrondi vers le bas : le marchand garde le reste)
    frais = amount * fee // 10000
    net = amount - frais
 
    # 3) l'argent sort de la boite : marchand (net) + destinataire des frais
    soldes["sequestre"] -= amount
    soldes[info["receiver"]] = soldes.get(info["receiver"], 0) + net
    receveur_frais = info.get("fee_receiver", "frais")
    soldes[receveur_frais] = soldes.get(receveur_frais, 0) + frais
 
    # 4) mise a jour de l'etat : moins de bloque, plus de remboursable
    etats[h]["capturable"] -= amount
    etats[h]["refundable"] += net


# L'argent encore bloque dans la boite retourne au client (void et reclaim font ca).
# Renvoie le montant rendu. Refuse s'il n'y a plus rien de bloque.
def rendre_au_client(info, h):
    montant = etats[h]["capturable"]
    if montant == 0:
        raise Exception("rien a rendre au client")

    soldes["sequestre"] -= montant
    soldes[info["payer"]] = soldes.get(info["payer"], 0) + montant
    etats[h]["capturable"] = 0
    return montant


def void(info):
    h = get_hash(info)
    if h not in etats:
        raise Exception("paiement inconnu")          # jamais autorise

    rendre_au_client(info, h)


# Si le marchand n'a pas pris l'argent avant la date limite,
# le client le recupere lui-meme pour qu'il ne reste pas bloqué.
# Possible seulement APRES la date limite de capture (authorization_expiry).
def reclaim(info):
    if time.time() < info["authorization_expiry"]:
        raise Exception("date limite pas encore atteinte")   # le marchand peut encore capturer

    h = get_hash(info)
    if h not in etats:
        raise Exception("paiement inconnu")          # jamais autorise

    rendre_au_client(info, h)




# Rembourse le client apres que le marchand a ete paye.
# Possible jusqu'a la date limite de remboursement.
def refund(info, amount):
    pass


# Le client gele le paiement s'il y a un probleme.
# Tant que c'est gele, le marchand ne peut pas recuperer l'argent.
def freeze(info):
    pass


# Le client demande un remboursement en donnant une raison.
# Le marchand ou l'arbitre accepte ou refuse ensuite.
def request_refund(info, reason):
    pass


# Le client demande un remboursement en donnant une raison.
# Le marchand ou l'arbitre accepte ou refuse ensuite.
def request_refund(info, reason):
    pass
