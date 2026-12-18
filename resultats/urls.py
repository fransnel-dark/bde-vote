from django.urls import path

from . import views

app_name = "resultats"

urlpatterns = [
    path("<int:election_pk>/", views.resultats, name="resultats"),
    path("<int:election_pk>/proces-verbal/", views.proces_verbal, name="proces_verbal"),
    path("<int:election_pk>/export.csv", views.export_csv, name="export_csv"),
    path("<int:election_pk>/export.xlsx", views.export_xlsx, name="export_xlsx"),
]
