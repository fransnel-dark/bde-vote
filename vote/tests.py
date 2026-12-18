from collections import Counter
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.db import models
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bde_vote.fabriques import MDP_TEST, creer_election, creer_liste, creer_utilisateur, inscrire
from campagnes.models import StatutValidation
from elections.models import Election, InscriptionElectorale
from elections.services import cloturer_vote, publier_resultats

from .models import Bulletin
from .services import CHOIX_BLANC, VoteImpossible, enregistrer_vote


class SecretDuVoteTests(TestCase):
    def test_le_bulletin_ne_contient_aucun_lien_vers_l_electeur(self):
        for champ in Bulletin._meta.get_fields():
            if champ.is_relation:
                self.assertNotEqual(champ.related_model._meta.label, settings.AUTH_USER_MODEL, champ.name)
            # Aucune date : elle permettrait de rapprocher bulletins et émargements.
            self.assertNotIsInstance(champ, (models.DateTimeField, models.DateField), champ.name)

    def test_l_identifiant_du_bulletin_est_aleatoire(self):
        self.assertIsInstance(Bulletin._meta.pk, models.UUIDField)

    def test_l_emargement_ne_contient_pas_de_date_de_vote(self):
        noms = {c.name for c in InscriptionElectorale._meta.get_fields()}
        self.assertNotIn("date_vote", noms)
        self.assertNotIn("a_vote_le", noms)


class BrassageDeLUrneTests(TestCase):
    def setUp(self):
        self.election = creer_election(statut=Election.Statut.OUVERT)
        self.liste_a = creer_liste(self.election, "Liste A")
        self.liste_b = creer_liste(self.election, "Liste B")
        self.electeurs = [creer_utilisateur(f"ETU{i:03d}") for i in range(8)]
        inscrire(self.election, *self.electeurs)
        choix = [self.liste_a] * 3 + [self.liste_b] * 2 + [None]
        for electeur, candidature in zip(self.electeurs, choix):
            enregistrer_vote(electeur, self.election, candidature)

    def test_la_cloture_brasse_l_urne_sans_changer_les_voix(self):
        anciens_ids = set(Bulletin.objects.values_list("id", flat=True))
        avant = Counter(Bulletin.objects.values_list("candidature_id", flat=True))
        with self.captureOnCommitCallbacks(execute=True) as rappels:
            cloturer_vote(self.election)
        apres = Counter(Bulletin.objects.values_list("candidature_id", flat=True))
        self.assertEqual(apres, avant)
        self.assertEqual(apres, {self.liste_a.pk: 3, self.liste_b.pk: 2, None: 1})
        # Bulletins recréés : aucun ne garde l'identifiant qu'il avait pendant le vote.
        self.assertFalse(anciens_ids & set(Bulletin.objects.values_list("id", flat=True)))
        self.assertEqual(InscriptionElectorale.objects.filter(election=self.election, a_vote=True).count(), 6)
        self.assertEqual(len(rappels), 1)  # nettoyage des anciennes versions, après la validation
        with self.captureOnCommitCallbacks() as rappels:
            publier_resultats(self.election)
        self.assertEqual(len(rappels), 1)  # second nettoyage à la publication

    def test_un_vote_retenu_par_la_cloture_est_refuse(self):
        retardataire = self.electeurs[-1]
        # Le vote a passé la vérification, puis la clôture l'a fait attendre : quand il reprend,
        # l'élection est close.
        Election.objects.filter(pk=self.election.pk).update(statut=Election.Statut.CLOS)
        with mock.patch("vote.services.verifier_droit_de_vote"):
            with self.assertRaisesMessage(VoteImpossible, "vient d'être clôturé"):
                enregistrer_vote(retardataire, self.election, self.liste_a)
        self.assertEqual(Bulletin.objects.count(), 6)
        self.assertFalse(InscriptionElectorale.objects.get(electeur=retardataire).a_vote)


