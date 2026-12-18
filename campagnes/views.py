from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from comptes.permissions import admin_requis
from comptes.views import memoriser_identifiants
from elections.models import Election
from elections.views import elections_visibles

from . import services
from .forms import AxeFormSet, DecisionForm, FicheCandidatureForm, MembreFormSet, NouvelleCandidatureForm, ProgrammeForm
from .models import Candidature

POSTES_SUGGERES = [
    "Président(e)", "Vice-président(e)", "Secrétaire général(e)", "Trésorier(ère)",
    "Responsable communication", "Responsable événements", "Responsable sport", "Responsable culture",
]


def _est_directeur_de(utilisateur, candidature):
    return candidature.directeur_id == utilisateur.pk


def _candidature_du_directeur(request, pk):
    candidature = get_object_or_404(Candidature.objects.select_related("election"), pk=pk)
    if not _est_directeur_de(request.user, candidature):
        raise PermissionDenied("Seul le Directeur de campagne de cette liste peut la modifier.")
    return candidature


def _enregistrer_dans_l_ordre(formset):
    """Enregistre un formset en numérotant les lignes dans l'ordre affiché (champ `ordre`)."""
    formset.save(commit=False)  # prépare deleted_objects et rattache les nouvelles lignes
    for objet in formset.deleted_objects:
        objet.delete()
    position = 0
    for f in formset.forms:
        if f in formset.deleted_forms or (f.instance.pk is None and not f.has_changed()):
            continue
        f.instance.ordre = position
        f.instance.save()
        position += 1


def _programme_visible(utilisateur, candidature, programme):
    if utilisateur.est_admin or _est_directeur_de(utilisateur, candidature):
        return True
    return candidature.est_validee and programme.est_valide


@login_required
def mes_listes(request):
    candidatures = (Candidature.objects.filter(directeur=request.user)
                    .select_related("election", "programme").order_by("-election__debut_vote"))
    if candidatures.count() == 1:
        return redirect(candidatures.first())
    return render(request, "campagnes/mes_listes.html", {"candidatures": candidatures})


@admin_requis
def nouvelle(request, election_pk):
    election = get_object_or_404(Election, pk=election_pk)
    if not election.en_preparation:
        messages.error(request, "Les listes ne peuvent plus être enregistrées une fois le vote ouvert.")
        return redirect("elections:gestion", pk=election.pk)
    form = NouvelleCandidatureForm(request.POST or None, election=election)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        candidature, directeur, mot_de_passe = services.creer_candidature(
            election, d["nom"], d["directeur_matricule"], d["directeur_nom"], d["directeur_prenom"],
            d["directeur_email"],
        )
        messages.success(request, f"La liste « {candidature.nom} » a été enregistrée.")
        if mot_de_passe:
            memoriser_identifiants(request, directeur, mot_de_passe, reverse("elections:gestion", args=[election.pk]))
            return redirect("comptes:identifiants_provisoires")
        messages.info(request, f"Le compte existant de {directeur} a été désigné Directeur de campagne.")
        return redirect("elections:gestion", pk=election.pk)
    return render(request, "campagnes/nouvelle.html", {"form": form, "election": election})


@login_required
def detail(request, pk):
    candidature = get_object_or_404(
        Candidature.objects.select_related("election", "directeur", "programme"), pk=pk
    )
    utilisateur = request.user
    gestionnaire = utilisateur.est_admin or _est_directeur_de(utilisateur, candidature)
    if not gestionnaire:
        election_accessible = elections_visibles(utilisateur).filter(pk=candidature.election_id).exists()
        if not (candidature.est_validee and election_accessible):
            raise Http404("Liste introuvable.")
    programme = services.programme_de(candidature)
    contexte = {
        "candidature": candidature,
        "election": candidature.election,
        "programme": programme,
        "programme_visible": _programme_visible(utilisateur, candidature, programme),
        "membres": candidature.membres.all(),
        "axes": programme.axes.all(),
        "est_directeur": _est_directeur_de(utilisateur, candidature),
        "gestionnaire": gestionnaire,
    }
    if utilisateur.est_admin and candidature.election.en_preparation:
        contexte["form_decision_candidature"] = DecisionForm(prefix="candidature")
        contexte["form_decision_programme"] = DecisionForm(prefix="programme", rejet_possible=False)
    return render(request, "campagnes/detail.html", contexte)


