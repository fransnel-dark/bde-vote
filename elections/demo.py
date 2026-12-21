"""Données de démonstration : comptes, deux élections, listes, programmes et votes.

Utilisé par la commande ``peupler_demo`` et par le bouton « Réinitialiser la démonstration » du
tableau de bord de l'administrateur.

- En développement (DEBUG), les comptes reçoivent les mots de passe publics ci-dessous.
- En ligne (DEBUG désactivé), la démonstration n'existe que si la variable d'environnement
  DEMO_MOT_DE_PASSE est définie : tous les comptes de démonstration reçoivent alors ce mot de
  passe privé. Les mots de passe publics ne sont jamais utilisés sur le site en ligne.
- Le compte ADMINDEMO (administrateur sans droits de super-utilisateur) reçoit le même mot de passe
  que les autres comptes de démonstration : l'équipe peut ainsi parcourir l'espace administration
  sans connaître le mot de passe du compte ADMIN, qui n'est jamais modifié.
- À chaque déploiement, une démonstration déjà présente n'est pas recréée, mais ses comptes
  reprennent le mot de passe DEMO_MOT_DE_PASSE du moment : le changer dans Render suffit.

Contenu :
  - « [Démo] Élection du Bureau des Étudiants » (année en cours) : en préparation, trois listes
    dont « Les Éclaireurs », encore à valider. Le vote peut être ouvert immédiatement.
  - « [Démo] Élection du BDE » de l'année précédente : terminée, résultats publiés, pour montrer
    les résultats, la participation par filière et le procès-verbal sans rejouer tout le scrutin.
"""
import random
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.files import File
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from campagnes.models import AxeProgramme, Candidature, MembreListe, Programme, StatutValidation
from comptes.models import Utilisateur
from vote.models import Bulletin

from .models import Election, InscriptionElectorale

PREFIXE = "[Démo]"
MATRICULE_ADMIN_DEMO = "ADMINDEMO"
# Matricules des comptes créés par la démonstration (et des directeurs ajoutés à ses listes).
MOTIF_COMPTES_DEMO = r"^(DIR\d{3}|ETU2026\d{3})$"
MDP_ADMIN = "Admin-Demo-2026"
MDP_DIRECTEUR = "Directeur-Demo-2026"
MDP_ETUDIANT = "Etudiant-Demo-2026"
LONGUEUR_MIN_EN_LIGNE = 10
DOSSIER_FICHIERS = Path(__file__).resolve().parent / "demo_fichiers"

FILIERES = ["Informatique", "Gestion", "Droit", "Génie civil", "Communication"]
PRENOMS = ["Awa", "Moussa", "Fatou", "Ibrahim", "Aïcha", "Koffi", "Mariam", "Yao", "Sarah", "Lucas",
           "Inès", "Omar", "Chloé", "Sékou", "Nadia", "Hugo", "Aminata", "Thomas", "Kadiatou", "Jules"]
NOMS = ["Diallo", "Traoré", "Koné", "Mensah", "Ouédraogo", "Martin", "Bernard", "Sow", "Camara", "Dubois",
        "Kouassi", "Ndiaye", "Petit", "Cissé", "Fofana", "Moreau", "Bamba", "Laurent", "Keïta", "Girard"]
POSTES = ["Président(e)", "Vice-président(e)", "Trésorier(ère)", "Secrétaire général(e)"]

