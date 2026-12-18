"""Crée un jeu de données de démonstration (comptes, élection, listes, programmes).

Usage : python manage.py peupler_demo [--electeurs 40] [--reinitialiser]

--reinitialiser supprime d'abord l'élection de démonstration (bulletins, listes, inscriptions)
et les comptes DIR00x / ETU2026xxx qui ne servent plus ailleurs, puis recrée tout avec un
calendrier à jour. Utile quand la plage de vote de la démo est dépassée.

Identifiants créés (démonstration uniquement, à ne jamais utiliser en production) :
  - administrateur : matricule ADMIN, mot de passe « Admin-Demo-2026 »
  - directeurs     : DIR001 à DIR003, mot de passe « Directeur-Demo-2026 »
  - étudiants      : ETU2026001…, mot de passe « Etudiant-Demo-2026 »
"""
import random
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from campagnes.models import AxeProgramme, Candidature, MembreListe, Programme, StatutValidation
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from vote.models import Bulletin

MDP_ADMIN = "Admin-Demo-2026"
MDP_DIRECTEUR = "Directeur-Demo-2026"
MDP_ETUDIANT = "Etudiant-Demo-2026"

FILIERES = ["Informatique", "Gestion", "Droit", "Génie civil", "Communication"]
PRENOMS = ["Awa", "Moussa", "Fatou", "Ibrahim", "Aïcha", "Koffi", "Mariam", "Yao", "Sarah", "Lucas",
           "Inès", "Omar", "Chloé", "Sékou", "Nadia", "Hugo", "Aminata", "Thomas", "Kadiatou", "Jules"]
NOMS = ["Diallo", "Traoré", "Koné", "Mensah", "Ouédraogo", "Martin", "Bernard", "Sow", "Camara", "Dubois",
        "Kouassi", "Ndiaye", "Petit", "Cissé", "Fofana", "Moreau", "Bamba", "Laurent", "Keïta", "Girard"]

LISTES = [
    {
        "nom": "Ensemble pour le Campus",
        "slogan": "Un campus vivant, solidaire et ouvert",
        "statut": StatutValidation.VALIDE,
        "programme": StatutValidation.VALIDE,
        "resume": "Nous voulons un BDE présent au quotidien : plus d'événements, des partenariats utiles "
                  "et une écoute réelle de tous les étudiants, quelle que soit leur filière.",
        "axes": [
            ("Vie étudiante", "Une soirée d'intégration par filière et un week-end inter-promotions."),
            ("Entraide", "Tutorat entre promotions et banque de cours partagée."),
            ("Partenariats", "Réductions négociées avec les commerces et transports du quartier."),
        ],
    },
    {
        "nom": "Cap Avenir",
        "slogan": "Préparer demain, dès aujourd'hui",
        "statut": StatutValidation.VALIDE,
        "programme": StatutValidation.VALIDE,
        "resume": "Un BDE tourné vers l'insertion professionnelle : forums entreprises, ateliers CV "
                  "et réseau d'anciens.",
        "axes": [
            ("Insertion", "Forum entreprises chaque semestre et ateliers CV / entretiens."),
            ("Réseau", "Annuaire des anciens et parrainage par des diplômés."),
        ],
    },
    {
        "nom": "Les Éclaireurs",
        "slogan": "Sport, culture et convivialité",
        "statut": StatutValidation.SOUMIS,
        "programme": StatutValidation.SOUMIS,
        "resume": "Développer les clubs sportifs et culturels, et rénover le foyer étudiant.",
        "axes": [
            ("Sport", "Tournois inter-filières et créneaux de salle de sport."),
            ("Culture", "Ciné-club mensuel et semaine des arts."),
        ],
    },
]


