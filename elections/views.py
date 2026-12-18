import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from campagnes.models import Candidature, StatutValidation
from comptes.forms import ImportEtudiantsForm
from comptes.permissions import admin_requis
from comptes.services import ErreurFichier, importer_etudiants, lire_fichier_etudiants

from . import services
from .forms import ElectionForm, FiltreElecteursForm
from .models import Election, InscriptionElectorale

CLE_SESSION_IMPORT = "identifiants_import_{pk}"


def elections_visibles(utilisateur):
    """Élections qu'un utilisateur peut consulter."""
    if utilisateur.est_admin:
        return Election.objects.all()
    return Election.objects.filter(
        Q(inscriptions__electeur=utilisateur) | Q(candidatures__directeur=utilisateur)
    ).distinct()


def election_visible_ou_404(utilisateur, pk):
    election = elections_visibles(utilisateur).filter(pk=pk).first()
    if election is None:
        raise Http404("Élection introuvable.")
    return election


# --- Espace étudiant / public ----------------------------------------------

@login_required
def liste(request):
    elections = elections_visibles(request.user).annotate(
        nb_listes=Count("candidatures", filter=Q(candidatures__statut=StatutValidation.VALIDE), distinct=True)
    ).order_by("-debut_vote")  # Meta.ordering est ignoré dans une requête avec agrégats
    return render(request, "elections/liste.html", {"elections": elections})


@login_required
def detail(request, pk):
    election = election_visible_ou_404(request.user, pk)
    inscription = InscriptionElectorale.objects.filter(election=election, electeur=request.user).first()
    candidatures = election.candidatures.filter(statut=StatutValidation.VALIDE).select_related("programme")
    mes_listes = election.candidatures.filter(directeur=request.user)
    return render(request, "elections/detail.html", {
        "election": election,
        "inscription": inscription,
        "candidatures": candidatures,
        "mes_listes": mes_listes,
    })


# --- Administration ----------------------------------------------------------

@admin_requis
@require_POST
def reinitialiser_demo(request):
    """Recrée la démonstration (deux élections [Démo]) avec un calendrier à jour, avant une présentation."""
    from . import demo

    if not demo.demo_autorisee():
        raise Http404("Démonstration désactivée.")
    try:
        resume = demo.creer_demo(reinitialiser=True)
    except demo.DemoIndisponible as erreur:
        messages.error(request, str(erreur))
        return redirect("accueil")
    messages.success(
        request,
        "La démonstration a été recréée : l'élection en cours est en préparation, celle de l'année "
        "précédente a ses résultats publiés.",
    )
    for avertissement in resume["avertissements"]:
        messages.warning(request, avertissement)
    return redirect("accueil")


@admin_requis
def creer(request):
    form = ElectionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        election = form.save(commit=False)
        election.cree_par = request.user
        election.save()
        messages.success(request, "L'élection a été créée. Importez maintenant la liste des électeurs.")
        return redirect("elections:gestion", pk=election.pk)
    return render(request, "elections/formulaire.html", {"form": form})


@admin_requis
def modifier(request, pk):
    election = get_object_or_404(Election, pk=pk)
    if not election.calendrier_modifiable:
        messages.error(request, "Le calendrier ne peut plus être modifié après la clôture du vote.")
        return redirect("elections:gestion", pk=pk)
    form = ElectionForm(request.POST or None, instance=election)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "L'élection a été mise à jour.")
        return redirect("elections:gestion", pk=pk)
    return render(request, "elections/formulaire.html", {"form": form, "election": election})


@admin_requis
@require_POST
def supprimer(request, pk):
    election = get_object_or_404(Election, pk=pk)
    if not election.en_preparation or election.bulletins.exists():
        messages.error(request, "Seule une élection en préparation peut être supprimée.")
        return redirect("elections:gestion", pk=pk)
    titre = str(election)
    election.delete()
    messages.success(request, f"L'élection « {titre} » a été supprimée.")
    return redirect("accueil")


@admin_requis
def gestion(request, pk):
    election = get_object_or_404(Election, pk=pk)
    candidatures = election.candidatures.select_related("directeur", "programme").order_by("nom")
    bloquants, avertissements = services.controles_ouverture(election) if election.en_preparation else ([], [])
    return render(request, "elections/gestion.html", {
        "election": election,
        "candidatures": candidatures,
        "nb_inscrits": election.nb_inscrits,
        "nb_votants": election.nb_votants,
        "nb_validees": candidatures.filter(statut=StatutValidation.VALIDE).count(),
        "bloquants": bloquants,
        "avertissements": avertissements,
    })


@admin_requis
def electeurs(request, pk):
    election = get_object_or_404(Election, pk=pk)
    inscriptions = election.inscriptions.select_related("electeur").order_by("electeur__last_name",
                                                                             "electeur__first_name")
    filieres = (election.inscriptions.exclude(electeur__filiere="")
                .values_list("electeur__filiere", flat=True).distinct().order_by("electeur__filiere"))
    filtre = FiltreElecteursForm(request.GET or None, filieres=filieres)
    if filtre.is_valid():
        q = filtre.cleaned_data["q"].strip()
        if q:
            inscriptions = inscriptions.filter(
                Q(electeur__matricule__icontains=q) | Q(electeur__last_name__icontains=q)
                | Q(electeur__first_name__icontains=q)
            )
        if filtre.cleaned_data["filiere"]:
            inscriptions = inscriptions.filter(electeur__filiere=filtre.cleaned_data["filiere"])
        if filtre.cleaned_data["a_vote"]:
            inscriptions = inscriptions.filter(a_vote=filtre.cleaned_data["a_vote"] == "oui")
    page = Paginator(inscriptions, 50).get_page(request.GET.get("page"))
    parametres = request.GET.copy()
    parametres.pop("page", None)
    return render(request, "elections/electeurs.html", {
        "election": election,
        "page": page,
        "filtre": filtre,
        "parametres": parametres.urlencode(),
        "total": election.nb_inscrits,
        "identifiants_disponibles": CLE_SESSION_IMPORT.format(pk=pk) in request.session,
    })


