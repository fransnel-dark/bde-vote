from django.test import TestCase
from django.urls import reverse

from bde_vote.fabriques import MDP_TEST, creer_election, creer_liste, creer_utilisateur, inscrire
from comptes.models import Utilisateur
from elections.models import Election
from elections.services import cloturer_vote, publier_resultats
from vote.services import enregistrer_vote

from .services import calculer_resultats


class CalculDesResultatsTests(TestCase):
    def setUp(self):
        self.election = creer_election(statut=Election.Statut.OUVERT)
        self.a = creer_liste(self.election, "Alpha")
        self.b = creer_liste(self.election, "Bravo")
        self.c = creer_liste(self.election, "Charlie")
        self.electeurs = [creer_utilisateur(f"E{i:02d}") for i in range(10)]
        inscrire(self.election, *self.electeurs)

    def voter(self, repartition):
        electeurs = iter(self.electeurs)
        for liste, nombre in repartition:
            for _ in range(nombre):
                enregistrer_vote(next(electeurs), self.election, liste)

    def test_comptage_et_pourcentages(self):
        self.voter([(self.a, 4), (self.b, 2), (None, 2)])
        r = calculer_resultats(self.election)
        self.assertEqual((r.inscrits, r.votants, r.bulletins, r.blancs, r.exprimes), (10, 8, 8, 2, 6))
        self.assertEqual(r.participation, 80.0)
        self.assertEqual([l.candidature for l in r.lignes], [self.a, self.b, self.c])
        self.assertEqual([l.voix for l in r.lignes], [4, 2, 0])
        self.assertEqual(r.lignes[0].pourcentage_exprimes, 66.67)
        self.assertEqual(r.gagnantes[0].candidature, self.a)
        self.assertFalse(r.egalite)
        self.assertTrue(r.coherent)

    def test_egalite_et_rangs(self):
        self.voter([(self.a, 3), (self.b, 3), (self.c, 1)])
        r = calculer_resultats(self.election)
        self.assertTrue(r.egalite)
        self.assertEqual([l.rang for l in r.lignes], [1, 1, 3])

    def test_aucun_suffrage(self):
        r = calculer_resultats(self.election)
        self.assertEqual(r.gagnantes, [])
        self.assertEqual(r.participation, 0.0)


class VisibiliteDesResultatsTests(TestCase):
    def setUp(self):
        self.election = creer_election(statut=Election.Statut.OUVERT)
        self.liste = creer_liste(self.election, "Alpha")
        self.admin = creer_utilisateur("ADMIN", role=Utilisateur.Role.ADMIN)
        self.etudiant = creer_utilisateur("ETU001")
        inscrire(self.election, self.etudiant)
        enregistrer_vote(self.etudiant, self.election, self.liste)
        self.url = reverse("resultats:resultats", args=[self.election.pk])
        self.exports = [reverse(n, args=[self.election.pk]) for n in
                        ("resultats:export_csv", "resultats:export_xlsx", "resultats:proces_verbal")]

    def test_aucun_resultat_avant_la_cloture_meme_pour_l_admin(self):
        self.client.login(username="ADMIN", password=MDP_TEST)
        self.assertEqual(self.client.get(self.url).status_code, 302)
        for url in self.exports:
            self.assertEqual(self.client.get(url).status_code, 302, url)

    def test_admin_voit_le_depouillement_apres_cloture(self):
        cloturer_vote(self.election)
        self.client.login(username="ADMIN", password=MDP_TEST)
        reponse = self.client.get(self.url)
        self.assertContains(reponse, "Alpha")
        self.assertContains(reponse, "Liste élue")
        csv = self.client.get(self.exports[0])
        self.assertEqual(csv.status_code, 200)
        self.assertIn("Alpha", csv.content.decode("utf-8-sig"))
        xlsx = self.client.get(self.exports[1])
        self.assertEqual(xlsx.status_code, 200)
        self.assertTrue(xlsx.content.startswith(b"PK"))
        self.assertEqual(self.client.get(self.exports[2]).status_code, 200)

    def test_etudiant_attend_la_publication(self):
        self.client.login(username="ETU001", password=MDP_TEST)
        cloturer_vote(self.election)
        self.assertEqual(self.client.get(self.url).status_code, 302)
        publier_resultats(self.election)
        self.assertContains(self.client.get(self.url), "Alpha")

    def test_etudiant_n_a_jamais_acces_aux_exports(self):
        cloturer_vote(self.election)
        publier_resultats(self.election)
        self.client.login(username="ETU001", password=MDP_TEST)
        for url in self.exports:
            self.assertEqual(self.client.get(url).status_code, 403, url)
