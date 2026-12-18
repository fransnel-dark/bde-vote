"""Fabriques d'objets pour les tests."""
from datetime import timedelta

from django.utils import timezone

from campagnes.models import AxeProgramme, Candidature, MembreListe, Programme, StatutValidation
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale

MDP_TEST = "Mdp-Test-2026"


def creer_utilisateur(matricule, role=Utilisateur.Role.ETUDIANT, **champs):
    champs.setdefault("last_name", matricule.title())
    champs.setdefault("first_name", "Test")
    if role == Utilisateur.Role.ADMIN:
        return Utilisateur.objects.create_superuser(matricule=matricule, password=MDP_TEST, **champs)
    return Utilisateur.objects.create_user(matricule=matricule, password=MDP_TEST, role=role, **champs)


def creer_election(statut=Election.Statut.PREPARATION, debut_vote=None, fin_vote=None, **champs):
    maintenant = timezone.now()
    debut_vote = debut_vote or maintenant - timedelta(hours=1)
    fin_vote = fin_vote or maintenant + timedelta(days=1)
    return Election.objects.create(
        titre=champs.pop("titre", "Élection test"),
        annee_universitaire="2026-2027",
        debut_campagne=debut_vote - timedelta(days=7),
        fin_campagne=debut_vote,
        debut_vote=debut_vote,
        fin_vote=fin_vote,
        statut=statut,
        **champs,
    )


def creer_liste(election, nom, directeur=None, statut=StatutValidation.VALIDE,
                statut_programme=StatutValidation.VALIDE):
    directeur = directeur or creer_utilisateur(f"DIR-{nom[:10]}", role=Utilisateur.Role.DIRECTEUR)
    candidature = Candidature.objects.create(
        election=election, nom=nom, slogan=f"Slogan {nom}", directeur=directeur, statut=statut,
    )
    MembreListe.objects.create(candidature=candidature, prenom="Awa", nom="Diallo", poste="Présidente")
    programme = Programme.objects.create(
        candidature=candidature, resume=f"Résumé secret de {nom}", statut=statut_programme,
    )
    AxeProgramme.objects.create(programme=programme, titre=f"Axe de {nom}")
    return candidature


def inscrire(election, *utilisateurs):
    return [InscriptionElectorale.objects.create(election=election, electeur=u) for u in utilisateurs]
