"""Erreurs du moteur. Chaque message est en français et dit quoi faire."""

from __future__ import annotations


class ErreurMoteur(Exception):
    """Erreur affichable telle quelle à l'utilisateur."""

    message_par_defaut = "Une erreur est survenue dans le moteur."

    def __init__(self, message: str | None = None, details: str = "") -> None:
        self.message = message or self.message_par_defaut
        self.details = details
        super().__init__(f"{self.message} ({details})" if details else self.message)


class ReconnexionNecessaire(ErreurMoteur):
    message_par_defaut = ("La connexion à ChatGPT n'est plus valable. "
                          "Reconnectez-vous dans les réglages de l'extension (ou : python -m moteur connexion)")


class AbonnementNonActive(ErreurMoteur):
    message_par_defaut = (
        "L'usage de l'abonnement ChatGPT n'est pas autorisé pour ce compte. "
        "Il faut un abonnement Plus ou Pro et accepter l'autorisation demandée "
        "pendant la connexion (réglages de l'extension).")


class ConnexionRefusee(ErreurMoteur):
    message_par_defaut = "La connexion à ChatGPT a été refusée. Relancez la connexion dans les réglages de l'extension (ou : python -m moteur connexion)"


class QuotaAtteint(ErreurMoteur):
    message_par_defaut = (
        "Quota ChatGPT atteint : patientez avant de relancer. "
        "Le détail est dans ChatGPT, Paramètres, Utilisation.")


class ServiceIndisponible(ErreurMoteur):
    message_par_defaut = (
        "ChatGPT ne répond pas pour le moment (réseau coupé ou service indisponible). "
        "Réessayez dans quelques minutes.")


class ReponseInvalide(ErreurMoteur):
    message_par_defaut = (
        "La réponse de ChatGPT est incomplète ou illisible : aucun compte rendu n'a été produit. "
        "Relancez la rédaction.")


class MicroIndisponible(ErreurMoteur):
    message_par_defaut = ("Le micro choisi n'est pas disponible. Branchez-le ou choisissez-en "
                          "un autre dans les réglages de l'extension.")