# Élection en cours : la démonstration se joue en direct sur celle-ci.
LISTES = [
    {
        "nom": "Ensemble pour le Campus",
        "slogan": "Un campus vivant, solidaire et ouvert",
        "logo": "ensemble.png",
        "document": "programme-ensemble.pdf",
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
        "logo": "cap-avenir.png",
        "statut": StatutValidation.VALIDE,
        "programme": StatutValidation.VALIDE,
        "resume": "Un BDE tourné vers l'insertion professionnelle : forums entreprises, ateliers CV "
                  "et réseau d'anciens.",
        "axes": [
            ("Insertion", "Forum entreprises chaque semestre et ateliers CV / entretiens."),
            ("Réseau", "Annuaire des anciens et parrainage par des diplômés."),
            ("Projets", "Hackathon annuel ouvert à toutes les filières."),
        ],
    },
    {
        "nom": "Les Éclaireurs",
        "slogan": "Sport, culture et convivialité",
        "logo": "eclaireurs.png",
        "statut": StatutValidation.SOUMIS,
        "programme": StatutValidation.SOUMIS,
        "resume": "Développer les clubs sportifs et culturels, et rénover le foyer étudiant.",
        "axes": [
            ("Sport", "Tournois inter-filières et créneaux de salle de sport."),
            ("Culture", "Ciné-club mensuel et semaine des arts."),
        ],
    },
]

# Élection de l'année précédente : terminée, résultats publiés.
LISTES_PASSEES = [
    {
        "nom": "Cap Avenir",
        "slogan": "Préparer demain, dès aujourd'hui",
        "logo": "cap-avenir.png",
        "poids": 45,
        "resume": "Un BDE tourné vers l'insertion professionnelle.",
        "axes": [("Insertion", "Premier forum entreprises du campus."), ("Réseau", "Lancement de l'annuaire des anciens.")],
    },
    {
        "nom": "Horizon Campus",
        "slogan": "Un campus connecté et responsable",
        "logo": "horizon.png",
        "poids": 32,
        "resume": "Moderniser la vie du campus : Wi-Fi dans les espaces communs, tri des déchets, covoiturage.",
        "axes": [("Numérique", "Application de covoiturage entre étudiants."), ("Environnement", "Tri sélectif et gourdes offertes.")],
    },
    {
        "nom": "Unis pour Réussir",
        "slogan": "Personne ne reste en arrière",
        "logo": "unis.png",
        "poids": 17,
        "resume": "Soutien scolaire, aide aux étudiants en difficulté et permanence d'écoute.",
        "axes": [("Réussite", "Séances de révision avant les examens."), ("Solidarité", "Fonds d'aide aux étudiants.")],
    },
]
POIDS_BLANC = 6
PARTICIPATION_PAR_FILIERE = {"Informatique": 0.85, "Gestion": 0.75, "Droit": 0.6, "Génie civil": 0.7,
                             "Communication": 0.55}


class DemoIndisponible(Exception):
    """La démonstration ne peut pas être créée dans cet environnement."""


def mot_de_passe_en_ligne():
    return getattr(settings, "DEMO_MOT_DE_PASSE", "")


def demo_autorisee():
    """En développement toujours ; en ligne seulement avec un mot de passe de démonstration privé."""
    return settings.DEBUG or bool(mot_de_passe_en_ligne())


def mots_de_passe():
    commun = mot_de_passe_en_ligne()
    if commun:
        return {"admin": commun, "directeur": commun, "etudiant": commun}
    return {"admin": MDP_ADMIN, "directeur": MDP_DIRECTEUR, "etudiant": MDP_ETUDIANT}


def elections_demo():
    return Election.objects.filter(titre__startswith=PREFIXE)


def demo_existe():
    return elections_demo().exists()


def verifier_autorisation():
    """Lève DemoIndisponible si la démonstration ne peut pas être créée dans cet environnement."""
    if not demo_autorisee():
        raise DemoIndisponible(
            "Site en ligne : définissez la variable d'environnement DEMO_MOT_DE_PASSE pour créer la "
            "démonstration. Les mots de passe publics de développement ne sont jamais utilisés en ligne."
        )
    if not settings.DEBUG and len(mot_de_passe_en_ligne()) < LONGUEUR_MIN_EN_LIGNE:
        raise DemoIndisponible(
            f"DEMO_MOT_DE_PASSE doit contenir au moins {LONGUEUR_MIN_EN_LIGNE} caractères."
        )