@login_required
def modifier_fiche(request, pk):
    candidature = _candidature_du_directeur(request, pk)
    if not candidature.modifiable:
        messages.error(request, "La fiche ne peut pas être modifiée dans son état actuel.")
        return redirect(candidature)
    form = FicheCandidatureForm(request.POST or None, request.FILES or None, instance=candidature)
    formset = MembreFormSet(request.POST or None, instance=candidature, prefix="membres")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            form.save()
            _enregistrer_dans_l_ordre(formset)
        messages.success(request, "La fiche de la liste a été enregistrée.")
        return redirect(candidature)
    return render(request, "campagnes/fiche_form.html", {
        "candidature": candidature, "form": form, "formset": formset, "postes": POSTES_SUGGERES,
    })


@login_required
def modifier_programme(request, pk):
    candidature = _candidature_du_directeur(request, pk)
    programme = services.programme_de(candidature)
    if not programme.modifiable:
        messages.error(request, "Le programme ne peut pas être modifié dans son état actuel.")
        return redirect(candidature)
    form = ProgrammeForm(request.POST or None, request.FILES or None, instance=programme)
    formset = AxeFormSet(request.POST or None, instance=programme, prefix="axes")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            form.save()
            _enregistrer_dans_l_ordre(formset)
        messages.success(request, "Le programme a été enregistré.")
        return redirect(candidature)
    return render(request, "campagnes/programme_form.html", {
        "candidature": candidature, "programme": programme, "form": form, "formset": formset,
    })


@login_required
@require_POST
def soumettre_fiche(request, pk):
    candidature = _candidature_du_directeur(request, pk)
    try:
        services.soumettre_candidature(candidature)
    except services.ActionImpossible as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "La fiche a été soumise à l'administration pour validation.")
    return redirect(candidature)


@login_required
@require_POST
def soumettre_programme(request, pk):
    candidature = _candidature_du_directeur(request, pk)
    try:
        services.soumettre_programme(services.programme_de(candidature))
    except services.ActionImpossible as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Le programme a été soumis à l'administration pour validation.")
    return redirect(candidature)


@admin_requis
@require_POST
def decision(request, pk, cible):
    candidature = get_object_or_404(Candidature.objects.select_related("election"), pk=pk)
    if cible == "candidature":
        objet, libelle = candidature, "la fiche"
        form = DecisionForm(request.POST, prefix="candidature")
    else:
        objet, libelle = services.programme_de(candidature), "le programme"
        form = DecisionForm(request.POST, prefix="programme", rejet_possible=False)
    if not form.is_valid():
        erreurs = " ".join(e for liste in form.errors.values() for e in liste)
        messages.error(request, f"Décision non enregistrée : {erreurs}")
        return redirect(candidature)
    try:
        services.decider(objet, form.cleaned_data["decision"], form.cleaned_data["commentaire"])
    except services.ActionImpossible as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Décision enregistrée pour {libelle} : {objet.get_statut_display().lower()}.")
    return redirect(candidature)


@login_required
def programme_pdf(request, pk):
    """Sert le PDF du programme, uniquement à ceux qui ont le droit de le voir."""
    candidature = get_object_or_404(Candidature.objects.select_related("programme", "election"), pk=pk)
    programme = services.programme_de(candidature)
    if not programme.document or not _programme_visible(request.user, candidature, programme):
        raise Http404("Document introuvable.")
    if not (request.user.est_admin or _est_directeur_de(request.user, candidature)):
        if not elections_visibles(request.user).filter(pk=candidature.election_id).exists():
            raise Http404("Document introuvable.")
    try:
        fichier = programme.document.open("rb")
    except FileNotFoundError:
        raise Http404("Document introuvable.")
    nom = f"programme-{slugify(candidature.nom) or candidature.pk}.pdf"
    return FileResponse(fichier, content_type="application/pdf", filename=nom)