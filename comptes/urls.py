from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "comptes"

urlpatterns = [
    path("connexion/", views.ConnexionView.as_view(), name="connexion"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="deconnexion"),
    path("mot-de-passe/", views.ChangementMotDePasseView.as_view(), name="changer_mot_de_passe"),
    path("mot-de-passe/oublie/", views.DemandeReinitialisationView.as_view(), name="reinitialisation"),
    path("mot-de-passe/oublie/envoye/", views.ReinitialisationEnvoyeeView.as_view(), name="reinitialisation_envoyee"),
    path(
        "mot-de-passe/reinitialiser/<uidb64>/<token>/",
        views.ReinitialisationConfirmationView.as_view(),
        name="reinitialisation_confirmation",
    ),
    path(
        "mot-de-passe/reinitialiser/termine/",
        views.ReinitialisationTermineeView.as_view(),
        name="reinitialisation_terminee",
    ),
    path("identifiants/", views.identifiants_provisoires, name="identifiants_provisoires"),
    path("<int:pk>/reinitialiser/", views.reinitialiser_mot_de_passe, name="reinitialiser_mot_de_passe"),
]