class Command(BaseCommand):
    help = "Crée des données de démonstration pour tester BDE-Vote."

    def add_arguments(self, parser):
        parser.add_argument("--electeurs", type=int, default=40, help="Nombre d'étudiants à créer (défaut : 40).")
        parser.add_argument(
            "--reinitialiser", action="store_true",
            help="Supprime la démo existante (et ses votes) puis la recrée avec des dates à jour.",
        )
        parser.add_argument(
            "--autoriser-production", action="store_true",
            help="Autorise la commande quand DEBUG est désactivé (site en ligne). Les mots de passe "
                 "de démonstration sont publics : changez-les ou supprimez la démo après usage.",
        )

    def supprimer_demo(self):
        elections = Election.objects.filter(titre__startswith="[Démo]")
        for candidature in Candidature.objects.filter(election__in=elections).select_related("programme"):
            if candidature.logo:
                candidature.logo.delete(save=False)
            programme = getattr(candidature, "programme", None)
            if programme is not None and programme.document:
                programme.document.delete(save=False)
        Bulletin.objects.filter(election__in=elections).delete()  # protégés : à supprimer en premier
        nb_elections = elections.count()
        elections.delete()  # supprime aussi les listes, programmes et inscriptions
        # Comptes de démo devenus orphelins (jamais ceux qui servent dans une autre élection)
        comptes = Utilisateur.objects.filter(
            matricule__regex=r"^(DIR\d{3}|ETU2026\d{3})$",
            inscriptions__isnull=True, candidatures_dirigees__isnull=True,
        )
        nb_comptes = comptes.count()
        comptes.delete()
        self.stdout.write(f"Démo précédente supprimée : {nb_elections} élection(s), {nb_comptes} compte(s).")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options["autoriser_production"]:
            raise CommandError(
                "Site en production (DEBUG désactivé) : les comptes de démonstration ont des mots de passe "
                "publics. Ajoutez --autoriser-production si vous voulez vraiment les créer ici."
            )
        if options["reinitialiser"]:
            self.supprimer_demo()
        elif Election.objects.filter(titre__startswith="[Démo]").exists():
            raise CommandError(
                "Les données de démonstration existent déjà. "
                "Relancez avec --reinitialiser pour les recréer avec des dates à jour."
            )
        hasard = random.Random(2026)
        maintenant = timezone.now()

        admin, cree = Utilisateur.objects.get_or_create(
            matricule="ADMIN",
            defaults={"last_name": "Administration", "first_name": "BDE", "role": Utilisateur.Role.ADMIN,
                      "is_staff": True, "is_superuser": True},
        )
        if cree:
            admin.set_password(MDP_ADMIN)
            admin.save()

        election = Election.objects.create(
            titre="[Démo] Élection du Bureau des Étudiants",
            annee_universitaire="2026-2027",
            description="Élection de démonstration : le vote est ouvrable immédiatement depuis l'espace administration.",
            debut_campagne=maintenant - timedelta(days=10),
            fin_campagne=maintenant - timedelta(hours=1),
            debut_vote=maintenant - timedelta(hours=1),
            fin_vote=maintenant + timedelta(days=7),
            cree_par=admin,
        )

        etudiants = []
        for i in range(1, options["electeurs"] + 1):
            etudiant = Utilisateur.objects.create_user(
                matricule=f"ETU2026{i:03d}", password=MDP_ETUDIANT,
                first_name=hasard.choice(PRENOMS), last_name=hasard.choice(NOMS),
                filiere=FILIERES[i % len(FILIERES)], role=Utilisateur.Role.ETUDIANT,
            )
            etudiants.append(etudiant)

        for numero, donnees in enumerate(LISTES, start=1):
            directeur = Utilisateur.objects.create_user(
                matricule=f"DIR{numero:03d}", password=MDP_DIRECTEUR,
                first_name=hasard.choice(PRENOMS), last_name=hasard.choice(NOMS),
                filiere=FILIERES[numero % len(FILIERES)], role=Utilisateur.Role.DIRECTEUR,
            )
            etudiants.append(directeur)  # un directeur est aussi électeur
            candidature = Candidature.objects.create(
                election=election, nom=donnees["nom"], slogan=donnees["slogan"], directeur=directeur,
                statut=donnees["statut"], soumise_le=maintenant,
                decision_le=maintenant if donnees["statut"] == StatutValidation.VALIDE else None,
            )
            for ordre, poste in enumerate(["Président(e)", "Trésorier(ère)", "Secrétaire général(e)"]):
                MembreListe.objects.create(
                    candidature=candidature, prenom=hasard.choice(PRENOMS), nom=hasard.choice(NOMS),
                    poste=poste, filiere=hasard.choice(FILIERES), ordre=ordre,
                )
            programme = Programme.objects.create(
                candidature=candidature, resume=donnees["resume"], statut=donnees["programme"], soumis_le=maintenant,
            )
            for ordre, (titre, description) in enumerate(donnees["axes"]):
                AxeProgramme.objects.create(programme=programme, titre=titre, description=description, ordre=ordre)

        InscriptionElectorale.objects.bulk_create(
            [InscriptionElectorale(election=election, electeur=e) for e in etudiants]
        )

        self.stdout.write(self.style.SUCCESS("Données de démonstration créées."))
        self.stdout.write(f"  Administrateur : ADMIN / {MDP_ADMIN}")
        self.stdout.write(f"  Directeurs     : DIR001 à DIR003 / {MDP_DIRECTEUR}")
        self.stdout.write(f"  Étudiants      : ETU2026001 à ETU2026{options['electeurs']:03d} / {MDP_ETUDIANT}")
        self.stdout.write(f"  Plage de vote : jusqu'au {timezone.localtime(election.fin_vote):%d/%m/%Y %H:%M}.")
        self.stdout.write("  Ouvrez le vote depuis l'espace administration pour tester le scrutin.")
