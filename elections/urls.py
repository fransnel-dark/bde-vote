from django.urls import path

from . import views

app_name = "elections"

urlpatterns = [
    path("", views.liste, name="liste"),
    path("nouvelle/", views.creer, name="creer"),
    path("demo/reinitialiser/", views.reinitialiser_demo, name="reinitialiser_demo"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/gestion/", views.gestion, name="gestion"),
    path("<int:pk>/modifier/", views.modifier, name="modifier"),
    path("<int:pk>/supprimer/", views.supprimer, name="supprimer"),
    path("<int:pk>/electeurs/", views.electeurs, name="electeurs"),
    path("<int:pk>/electeurs/importer/", views.importer_electeurs, name="importer_electeurs"),
    path("<int:pk>/electeurs/identifiants.csv", views.telecharger_identifiants, name="telecharger_identifiants"),
    path("<int:pk>/electeurs/<int:inscription_pk>/retirer/", views.retirer_electeur, name="retirer_electeur"),
    path("<int:pk>/ouvrir/", views.ouvrir_vote, name="ouvrir_vote"),
    path("<int:pk>/cloturer/", views.cloturer_vote, name="cloturer_vote"),
    path("<int:pk>/publier/", views.publier_resultats, name="publier_resultats"),
    path("<int:pk>/participation/", views.participation, name="participation"),
]
