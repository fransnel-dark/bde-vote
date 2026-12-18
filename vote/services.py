"""Enregistrement d'un vote, dans le respect des règles du scrutin, et brassage de l'urne."""
import logging
import random

from django.db import DatabaseError, connection, transaction
from django.db.models import F

from campagnes.models import Candidature, StatutValidation
from elections.models import Election, InscriptionElectorale

from .models import Bulletin

CHOIX_BLANC = "blanc"

journal = logging.getLogger(__name__)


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
        # La clôture réécrit toutes les lignes d'émargement (brasser_l_urne). Un vote qu'elle a fait
        # attendre reprend ici après elle : il est refusé, pour qu'aucun bulletin n'entre dans l'urne
        # une fois brassée.
        if not Election.objects.filter(pk=election.pk, statut=Election.Statut.OUVERT).exists():
            raise VoteImpossible("Le vote vient d'être clôturé : votre bulletin n'a pas été enregistré.")
        Bulletin.objects.create(election=election, candidature=candidature)


def brasser_l_urne(election):
    """Brasse l'urne à la clôture, comme on mélange les bulletins avant le dépouillement.

    Dans PostgreSQL, chaque ligne garde le numéro de la transaction qui l'a écrite (colonne cachée
    « xmin »). Pendant le vote, l'émargement et le bulletin d'un électeur sont écrits dans la même
    transaction : une personne qui a un accès direct à la base pourrait les rapprocher.

    À appeler dans la transaction de clôture, après le passage au statut « clos » :
    1. toutes les lignes d'émargement de l'élection sont réécrites et prennent le numéro de la
       clôture. Cette mise à jour attend la fin des votes en cours, qui verrouillent leur ligne ;
    2. les bulletins sont recréés dans un ordre aléatoire, avec de nouveaux identifiants.
    Le nombre de voix de chaque liste ne change pas. Tout se passe dans la transaction de clôture :
    si une étape échoue, la clôture est annulée et l'urne reste telle quelle.
    """
    InscriptionElectorale.objects.filter(election=election).update(a_vote=F("a_vote"))
    urne = Bulletin.objects.filter(election=election)
    choix = list(urne.values_list("candidature_id", flat=True))
    random.SystemRandom().shuffle(choix)
    urne.delete()
    Bulletin.objects.bulk_create(
        [Bulletin(election=election, candidature_id=candidature_id) for candidature_id in choix], batch_size=500
    )
    nettoyer_l_urne()


def nettoyer_l_urne():
    """Une fois la transaction en cours validée, efface les anciennes versions des lignes de l'urne.

    Après le brassage, PostgreSQL garde sur le disque les anciennes versions des lignes (avec leur
    ancien numéro de transaction) jusqu'au nettoyage (VACUUM), qu'il ne lance de lui-même que sur
    les tables assez modifiées. Le nettoyage est demandé à la clôture, puis à la publication des
    résultats : un vote encore en attente au moment de la clôture peut empêcher le premier.
    """
    transaction.on_commit(_vacuum_urne)


def _vacuum_urne():
    # VACUUM est impossible à l'intérieur d'une transaction (par exemple pendant un test).
    if connection.vendor != "postgresql" or connection.in_atomic_block:
        return
    tables = ", ".join(connection.ops.quote_name(m._meta.db_table) for m in (Bulletin, InscriptionElectorale))
    try:
        with connection.cursor() as curseur:
            curseur.execute(f"VACUUM {tables}")
    except DatabaseError:
        journal.warning("Nettoyage des anciennes versions de l'urne impossible ; PostgreSQL le fera plus tard.")
