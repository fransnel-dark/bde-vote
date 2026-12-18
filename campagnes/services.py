"""Règles de gestion des candidatures et des programmes."""
from django.db import transaction
from django.utils import timezone

from comptes.models import Utilisateur
from comptes.services import generer_mot_de_passe

from .forms import DecisionForm
from .models import Candidature, Programme, StatutValidation


class ActionImpossible(Exception):
    pass


@transaction.atomic
def creer_candidature(election, nom, matricule, nom_directeur, prenom_directeur="", email_directeur=""):
    """Enregistre une liste et crée (ou promeut) le compte de son Directeur de campagne.

    Renvoie (candidature, directeur, mot_de_passe_provisoire ou None si le compte existait).
    """
    if not election.en_preparation:
        raise ActionImpossible("Les listes ne peuvent plus être enregistrées une fois le vote ouvert.")
    mot_de_passe = None
    directeur = Utilisateur.objects.filter(matricule=matricule).first()
    if directeur is None:
        mot_de_passe = generer_mot_de_passe()
        directeur = Utilisateur.objects.create_user(
            matricule=matricule, password=mot_de_passe, last_name=nom_directeur, first_name=prenom_directeur,
            email=email_directeur, role=Utilisateur.Role.DIRECTEUR, mot_de_passe_provisoire=True,
        )
    elif directeur.role == Utilisateur.Role.ETUDIANT:
        directeur.role = Utilisateur.Role.DIRECTEUR
        directeur.save(update_fields=["role"])
    candidature = Candidature.objects.create(election=election, nom=nom, directeur=directeur)
    Programme.objects.create(candidature=candidature)
    return candidature, directeur, mot_de_passe


def programme_de(candidature):
    programme, _ = Programme.objects.get_or_create(candidature=candidature)
    return programme


def soumettre_candidature(candidature):
    if not candidature.modifiable:
        raise ActionImpossible("Cette fiche ne peut pas être soumise dans son état actuel.")
    manques = candidature.manques_pour_soumission()
    if manques:
        raise ActionImpossible("Avant de soumettre la fiche, ajoutez : " + ", ".join(manques) + ".")
    candidature.statut = StatutValidation.SOUMIS
    candidature.soumise_le = timezone.now()
    candidature.save(update_fields=["statut", "soumise_le"])


def soumettre_programme(programme):
    if not programme.modifiable:
        raise ActionImpossible("Ce programme ne peut pas être soumis dans son état actuel.")
    manques = programme.manques_pour_soumission()
    if manques:
        raise ActionImpossible("Avant de soumettre le programme, ajoutez : " + ", ".join(manques) + ".")
    programme.statut = StatutValidation.SOUMIS
    programme.soumis_le = timezone.now()
    programme.save(update_fields=["statut", "soumis_le"])


_STATUT_PAR_DECISION = {
    DecisionForm.VALIDER: StatutValidation.VALIDE,
    DecisionForm.CORRIGER: StatutValidation.A_CORRIGER,
    DecisionForm.REJETER: StatutValidation.REJETE,
}


def decider(objet, decision, commentaire=""):
    """Décision de l'administration sur une candidature ou un programme soumis."""
    election = objet.election if isinstance(objet, Candidature) else objet.candidature.election
    if not election.en_preparation:
        raise ActionImpossible("Les décisions ne sont plus possibles une fois le vote ouvert.")
    if objet.statut in {StatutValidation.BROUILLON, StatutValidation.A_CORRIGER}:
        # L'administration peut revenir sur une décision tant que le vote n'est pas ouvert,
        # mais pas statuer sur un brouillon que le directeur n'a pas (re)soumis.
        raise ActionImpossible("Le Directeur de campagne n'a pas encore soumis cet élément.")
    if isinstance(objet, Programme) and decision == DecisionForm.REJETER:
        raise ActionImpossible("Un programme ne se rejette pas : demandez des corrections.")
    objet.statut = _STATUT_PAR_DECISION[decision]
    objet.commentaire_admin = commentaire.strip()
    objet.decision_le = timezone.now()
    objet.save(update_fields=["statut", "commentaire_admin", "decision_le"])
