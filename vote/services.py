"""Enregistrement d'un vote, dans le respect des règles du scrutin."""
from django.db import transaction

from campagnes.models import Candidature, StatutValidation
from elections.models import Election, InscriptionElectorale

from .models import Bulletin

CHOIX_BLANC = "blanc"


class VoteImpossible(Exception):
    """Le vote est refusé ; le message est destiné à l'électeur."""


def inscription_de(electeur, election):
    return InscriptionElectorale.objects.filter(election=election, electeur=electeur).first()


def candidatures_sur_bulletin(election):
    """Listes proposées sur le bulletin : uniquement les candidatures validées."""
    return election.candidatures.filter(statut=StatutValidation.VALIDE).select_related("programme")


def verifier_droit_de_vote(electeur, election):
    """Lève VoteImpossible si l'électeur ne peut pas voter maintenant."""
    inscription = inscription_de(electeur, election)
    if inscription is None:
        raise VoteImpossible("Vous n'êtes pas inscrit(e) sur la liste électorale de cette élection.")
    if inscription.a_vote:
        raise VoteImpossible("Vous avez déjà voté pour cette élection. Votre vote est définitif.")
    if election.statut != Election.Statut.OUVERT:
        raise VoteImpossible("Le vote n'est pas ouvert pour cette élection.")
    if not election.dans_plage_de_vote:
        raise VoteImpossible(
            "Le vote n'est possible que pendant la plage horaire fixée par l'administration."
        )
    return inscription


def resoudre_choix(election, choix):
    """Transforme la valeur envoyée par le formulaire en candidature (None = vote blanc)."""
    if choix == CHOIX_BLANC:
        return None
    try:
        return candidatures_sur_bulletin(election).get(pk=int(choix))
    except (TypeError, ValueError, Candidature.DoesNotExist):
        raise VoteImpossible("Choix invalide : veuillez sélectionner une liste ou le vote blanc.")


def enregistrer_vote(electeur, election, candidature):
    """Émarge l'électeur et dépose un bulletin anonyme, en une seule transaction.

    L'émargement utilise une mise à jour conditionnelle (« a_vote passe de faux à
    vrai ») : si deux requêtes arrivent en même temps, une seule réussit.
    """
    if candidature is not None and (
        candidature.election_id != election.pk or candidature.statut != StatutValidation.VALIDE
    ):
        raise VoteImpossible("Cette liste ne figure pas sur le bulletin de vote.")

    with transaction.atomic():
        # Relire l'élection dans la transaction : elle a pu être clôturée entre-temps.
        election = Election.objects.get(pk=election.pk)
        verifier_droit_de_vote(electeur, election)
        emarge = InscriptionElectorale.objects.filter(
            election=election, electeur=electeur, a_vote=False
        ).update(a_vote=True)
        if emarge != 1:
            raise VoteImpossible("Vous avez déjà voté pour cette élection. Votre vote est définitif.")
        Bulletin.objects.create(election=election, candidature=candidature)
