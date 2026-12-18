"""Crée le compte administrateur à partir des variables d'environnement.

Utile chez un hébergeur sans console (Render gratuit) : la commande est lancée à chaque
déploiement par build.sh. Elle ne fait rien si le compte existe déjà, et ne modifie jamais
son mot de passe (changez-le depuis l'application).

    DJANGO_ADMIN_MATRICULE=ADMIN DJANGO_ADMIN_MOT_DE_PASSE=... python manage.py creer_admin
"""
import os

from django.core.management.base import BaseCommand

from comptes.models import Utilisateur, normaliser_matricule


class Command(BaseCommand):
    help = "Crée le compte administrateur défini par DJANGO_ADMIN_MATRICULE et DJANGO_ADMIN_MOT_DE_PASSE."

    def handle(self, *args, **options):
        matricule = normaliser_matricule(os.environ.get("DJANGO_ADMIN_MATRICULE", ""))
        mot_de_passe = os.environ.get("DJANGO_ADMIN_MOT_DE_PASSE", "")
        if not matricule or not mot_de_passe:
            self.stdout.write("DJANGO_ADMIN_MATRICULE ou DJANGO_ADMIN_MOT_DE_PASSE absent : aucun compte créé.")
            return
        if Utilisateur.objects.filter(matricule=matricule).exists():
            self.stdout.write(f"Le compte {matricule} existe déjà : rien à faire.")
            return
        Utilisateur.objects.create_superuser(
            matricule=matricule, password=mot_de_passe, last_name="Administration", first_name="BDE",
        )
        self.stdout.write(self.style.SUCCESS(f"Compte administrateur {matricule} créé."))
