from django.contrib import admin

from .models import Election, InscriptionElectorale


@admin.register(Election)
class ElectionAdmin(admin.ModelAdmin):
    list_display = ["titre", "annee_universitaire", "statut", "debut_vote", "fin_vote"]
    list_filter = ["statut", "annee_universitaire"]
    search_fields = ["titre"]
    readonly_fields = ["cree_par", "cree_le", "ouvert_le", "clos_le", "publie_le"]


@admin.register(InscriptionElectorale)
class InscriptionElectoraleAdmin(admin.ModelAdmin):
    list_display = ["electeur", "election", "a_vote"]
    list_filter = ["election", "a_vote"]
    search_fields = ["electeur__matricule", "electeur__last_name", "electeur__first_name"]
    autocomplete_fields = ["electeur"]
    # L'émargement ne se modifie jamais à la main : il est posé uniquement par le vote.
    readonly_fields = ["a_vote", "inscrit_le"]