@admin_requis
def importer_electeurs(request, pk):
    election = get_object_or_404(Election, pk=pk)
    if not election.en_preparation:
        messages.error(request, "La liste électorale est figée une fois le vote ouvert.")
        return redirect("elections:electeurs", pk=pk)
    form = ImportEtudiantsForm(request.POST or None, request.FILES or None)
    rapport = None
    if request.method == "POST" and form.is_valid():
        try:
            lignes = lire_fichier_etudiants(form.cleaned_data["fichier"])
        except ErreurFichier as exc:
            form.add_error("fichier", str(exc))
        else:
            rapport = importer_etudiants(lignes)
            rapport.ajoutes, rapport.deja_inscrits = services.inscrire_electeurs(election, rapport.utilisateurs)
            if rapport.identifiants:
                cle = CLE_SESSION_IMPORT.format(pk=pk)
                precedents = request.session.get(cle, [])
                request.session[cle] = precedents + [list(i) for i in rapport.identifiants]
            niveau = messages.WARNING if rapport.erreurs else messages.SUCCESS
            messages.add_message(
                request, niveau,
                f"{rapport.ajoutes} électeur(s) ajouté(s) à la liste électorale"
                + (f", {len(rapport.erreurs)} ligne(s) ignorée(s)." if rapport.erreurs else "."),
            )
    return render(request, "elections/importer.html", {"election": election, "form": form, "rapport": rapport})


@admin_requis
@never_cache
def telecharger_identifiants(request, pk):
    """Fichier des mots de passe provisoires des comptes créés à l'import (téléchargeable une fois)."""
    election = get_object_or_404(Election, pk=pk)
    identifiants = request.session.pop(CLE_SESSION_IMPORT.format(pk=pk), None)
    if not identifiants:
        messages.info(request, "Aucun identifiant à télécharger (le fichier ne peut être téléchargé qu'une fois).")
        return redirect("elections:electeurs", pk=pk)
    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    horodatage = timezone.localtime().strftime("%Y%m%d-%H%M")
    reponse["Content-Disposition"] = f'attachment; filename="identifiants-election-{election.pk}-{horodatage}.csv"'
    reponse.write("﻿")  # BOM pour l'ouverture correcte des accents dans Excel
    ecrivain = csv.writer(reponse, delimiter=";")
    ecrivain.writerow(["matricule", "nom", "mot_de_passe_provisoire"])
    ecrivain.writerows(identifiants)
    return reponse


@admin_requis
@require_POST
def retirer_electeur(request, pk, inscription_pk):
    inscription = get_object_or_404(InscriptionElectorale, pk=inscription_pk, election_id=pk)
    if not inscription.election.en_preparation:
        messages.error(request, "La liste électorale est figée une fois le vote ouvert.")
    else:
        inscription.delete()
        messages.success(request, f"{inscription.electeur} a été retiré(e) de la liste électorale.")
    return redirect("elections:electeurs", pk=pk)


def _transition(request, pk, action, succes):
    election = get_object_or_404(Election, pk=pk)
    try:
        action(election)
    except services.TransitionImpossible as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, succes)
    return redirect("elections:gestion", pk=pk)


@admin_requis
@require_POST
def ouvrir_vote(request, pk):
    return _transition(request, pk, services.ouvrir_vote,
                       "Le vote est ouvert. Les programmes et la liste électorale sont désormais figés.")


@admin_requis
@require_POST
def cloturer_vote(request, pk):
    return _transition(request, pk, services.cloturer_vote,
                       "Le vote est clôturé. Vous pouvez consulter le dépouillement puis publier les résultats.")


@admin_requis
@require_POST
def publier_resultats(request, pk):
    return _transition(request, pk, services.publier_resultats,
                       "Les résultats sont publiés et visibles par tous les électeurs.")


@admin_requis
def participation(request, pk):
    election = get_object_or_404(Election, pk=pk)
    par_filiere = (
        election.inscriptions.values("electeur__filiere")
        .annotate(inscrits=Count("pk"), votants=Count("pk", filter=Q(a_vote=True)))
        .order_by("electeur__filiere")
    )
    lignes = [
        {
            "filiere": ligne["electeur__filiere"] or "Non renseignée",
            "inscrits": ligne["inscrits"],
            "votants": ligne["votants"],
            "taux": round(100 * ligne["votants"] / ligne["inscrits"], 1) if ligne["inscrits"] else 0,
        }
        for ligne in par_filiere
    ]
    nb_inscrits, nb_votants = election.nb_inscrits, election.nb_votants
    return render(request, "elections/participation.html", {
        "election": election,
        "nb_inscrits": nb_inscrits,
        "nb_votants": nb_votants,
        "nb_abstentions": nb_inscrits - nb_votants,
        "taux": election.taux_participation,
        "lignes": lignes,
        "maintenant": timezone.now(),
    })


def candidatures_en_attente():
    """Candidatures ou programmes soumis qui attendent une décision de l'administration."""
    return (
        Candidature.objects.filter(election__statut=Election.Statut.PREPARATION)
        .filter(Q(statut=StatutValidation.SOUMIS) | Q(programme__statut=StatutValidation.SOUMIS))
        .select_related("election", "programme")
    )
