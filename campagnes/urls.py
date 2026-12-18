from django.urls import path

from . import views

app_name = "campagnes"

urlpatterns = [
    path("mes-listes/", views.mes_listes, name="mes_listes"),
    path("election/<int:election_pk>/nouvelle-liste/", views.nouvelle, name="nouvelle"),
    path("listes/<int:pk>/", views.detail, name="detail"),
    path("listes/<int:pk>/fiche/", views.modifier_fiche, name="modifier_fiche"),
    path("listes/<int:pk>/fiche/soumettre/", views.soumettre_fiche, name="soumettre_fiche"),
    path("listes/<int:pk>/programme/", views.modifier_programme, name="modifier_programme"),
    path("listes/<int:pk>/programme/soumettre/", views.soumettre_programme, name="soumettre_programme"),
    path("listes/<int:pk>/programme.pdf", views.programme_pdf, name="programme_pdf"),
    path("listes/<int:pk>/decision/<str:cible>/", views.decision, name="decision"),
]
