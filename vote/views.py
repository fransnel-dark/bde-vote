from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from elections.views import election_visible_ou_404

from . import services


def _refuser(request, election, exc):
    messages.error(request, str(exc))
    return redirect("elections:detail", pk=election.pk)


@login_required
@never_cache
def bulletin(request, election_pk):
    """Étape 1 : choix d'une liste (ou du vote blanc)."""
    election = election_visible_ou_404(request.user, election_pk)
    try:
        services.verifier_droit_de_vote(request.user, election)
    except services.VoteImpossible as exc:
        return _refuser(request, election, exc)

    erreur = None
    if request.method == "POST":
        try:
            candidature = services.resoudre_choix(election, request.POST.get("choix"))
        except services.VoteImpossible as exc:
            erreur = str(exc)
        else:
            # Étape 2 : récapitulatif. Le choix transite uniquement dans le formulaire POST,
            # jamais dans l'URL, la session ou les messages.
            return render(request, "vote/confirmation.html", {
                "election": election,
                "candidature": candidature,
                "choix": candidature.pk if candidature else services.CHOIX_BLANC,
            })
    return render(request, "vote/bulletin.html", {
        "election": election,
        "candidatures": services.candidatures_sur_bulletin(election),
        "choix_blanc": services.CHOIX_BLANC,
        "erreur": erreur,
    })


@login_required
@never_cache
@require_POST
def confirmer(request, election_pk):
    """Étape 3 : dépôt définitif du bulletin."""
    election = election_visible_ou_404(request.user, election_pk)
    try:
        candidature = services.resoudre_choix(election, request.POST.get("choix"))
        services.enregistrer_vote(request.user, election, candidature)
    except services.VoteImpossible as exc:
        return _refuser(request, election, exc)
    return redirect("vote:a_vote", election_pk=election.pk)


@login_required
@never_cache
def a_vote(request, election_pk):
    election = election_visible_ou_404(request.user, election_pk)
    inscription = services.inscription_de(request.user, election)
    if not inscription or not inscription.a_vote:
        return redirect("elections:detail", pk=election.pk)
    return render(request, "vote/a_vote.html", {"election": election})
