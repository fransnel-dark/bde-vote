from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class ChangementMotDePasseObligatoireMiddleware:
    """Oblige un utilisateur dont le mot de passe est provisoire à le changer avant tout."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        utilisateur = getattr(request, "user", None)
        if utilisateur and utilisateur.is_authenticated and utilisateur.mot_de_passe_provisoire:
            autorisees = {
                reverse("comptes:changer_mot_de_passe"),
                reverse("comptes:deconnexion"),
            }
            chemin = request.path
            if chemin not in autorisees and not chemin.startswith(f"/{settings.STATIC_URL.lstrip('/')}"):
                return redirect("comptes:changer_mot_de_passe")
        return self.get_response(request)
