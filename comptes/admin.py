from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    ordering = ["last_name", "first_name"]
    list_display = ["matricule", "last_name", "first_name", "email", "filiere", "role", "is_active"]
    list_filter = ["role", "filiere", "is_active", "is_staff"]
    search_fields = ["matricule", "last_name", "first_name", "email"]
    fieldsets = (
        (None, {"fields": ("matricule", "password", "mot_de_passe_provisoire")}),
        ("Identité", {"fields": ("last_name", "first_name", "email", "filiere", "role")}),
        ("Droits", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("matricule", "last_name", "first_name", "email", "role", "password1", "password2"),
        }),
    )