def assurer_admin_demo():
    """Crée ou remet en état le compte ADMINDEMO. Renvoie True s'il vient d'être créé.

    C'est un administrateur de l'application sans droits de super-utilisateur : il montre tout
    l'espace administration avec le mot de passe de démonstration, sans partager celui du compte
    ADMIN, et il ne peut pas réinitialiser le mot de passe d'un autre administrateur.
    La réinitialisation de la démonstration ne le supprime jamais. Son mot de passe n'est réécrit
    que s'il a changé : sinon, la personne qui réinitialise la démo avec ce compte serait déconnectée.
    """
    verifier_autorisation()
    mot_de_passe = mots_de_passe()["admin"]
    compte, cree = Utilisateur.objects.get_or_create(
        matricule=MATRICULE_ADMIN_DEMO,
        defaults={"first_name": "Administration", "last_name": "Démonstration"},
    )
    if cree or not compte.check_password(mot_de_passe):
        compte.set_password(mot_de_passe)
    compte.role = Utilisateur.Role.ADMIN
    compte.is_active = True
    compte.is_staff = False
    compte.is_superuser = False
    compte.mot_de_passe_provisoire = False
    compte.save()
    return cree


def aligner_mots_de_passe_demo():
    """Donne aux directeurs et étudiants de la démonstration le mot de passe de démonstration actuel.

    Au déploiement, une démonstration déjà présente n'est pas recréée. Sans cette étape, un
    changement de DEMO_MOT_DE_PASSE dans Render n'atteindrait que le compte ADMINDEMO : les comptes
    DIR00x et ETU2026xxx garderaient l'ancien mot de passe et plus personne ne pourrait s'y connecter.

    Seuls les comptes rattachés à la démonstration (inscrits à une élection de démonstration ou
    directeurs d'une de ses listes) sont concernés ; un compte qui sert aussi dans une autre
    élection n'est jamais touché. Un compte déjà à jour n'est pas réécrit, pour ne déconnecter
    personne. Vérifier un mot de passe est lent, exprès : un hachage partagé par plusieurs comptes
    (les étudiants créés ensemble) n'est vérifié qu'une fois. Renvoie le nombre de comptes modifiés.
    """
    verifier_autorisation()
    mdp = mots_de_passe()
    elections = elections_demo()
    autres = Election.objects.exclude(pk__in=elections)
    comptes = (
        Utilisateur.objects.filter(matricule__regex=MOTIF_COMPTES_DEMO)
        .filter(Q(inscriptions__election__in=elections) | Q(candidatures_dirigees__election__in=elections))
        .exclude(inscriptions__election__in=autres)
        .exclude(candidatures_dirigees__election__in=autres)
        .exclude(role=Utilisateur.Role.ADMIN)
        .values_list("pk", "matricule", "password")
        .distinct()
    )
    a_jour = {}  # (rôle, hachage) -> le hachage correspond-il au mot de passe actuel ?
    a_corriger = {"directeur": [], "etudiant": []}
    for pk, matricule, hachage in comptes:
        role = "directeur" if matricule.startswith("DIR") else "etudiant"
        if (role, hachage) not in a_jour:
            a_jour[role, hachage] = check_password(mdp[role], hachage)
        if not a_jour[role, hachage]:
            a_corriger[role].append(pk)
    for role, ids in a_corriger.items():
        if ids:
            Utilisateur.objects.filter(pk__in=ids).update(
                password=make_password(mdp[role]), mot_de_passe_provisoire=False,
            )
    return sum(len(ids) for ids in a_corriger.values())


