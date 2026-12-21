"""Crée les données de démonstration (comptes, deux élections, listes, programmes, votes).

Usage : python manage.py peupler_demo [--electeurs 40] [--reinitialiser] [--si-absente] [--sans-fichiers]

--reinitialiser supprime d'abord la démonstration (bulletins, listes, inscriptions) et les comptes
DIR00x / ETU2026xxx qui ne servent plus ailleurs, puis recrée tout avec un calendrier à jour.
--si-absente ne fait rien si la démonstration n'est pas autorisée ici. Si elle existe déjà, il remet
seulement en état le compte ADMINDEMO et donne à tous les comptes de démonstration le mot de passe
DEMO_MOT_DE_PASSE du moment : c'est la forme utilisée par build.sh à chaque déploiement.

En développement, identifiants de démonstration (publics, jamais utilisés en ligne) :
  - administrateur : matricule ADMIN, mot de passe « Admin-Demo-2026 »
  - administration de démonstration : ADMINDEMO, même mot de passe (sans droits de super-utilisateur)
  - directeurs     : DIR001 à DIR003, mot de passe « Directeur-Demo-2026 »
  - étudiants      : ETU2026001…, mot de passe « Etudiant-Demo-2026 »
Sur le site en ligne, tous ces comptes reçoivent le mot de passe privé DEMO_MOT_DE_PASSE
(voir elections/demo.py).
"""
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from elections import demo


class Command(BaseCommand):
    help = "Crée des données de démonstration pour tester ou présenter BDE-Vote."

    def add_arguments(self, parser):
        parser.add_argument("--electeurs", type=int, default=40, help="Nombre d'étudiants à créer (défaut : 40).")
        parser.add_argument(
            "--reinitialiser", action="store_true",
            help="Supprime la démo existante (et ses votes) puis la recrée avec des dates à jour.",
        )
        parser.add_argument(
            "--si-absente", action="store_true",
            help="Ne fait rien si la démo existe déjà ou n'est pas autorisée (déploiement automatique).",
        )
        parser.add_argument(
            "--sans-fichiers", action="store_true",
            help="N'envoie ni les logos ni le programme PDF de démonstration.",
        )

    def handle(self, *args, **options):
        if options["si_absente"]:
            if not demo.demo_autorisee():
                self.stdout.write("Démonstration non chargée : DEMO_MOT_DE_PASSE n'est pas défini.")
                return
            if demo.demo_existe():
                try:
                    cree = demo.assurer_admin_demo()
                    alignes = demo.aligner_mots_de_passe_demo()
                except demo.DemoIndisponible as erreur:
                    raise CommandError(str(erreur)) from erreur
                self.stdout.write(
                    "Démonstration déjà présente."
                    + (" Compte ADMINDEMO créé." if cree else "")
                    + (f" Mot de passe de démonstration remis sur {alignes} compte(s)." if alignes else "")
                )
                return
        try:
            resume = demo.creer_demo(
                electeurs=options["electeurs"], reinitialiser=options["reinitialiser"],
                avec_fichiers=not options["sans_fichiers"],
            )
        except demo.DemoIndisponible as erreur:
            raise CommandError(str(erreur)) from erreur

        self.stdout.write(self.style.SUCCESS("Données de démonstration créées."))
        if resume["en_ligne"]:
            self.stdout.write(
                "  Comptes ADMINDEMO, DIR001 à DIR003 et ETU2026001… : mot de passe DEMO_MOT_DE_PASSE."
            )
            if resume["admin_cree"]:
                self.stdout.write("  Compte ADMIN créé, avec le même mot de passe.")
            else:
                self.stdout.write("  Compte ADMIN existant : il garde son mot de passe.")
        else:
            mdp = resume["mots_de_passe"]
            self.stdout.write(f"  Administrateur : ADMIN ou ADMINDEMO / {mdp['admin']}")
            self.stdout.write(f"  Directeurs     : DIR001 à DIR003 / {mdp['directeur']}")
            self.stdout.write(f"  Étudiants      : ETU2026001 à ETU2026{resume['nb_etudiants']:03d} / {mdp['etudiant']}")
        self.stdout.write(f"  Plage de vote : jusqu'au {timezone.localtime(resume['fin_vote']):%d/%m/%Y %H:%M}.")
        self.stdout.write("  Ouvrez le vote depuis l'espace administration pour tester le scrutin.")
        for avertissement in resume["avertissements"]:
            self.stdout.write(self.style.WARNING(f"  Attention : {avertissement}"))