class RegleDeVoteTests(TestCase):
    def setUp(self):
        self.election = creer_election(statut=Election.Statut.OUVERT)
        self.liste_a = creer_liste(self.election, "Liste A")
        self.liste_b = creer_liste(self.election, "Liste B")
        self.etudiant = creer_utilisateur("ETU001")
        inscrire(self.election, self.etudiant)
        self.client.login(username="ETU001", password=MDP_TEST)

    def voter(self, choix):
        return self.client.post(reverse("vote:confirmer", args=[self.election.pk]), {"choix": choix})

    def test_vote_valide_enregistre_bulletin_et_emargement(self):
        reponse = self.voter(self.liste_a.pk)
        self.assertRedirects(reponse, reverse("vote:a_vote", args=[self.election.pk]))
        self.assertEqual(Bulletin.objects.filter(election=self.election, candidature=self.liste_a).count(), 1)
        self.assertTrue(InscriptionElectorale.objects.get(electeur=self.etudiant).a_vote)

    def test_vote_blanc(self):
        self.voter(CHOIX_BLANC)
        bulletin = Bulletin.objects.get()
        self.assertTrue(bulletin.est_blanc)

    def test_un_etudiant_ne_vote_qu_une_seule_fois(self):
        self.voter(self.liste_a.pk)
        self.voter(self.liste_b.pk)
        self.assertEqual(Bulletin.objects.count(), 1)
        self.assertEqual(Bulletin.objects.get().candidature, self.liste_a)

    def test_double_vote_refuse_par_le_service(self):
        enregistrer_vote(self.etudiant, self.election, None)
        with self.assertRaises(VoteImpossible):
            enregistrer_vote(self.etudiant, self.election, self.liste_a)
        self.assertEqual(Bulletin.objects.count(), 1)

    def test_etudiant_non_inscrit_ne_peut_pas_voter(self):
        intrus = creer_utilisateur("ETU999")
        with self.assertRaises(VoteImpossible):
            enregistrer_vote(intrus, self.election, self.liste_a)
        self.client.login(username="ETU999", password=MDP_TEST)
        self.assertEqual(self.voter(self.liste_a.pk).status_code, 404)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_vote_impossible_avant_la_plage_horaire(self):
        self.election.debut_vote = timezone.now() + timedelta(hours=2)
        self.election.fin_vote = timezone.now() + timedelta(hours=5)
        self.election.save()
        self.voter(self.liste_a.pk)
        self.assertEqual(Bulletin.objects.count(), 0)
        self.assertFalse(InscriptionElectorale.objects.get(electeur=self.etudiant).a_vote)

    def test_vote_impossible_apres_la_plage_horaire(self):
        self.election.debut_vote = timezone.now() - timedelta(hours=5)
        self.election.fin_vote = timezone.now() - timedelta(minutes=1)
        self.election.save()
        self.voter(self.liste_a.pk)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_vote_impossible_si_le_scrutin_n_est_pas_ouvert(self):
        for statut in (Election.Statut.PREPARATION, Election.Statut.CLOS, Election.Statut.PUBLIE):
            Election.objects.filter(pk=self.election.pk).update(statut=statut)
            self.voter(self.liste_a.pk)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_liste_non_validee_absente_du_bulletin(self):
        refusee = creer_liste(self.election, "Liste refusée", statut=StatutValidation.REJETE)
        reponse = self.client.get(reverse("vote:bulletin", args=[self.election.pk]))
        self.assertNotContains(reponse, "Liste refusée")
        self.voter(refusee.pk)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_liste_d_une_autre_election_refusee(self):
        autre = creer_election(titre="Autre", statut=Election.Statut.OUVERT)
        liste_autre = creer_liste(autre, "Liste ailleurs")
        self.voter(liste_autre.pk)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_choix_invalide_refuse(self):
        self.voter("n'importe quoi")
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_l_etape_de_confirmation_n_enregistre_rien(self):
        reponse = self.client.post(reverse("vote:bulletin", args=[self.election.pk]), {"choix": self.liste_b.pk})
        self.assertContains(reponse, "Confirmez votre vote")
        self.assertContains(reponse, "Liste B")
        self.assertEqual(Bulletin.objects.count(), 0)
        self.assertNotIn(str(self.liste_b.pk), reponse.wsgi_request.session.values())

    def test_page_a_vote_ne_revele_pas_le_choix(self):
        self.voter(self.liste_b.pk)
        reponse = self.client.get(reverse("vote:a_vote", args=[self.election.pk]))
        self.assertContains(reponse, "A voté")
        self.assertNotContains(reponse, "Liste B")
