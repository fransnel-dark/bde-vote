"""Cycle de vie d'une élection : inscription des électeurs, ouverture, clôture, publication."""
from django.db import connection, transaction
from django.utils import timezone

from campagnes.models import StatutValidation
from vote.services import brasser_l_urne, nettoyer_l_urne

from .models import Election, InscriptionElectorale


class TransitionImpossible(Exception):
    pass


def inscrire_electeurs(election, utilisateurs):
    """Ajoute les utilisateurs à la liste électorale ; renvoie (ajoutés, déjà inscrits)."""
    if not election.en_preparation:
        raise TransitionImpossible("La liste électorale est figée une fois le vote ouvert.")
    deja = set(
        InscriptionElectorale.objects.filter(election=election, electeur__in=utilisateurs)
        .values_list("electeur_id", flat=True)
    )
    nouveaux = [InscriptionElectorale(election=election, electeur=u) for u in utilisateurs if u.pk not in deja]
    InscriptionElectorale.objects.bulk_create(nouveaux, ignore_conflicts=True)
    return len(nouveaux), len(deja)


def controles_ouverture(election):
    """Renvoie (points bloquants, avertissements) avant l'ouverture du vote."""
    bloquants, avertissements = [], []
    if not election.inscriptions.exists():
        bloquants.append("Aucun électeur n'est inscrit sur la liste électorale.")
    validees = list(election.candidatures.filter(statut=StatutValidation.VALIDE).select_related("programme"))
    if not validees:
        bloquants.append("Aucune liste candidate n'a été validée.")
    if election.fin_vote <= timezone.now():
        bloquants.append("La date de fermeture du scrutin est dépassée : modifiez d'abord le calendrier.")
    for candidature in election.candidatures.exclude(statut=StatutValidation.VALIDE):
        avertissements.append(
            f"La liste « {candidature.nom} » n'est pas validée ({candidature.get_statut_display().lower()}) : "
            "elle ne figurera pas sur le bulletin."
        )
    for candidature in validees:
        programme = getattr(candidature, "programme", None)
        if programme is None or not programme.est_valide:
            avertissements.append(
                f"Le programme de « {candidature.nom} » n'est pas validé : il ne sera pas visible des électeurs "
                "et ne pourra plus être modifié."
            )
    return bloquants, avertissements


def _verrouiller(election):
    """Verrouille la ligne de l'élection jusqu'à la fin de la transaction.

    PostgreSQL : SELECT … FOR NO KEY UPDATE. Deux changements d'état s'attendent, mais un vote en
    cours peut encore vérifier la clé étrangère de son bulletin vers l'élection : sans cela, le vote
    et la clôture s'attendraient l'un l'autre (interblocage).
    """
    no_key = connection.features.has_select_for_no_key_update
    return Election.objects.select_for_update(no_key=no_key).get(pk=election.pk)


def ouvrir_vote(election):
    with transaction.atomic():
        election = _verrouiller(election)
        if election.statut != Election.Statut.PREPARATION:
            raise TransitionImpossible("Le vote ne peut être ouvert que pour une élection en préparation.")
        bloquants, _ = controles_ouverture(election)
        if bloquants:
            raise TransitionImpossible(" ".join(bloquants))
        election.statut = Election.Statut.OUVERT
        election.ouvert_le = timezone.now()
        election.save(update_fields=["statut", "ouvert_le"])
    return election


def cloturer_vote(election):
    with transaction.atomic():
        election = _verrouiller(election)
        if election.statut != Election.Statut.OUVERT:
            raise TransitionImpossible("Seul un vote ouvert peut être clôturé.")
        election.statut = Election.Statut.CLOS
        election.clos_le = timezone.now()
        election.save(update_fields=["statut", "clos_le"])
        brasser_l_urne(election)
    return election


def publier_resultats(election):
    with transaction.atomic():
        election = _verrouiller(election)
        if election.statut != Election.Statut.CLOS:
            raise TransitionImpossible("Les résultats ne peuvent être publiés qu'après la clôture du vote.")
        election.statut = Election.Statut.PUBLIE
        election.publie_le = timezone.now()
        election.save(update_fields=["statut", "publie_le"])
        nettoyer_l_urne()
    return election
