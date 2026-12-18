from django.contrib import admin

from .models import AxeProgramme, Candidature, MembreListe, Programme


class MembreInline(admin.TabularInline):
    model = MembreListe
    extra = 0


class AxeInline(admin.StackedInline):
    model = AxeProgramme
    extra = 0


@admin.register(Candidature)
class CandidatureAdmin(admin.ModelAdmin):
    list_display = ["nom", "election", "directeur", "statut"]
    list_filter = ["election", "statut"]
    search_fields = ["nom", "directeur__matricule", "directeur__last_name"]
    autocomplete_fields = ["directeur"]
    inlines = [MembreInline]


@admin.register(Programme)
class ProgrammeAdmin(admin.ModelAdmin):
    list_display = ["candidature", "statut", "modifie_le"]
    list_filter = ["statut", "candidature__election"]
    inlines = [AxeInline]