def supprimer_demo():
    """Supprime les élections de démonstration et les comptes DIR00x / ETU2026xxx devenus inutiles.

    Le compte ADMINDEMO est conservé : il peut être celui qui réinitialise la démonstration.
    """
    elections = elections_demo()
    for candidature in Candidature.objects.filter(election__in=elections).select_related("programme"):
        if candidature.logo:
            candidature.logo.delete(save=False)
        programme = getattr(candidature, "programme", None)
        if programme is not None and programme.document:
            programme.document.delete(save=False)
    Bulletin.objects.filter(election__in=elections).delete()  # protégés : à supprimer en premier
    nb_elections = elections.count()
    elections.delete()  # supprime aussi les listes, programmes et inscriptions
    comptes = Utilisateur.objects.filter(
        matricule__regex=MOTIF_COMPTES_DEMO,
        inscriptions__isnull=True, candidatures_dirigees__isnull=True,
    )
    nb_comptes = comptes.count()
    comptes.delete()
    return nb_elections, nb_comptes


def _joindre(champ, nom_fichier, avertissements):
    """Joint un fichier de demo_fichiers/ (logo, PDF). Un échec n'empêche pas la démonstration."""
    chemin = DOSSIER_FICHIERS / nom_fichier
    if not chemin.exists():
        return
    try:
        with chemin.open("rb") as fichier:
            champ.save(nom_fichier, File(fichier), save=True)
    except Exception as erreur:  # stockage S3 mal configuré, réseau… : on continue sans le fichier
        avertissements.append(f"{nom_fichier} non enregistré ({erreur.__class__.__name__}).")


def _creer_liste(election, donnees, directeur, statut, statut_programme, hasard, date, avec_fichiers,
                 avertissements):
    candidature = Candidature.objects.create(
        election=election, nom=donnees["nom"], slogan=donnees["slogan"], directeur=directeur,
        statut=statut, soumise_le=date,
        decision_le=date if statut == StatutValidation.VALIDE else None,
    )
    for ordre, poste in enumerate(POSTES):
        MembreListe.objects.create(
            candidature=candidature, prenom=hasard.choice(PRENOMS), nom=hasard.choice(NOMS),
            poste=poste, filiere=hasard.choice(FILIERES), ordre=ordre,
        )
    programme = Programme.objects.create(
        candidature=candidature, resume=donnees["resume"], statut=statut_programme, soumis_le=date,
        decision_le=date if statut_programme == StatutValidation.VALIDE else None,
    )
    for ordre, (titre, description) in enumerate(donnees["axes"]):
        AxeProgramme.objects.create(programme=programme, titre=titre, description=description, ordre=ordre)
    if avec_fichiers:
        _joindre(candidature.logo, donnees["logo"], avertissements)
        if donnees.get("document"):
            _joindre(programme.document, donnees["document"], avertissements)
    return candidature


