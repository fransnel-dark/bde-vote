from django.db.models import Count, Q
from django.shortcuts import render

from campagnes.models import Candidature, StatutValidation
from elections import demo
from elections.models import Election, InscriptionElectorale
from elections.views import candidatures_en_attente, elections_visibles


def scrutin_a_la_une():
    """Élection mise en avant sur la page publique.

    Celle dont le vote est ouvert, sinon la prochaine en préparation, sinon la plus récente.
    Seuls le titre, la phase et le calendrier sont affichés : ni listes, ni programmes, ni chiffres.
    """
    for statut in (Election.Statut.OUVERT, Election.Statut.PREPARATION):
        election = Election.objects.filter(statut=statut).order_by("debut_vote").first()
        if election:
            return election
    return Election.objects.order_by("-fin_vote").first()


def vitrine(request):
    """Page de présentation, ouverte à tous : c'est la première page que voit un visiteur."""
    return render(request, "vitrine.html", {"scrutin": scrutin_a_la_une()})


def accueil(request):
    """Accueil : présentation pour un visiteur, tableau de bord selon le rôle une fois connecté."""
    utilisateur = request.user
    if not utilisateur.is_authenticated:
        return vitrine(request)

    if utilisateur.est_admin:
        elections = Election.objects.annotate(
            inscrits=Count("inscriptions", distinct=True),
            votants=Count("inscriptions", filter=Q(inscriptions__a_vote=True), distinct=True),
            listes=Count("candidatures", distinct=True),
            listes_validees=Count(
                "candidatures", filter=Q(candidatures__statut=StatutValidation.VALIDE), distinct=True
            ),
        ).order_by("-debut_vote")  # Meta.ordering est ignoré dans une requête avec agrégats
        return render(request, "accueil_admin.html", {
            "elections": elections,
            "en_attente": candidatures_en_attente(),
            "demo_autorisee": demo.demo_autorisee(),
            "demo_existe": demo.demo_existe(),
        })

    inscriptions = {
        i.election_id: i for i in InscriptionElectorale.objects.filter(electeur=utilisateur)
    }
    elections = list(elections_visibles(utilisateur))
    for election in elections:
        election.mon_inscription = inscriptions.get(election.pk)
    mes_listes = (Candidature.objects.filter(directeur=utilisateur)
                  .select_related("election", "programme").order_by("-election__debut_vote"))
    return render(request, "accueil.html", {"elections": elections, "mes_listes": mes_listes})
