from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .forms import ChangementMotDePasseForm, ConnexionForm, NouveauMotDePasseForm, ReinitialisationMotDePasseForm
from .models import Utilisateur
from .permissions import admin_requis
from .services import attribuer_mot_de_passe_provisoire

CLE_SESSION_IDENTIFIANTS = "identifiants_a_afficher"


class ConnexionView(auth_views.LoginView):
    template_name = "comptes/connexion.html"
    authentication_form = ConnexionForm
    redirect_authenticated_user = True


class ChangementMotDePasseView(auth_views.PasswordChangeView):
    template_name = "comptes/changer_mot_de_passe.html"
    form_class = ChangementMotDePasseForm
    success_url = reverse_lazy("accueil")

    def form_valid(self, form):
        reponse = super().form_valid(form)
        if form.user.mot_de_passe_provisoire:
            form.user.mot_de_passe_provisoire = False
            form.user.save(update_fields=["mot_de_passe_provisoire"])
        messages.success(self.request, "Votre mot de passe a été modifié.")
        return reponse


class DemandeReinitialisationView(auth_views.PasswordResetView):
    template_name = "comptes/reinitialisation_demande.html"
    email_template_name = "comptes/email_reinitialisation.txt"
    subject_template_name = "comptes/email_reinitialisation_sujet.txt"
    # Les e-mails sont rendus sans requête : on passe l'identité de l'école explicitement.
    extra_email_context = {"etablissement": settings.ETABLISSEMENT}
    form_class = ReinitialisationMotDePasseForm
    success_url = reverse_lazy("comptes:reinitialisation_envoyee")


class ReinitialisationEnvoyeeView(auth_views.PasswordResetDoneView):
    template_name = "comptes/reinitialisation_envoyee.html"


class ReinitialisationConfirmationView(auth_views.PasswordResetConfirmView):
    template_name = "comptes/reinitialisation_confirmation.html"
    form_class = NouveauMotDePasseForm
    success_url = reverse_lazy("comptes:reinitialisation_terminee")

    def form_valid(self, form):
        reponse = super().form_valid(form)
        if form.user.mot_de_passe_provisoire:
            form.user.mot_de_passe_provisoire = False
            form.user.save(update_fields=["mot_de_passe_provisoire"])
        return reponse


class ReinitialisationTermineeView(auth_views.PasswordResetCompleteView):
    template_name = "comptes/reinitialisation_terminee.html"


def memoriser_identifiants(request, utilisateur, mot_de_passe, retour):
    """Garde en session un mot de passe provisoire à afficher une seule fois."""
    request.session[CLE_SESSION_IDENTIFIANTS] = {
        "matricule": utilisateur.matricule,
        "nom": utilisateur.get_full_name(),
        "role": utilisateur.get_role_display(),
        "mot_de_passe": mot_de_passe,
        "retour": retour,
    }


@admin_requis
@never_cache
def identifiants_provisoires(request):
    """Affiche (une seule fois) les identifiants d'un compte qui vient d'être créé ou réinitialisé."""
    identifiants = request.session.pop(CLE_SESSION_IDENTIFIANTS, None)
    if not identifiants:
        messages.info(request, "Ces identifiants ont déjà été affichés.")
        return redirect("accueil")
    retour = identifiants.get("retour")
    if not url_has_allowed_host_and_scheme(retour, allowed_hosts={request.get_host()}):
        retour = None
    return render(request, "comptes/identifiants_provisoires.html", {"identifiants": identifiants, "retour": retour})


@admin_requis
@require_POST
def reinitialiser_mot_de_passe(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    if utilisateur.est_admin and not request.user.is_superuser:
        raise PermissionDenied("Seul un super-utilisateur peut réinitialiser le mot de passe d'un administrateur.")
    mot_de_passe = attribuer_mot_de_passe_provisoire(utilisateur)
    retour = request.POST.get("retour") or "/"
    memoriser_identifiants(request, utilisateur, mot_de_passe, retour)
    return redirect("comptes:identifiants_provisoires")