@transaction.atomic
def creer_demo(electeurs=40, reinitialiser=False, avec_fichiers=True):
    """Crée la démonstration. Renvoie un résumé (comptes, plage de vote, avertissements)."""
    verifier_autorisation()
    if reinitialiser:
        supprimer_demo()
    elif demo_existe():
        raise DemoIndisponible("La démonstration existe déjà : réinitialisez-la pour la recréer.")

    mdp = mots_de_passe()
    # Un seul hachage par rôle : créer 40 comptes reste rapide, même sur un petit serveur.
    hache_etudiant = make_password(mdp["etudiant"])
    hache_directeur = make_password(mdp["directeur"])
    hasard = random.Random(2026)
    maintenant = timezone.now()
    avertissements = []

    # Un compte ADMIN existant (par exemple l'administrateur du site en ligne) garde son mot de passe.
    admin = Utilisateur.objects.filter(matricule="ADMIN").first()
    admin_cree = admin is None
    if admin_cree:
        admin = Utilisateur.objects.create_superuser(
            matricule="ADMIN", password=mdp["admin"], last_name="Administration", first_name="BDE",
        )
    assurer_admin_demo()

    etudiants = Utilisateur.objects.bulk_create([
        Utilisateur(
            matricule=f"ETU2026{i:03d}", password=hache_etudiant,
            first_name=hasard.choice(PRENOMS), last_name=hasard.choice(NOMS),
            filiere=FILIERES[i % len(FILIERES)], role=Utilisateur.Role.ETUDIANT,
        )
        for i in range(1, electeurs + 1)
    ])
    directeurs = [
        Utilisateur.objects.create(
            matricule=f"DIR{numero:03d}", password=hache_directeur,
            first_name=hasard.choice(PRENOMS), last_name=hasard.choice(NOMS),
            filiere=FILIERES[numero % len(FILIERES)], role=Utilisateur.Role.DIRECTEUR,
        )
        for numero in range(1, len(LISTES) + 1)
    ]
    electeurs_inscrits = etudiants + directeurs  # un directeur est aussi électeur

    # --- Élection de l'année précédente, terminée et publiée --------------------------------
    annee = maintenant.year if maintenant.month >= 9 else maintenant.year - 1
    vote_passe = maintenant - timedelta(days=365)
    passee = Election.objects.create(
        titre=f"{PREFIXE} Élection du BDE {annee - 1}-{annee}",
        annee_universitaire=f"{annee - 1}-{annee}",
        description="Scrutin de l'année précédente, terminé : résultats, participation et procès-verbal.",
        debut_campagne=vote_passe - timedelta(days=14), fin_campagne=vote_passe - timedelta(hours=1),
        debut_vote=vote_passe, fin_vote=vote_passe + timedelta(days=2),
        statut=Election.Statut.PUBLIE, cree_par=admin,
        ouvert_le=vote_passe, clos_le=vote_passe + timedelta(days=2),
        publie_le=vote_passe + timedelta(days=2, hours=2),
    )
    listes_passees = [
        _creer_liste(passee, donnees, directeurs[i], StatutValidation.VALIDE, StatutValidation.VALIDE,
                     hasard, vote_passe - timedelta(days=7), avec_fichiers, avertissements)
        for i, donnees in enumerate(LISTES_PASSEES)
    ]
    InscriptionElectorale.objects.bulk_create([
        InscriptionElectorale(
            election=passee, electeur=e,
            a_vote=hasard.random() < PARTICIPATION_PAR_FILIERE.get(e.filiere, 0.6),
        )
        for e in electeurs_inscrits
    ])
    nb_votants = passee.inscriptions.filter(a_vote=True).count()
    choix = listes_passees + [None]
    poids = [d["poids"] for d in LISTES_PASSEES] + [POIDS_BLANC]
    Bulletin.objects.bulk_create([
        Bulletin(election=passee, candidature=hasard.choices(choix, weights=poids)[0])
        for _ in range(nb_votants)
    ])

    # --- Élection de l'année en cours : la démonstration en direct --------------------------
    election = Election.objects.create(
        titre=f"{PREFIXE} Élection du Bureau des Étudiants",
        annee_universitaire=f"{annee}-{annee + 1}",
        description="Élection de démonstration : le vote peut être ouvert immédiatement depuis "
                    "l'espace administration.",
        debut_campagne=maintenant - timedelta(days=10),
        fin_campagne=maintenant - timedelta(hours=1),
        debut_vote=maintenant - timedelta(hours=1),
        fin_vote=maintenant + timedelta(days=7),
        cree_par=admin,
    )
    for i, donnees in enumerate(LISTES):
        _creer_liste(election, donnees, directeurs[i], donnees["statut"], donnees["programme"], hasard,
                     maintenant, avec_fichiers, avertissements)
    InscriptionElectorale.objects.bulk_create(
        [InscriptionElectorale(election=election, electeur=e) for e in electeurs_inscrits]
    )

    return {
        "en_ligne": bool(mot_de_passe_en_ligne()),
        "admin_cree": admin_cree,
        "mots_de_passe": mdp,
        "nb_etudiants": electeurs,
        "fin_vote": election.fin_vote,
        "avertissements": avertissements,
    }
