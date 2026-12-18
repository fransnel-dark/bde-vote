from django.urls import path

from . import views

app_name = "vote"

urlpatterns = [
    path("<int:election_pk>/", views.bulletin, name="bulletin"),
    path("<int:election_pk>/confirmer/", views.confirmer, name="confirmer"),
    path("<int:election_pk>/a-vote/", views.a_vote, name="a_vote"),
]
