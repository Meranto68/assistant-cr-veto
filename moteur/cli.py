"""Commandes tapées au clavier : python -m moteur <commande>."""

from __future__ import annotations

import argparse
import sys
import webbrowser

import httpx

from .chatgpt import demander, lister_modeles
from .chemins import dossier_donnees, identifiant_poste
from .coffre import Coffre
from .erreurs import ErreurMoteur
from .oauth import (PORT_PAR_DEFAUT, attendre_retour, deconnecter, jeton_valide, port_libre,
                    se_connecter)


def _client() -> httpx.Client:
    return httpx.Client(timeout=30.0)


def _jeton(http: httpx.Client, coffre: Coffre):
    return lambda forcer=False: jeton_valide(http, coffre, forcer)


def _connexion(args: argparse.Namespace) -> int:
    dossier = dossier_donnees()
    coffre = Coffre(dossier)
    if args.coller:
        port = PORT_PAR_DEFAUT

        def obtenir_retour(url: str) -> str:
            print("1. Ouvrez cette adresse dans votre navigateur et connectez-vous à ChatGPT :")
            print(url)
            print("2. À la fin, la page ne s'affiche pas : c'est normal. Copiez l'adresse complète "
                  "de cette page (barre d'adresse) et collez-la ici.")
            return input("Adresse : ")
    else:
        port = port_libre()

        def obtenir_retour(url: str) -> str:
            def ouvrir() -> None:
                print("Le navigateur s'ouvre pour la connexion à ChatGPT.")
                print("S'il ne s'ouvre pas, copiez cette adresse dans le navigateur :")
                print(url)
                webbrowser.open(url)
            return attendre_retour(port, pret=ouvrir)

    with _client() as http:
        ids = se_connecter(http, coffre, identifiant_poste(dossier), obtenir_retour, port=port)
    print(f"Connecté à ChatGPT ({ids.email}). L'abonnement peut être utilisé.")
    print("Pensez à désactiver l'utilisation de vos échanges pour l'entraînement dans "
          "ChatGPT, Paramètres, Gestion des données.")
    return 0


def _modeles(args: argparse.Namespace) -> int:
    coffre = Coffre(dossier_donnees())
    with _client() as http:
        modeles = lister_modeles(http, _jeton(http, coffre))
    if not modeles:
        print("Aucun modèle disponible pour ce compte.")
        return 1
    for m in modeles:
        print(f"{m.slug}  ({m.nom})")
    return 0


def _premier_modele(http: httpx.Client, coffre: Coffre) -> str:
    modeles = lister_modeles(http, _jeton(http, coffre))
    if not modeles:
        raise ErreurMoteur("Aucun modèle ChatGPT disponible pour ce compte.")
    return modeles[0].slug


def _bonjour(args: argparse.Namespace) -> int:
    coffre = Coffre(dossier_donnees())
    with _client() as http:
        modele = args.modele or _premier_modele(http, coffre)
        texte = demander(http, _jeton(http, coffre), modele, "Réponds en français, en une phrase.",
                         [{"role": "user", "content": "Dis bonjour."}])
    print(texte)
    return 0


def _deconnexion(args: argparse.Namespace) -> int:
    coffre = Coffre(dossier_donnees())
    with _client() as http:
        confirme = deconnecter(http, coffre)
    if args.oublier:
        coffre.supprimer()
    if confirme:
        print("Déconnecté de ChatGPT sur ce poste.")
    else:
        print("Jetons effacés sur ce poste, mais OpenAI n'a pas confirmé la déconnexion : "
              "retirez l'application dans ChatGPT, Paramètres, Applications connectées.")
    return 0


def _analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(
        prog="python -m moteur",
        description="Moteur de rédaction des comptes rendus de consultation vétérinaire.")
    commandes = analyseur.add_subparsers(dest="commande", required=True, metavar="commande")
    p = commandes.add_parser("connexion", help="se connecter à son compte ChatGPT")
    p.add_argument("--coller", action="store_true",
                   help="coller l'adresse de retour à la main (Codespaces, autre machine)")
    p.set_defaults(action=_connexion)
    p = commandes.add_parser("modeles", help="lister les modèles disponibles")
    p.set_defaults(action=_modeles)
    p = commandes.add_parser("bonjour", help="essai rapide de la connexion")
    p.add_argument("--modele", help="modèle à utiliser (par défaut le premier de la liste)")
    p.set_defaults(action=_bonjour)
    p = commandes.add_parser("deconnexion", help="se déconnecter de ChatGPT sur ce poste")
    p.add_argument("--oublier", action="store_true",
                   help="oublier aussi le compte enregistré (pour changer de compte)")
    p.set_defaults(action=_deconnexion)
    return analyseur


def main(argv: list[str] | None = None) -> int:
    args = _analyseur().parse_args(argv)
    try:
        return args.action(args)
    except ErreurMoteur as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrompu.", file=sys.stderr)
        return 130
