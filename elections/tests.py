from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from bde_vote.fabriques import MDP_TEST, creer_election, creer_liste, creer_utilisateur, inscrire
from campagnes.models import StatutValidation
from comptes.models import Utilisateur

from . import services
from .forms import ElectionForm
from .models import Election


class CalendrierTests(TestCase):
    def donnees(self, **modifs):
        base = timezone.localtime().replace(second=0, microsecond=0)
        dates = {
            "debut_campagne": base, "fin_campagne": base + timedelta(days=5),
            "debut_vote": base + timedelta(days=6), "fin_vote": base + timedelta(days=6, hours=8),
        }
        dates.update(modifs)
        return {"titre": "Élection", "annee_universitaire": "2026-2027",
                **{k: v.strftime("%Y-%m-%dT%H:%M") for k, v in dates.items()}}

    def test_calendrier_coherent(self):
        self.assertTrue(ElectionForm(self.donnees()).is_valid())

    def test_le_vote_ne_commence_pas_avant_la_fin_de_campagne(self):
        base = timezone.localtime()
        form = ElectionForm(self.donnees(debut_vote=base + timedelta(days=2)))
        self.assertIn("debut_vote", form.errors)

    def test_fermeture_apres_ouverture(self):
        base = timezone.localtime()
        form = ElectionForm(self.donnees(fin_vote=base + timedelta(days=5, hours=1)))
        self.assertIn("fin_vote", form.errors)

    def test_annee_universitaire(self):
        donnees = self.donnees()
        donnees["annee_universitaire"] = "2026-2028"
        self.assertIn("annee_universitaire", ElectionForm(donnees).errors)


class CycleDeVieTests(TestCase):
    def setUp(self):
        self.election = creer_election()
        self.admin = creer_utilisateur("ADMIN", role=Utilisateur.Role.ADMIN)
        self.client.login(username="ADMIN", password=MDP_TEST)

    def test_ouverture_impossible_sans_electeurs_ni_liste_validee(self):
        creer_liste(self.election, "En attente", statut=StatutValidation.SOUMIS)
        bloquants, avertissements = services.controles_ouverture(self.election)
        self.assertEqual(len(bloquants), 2)
        self.assertTrue(avertissements)
        self.client.post(reverse("elections:ouvrir_vote", args=[self.election.pk]))
        self.election.refresh_from_db()
        self.assertEqual(self.election.statut, Election.Statut.PREPARATION)

    def test_cycle_complet(self):
        creer_liste(self.election, "Alpha")
        inscrire(self.election, creer_utilisateur("ETU001"))
        for nom_url, statut in [("elections:ouvrir_vote", Election.Statut.OUVERT),
                                ("elections:cloturer_vote", Election.Statut.CLOS),
                                ("elections:publier_resultats", Election.Statut.PUBLIE)]:
            self.client.post(reverse(nom_url, args=[self.election.pk]))
            self.election.refresh_from_db()
            self.assertEqual(self.election.statut, statut)

    def test_publication_impossible_avant_cloture(self):
        with self.assertRaises(services.TransitionImpossible):
            services.publier_resultats(self.election)

    def test_liste_electorale_figee_apres_ouverture(self):
        Election.objects.filter(pk=self.election.pk).update(statut=Election.Statut.OUVERT)
        self.election.refresh_from_db()
        with self.assertRaises(services.TransitionImpossible):
            services.inscrire_electeurs(self.election, [creer_utilisateur("ETU002")])

    def test_etudiant_n_accede_pas_a_l_administration(self):
        creer_utilisateur("ETU003")
        self.client.login(username="ETU003", password=MDP_TEST)
        for url in [reverse("elections:creer"), reverse("elections:gestion", args=[self.election.pk]),
                    reverse("elections:electeurs", args=[self.election.pk])]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.post(reverse("elections:ouvrir_vote", args=[self.election.pk])).status_code, 403)


class PagesTests(TestCase):
    """Toutes les pages principales s'affichent sans erreur, pour chaque rôle."""

    def setUp(self):
        self.election = creer_election()
        self.directeur = creer_utilisateur("DIR001", role=Utilisateur.Role.DIRECTEUR)
        self.liste = creer_liste(self.election, "Alpha", directeur=self.directeur)
        self.etudiant = creer_utilisateur("ETU001", filiere="Informatique")
        inscrire(self.election, self.etudiant, self.directeur)
        creer_utilisateur("ADMIN", role=Utilisateur.Role.ADMIN)

    def verifier(self, matricule, urls):
        self.client.login(username=matricule, password=MDP_TEST)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_pages_admin(self):
        pk = self.election.pk
        self.verifier("ADMIN", [
            reverse("accueil"), reverse("elections:creer"), reverse("elections:gestion", args=[pk]),
            reverse("elections:modifier", args=[pk]), reverse("elections:electeurs", args=[pk]),
            reverse("elections:electeurs", args=[pk]) + "?q=etu&a_vote=non",
            reverse("elections:importer_electeurs", args=[pk]), reverse("elections:participation", args=[pk]),
            reverse("campagnes:nouvelle", args=[pk]), reverse("campagnes:detail", args=[self.liste.pk]),
        ])

    def test_pages_directeur(self):
        self.verifier("DIR001", [
            reverse("accueil"), reverse("elections:liste"), reverse("elections:detail", args=[self.election.pk]),
            reverse("campagnes:detail", args=[self.liste.pk]),
        ])

    def test_formulaires_du_directeur(self):
        self.liste.statut = StatutValidation.BROUILLON
        self.liste.save()
        self.liste.programme.statut = StatutValidation.A_CORRIGER
        self.liste.programme.save()
        self.verifier("DIR001", [
            reverse("campagnes:modifier_fiche", args=[self.liste.pk]),
            reverse("campagnes:modifier_programme", args=[self.liste.pk]),
        ])
        reponse = self.client.get(reverse("campagnes:modifier_fiche", args=[self.liste.pk]))
        self.assertContains(reponse, "membres-__prefix__-prenom")  # modèle de ligne pour l'ajout dynamique

    def test_pages_etudiant(self):
        Election.objects.filter(pk=self.election.pk).update(statut=Election.Statut.OUVERT)
        self.verifier("ETU001", [
            reverse("accueil"), reverse("elections:liste"), reverse("elections:detail", args=[self.election.pk]),
            reverse("campagnes:detail", args=[self.liste.pk]), reverse("vote:bulletin", args=[self.election.pk]),
            reverse("comptes:changer_mot_de_passe"),
        ])

    def test_election_invisible_pour_un_etudiant_non_inscrit(self):
        creer_utilisateur("ETU999")
        self.client.login(username="ETU999", password=MDP_TEST)
        self.assertEqual(self.client.get(reverse("elections:detail", args=[self.election.pk])).status_code, 404)


@override_settings(DEBUG=True)
class DemoTests(TestCase):
    """La commande peupler_demo doit pouvoir être relancée quand la plage de vote est dépassée."""

    @override_settings(DEBUG=False)
    def test_refusee_en_production_sans_autorisation_explicite(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("peupler_demo", "--electeurs", "5", stdout=StringIO())
        self.assertFalse(Utilisateur.objects.filter(matricule="ADMIN").exists())
        call_command("peupler_demo", "--electeurs", "5", "--autoriser-production", stdout=StringIO())
        self.assertTrue(Election.objects.filter(titre__startswith="[Démo]").exists())

    def test_reinitialiser_recree_une_demo_ouvrable(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        from vote.services import enregistrer_vote

        call_command("peupler_demo", "--electeurs", "5", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("peupler_demo", "--electeurs", "5", stdout=StringIO())

        # La démo a servi (vote ouvert, un bulletin) puis sa plage de vote est dépassée.
        demo = Election.objects.get(titre__startswith="[Démo]")
        services.ouvrir_vote(demo)
        enregistrer_vote(Utilisateur.objects.get(matricule="ETU2026001"), demo, None)
        Election.objects.filter(pk=demo.pk).update(fin_vote=timezone.now() - timedelta(hours=1))
        # Un étudiant importé dans une autre élection ne doit jamais être supprimé.
        autre = creer_election(titre="Élection réelle")
        inscrire(autre, creer_utilisateur("ETU2026099"))

        call_command("peupler_demo", "--electeurs", "5", "--reinitialiser", stdout=StringIO())

        nouvelle = Election.objects.get(titre__startswith="[Démo]")
        self.assertEqual(nouvelle.statut, Election.Statut.PREPARATION)
        self.assertGreater(nouvelle.fin_vote, timezone.now() + timedelta(days=6))
        self.assertEqual(services.controles_ouverture(nouvelle)[0], [])
        self.assertEqual(nouvelle.inscriptions.count(), 5 + 3)
        self.assertTrue(Utilisateur.objects.filter(matricule="ETU2026099").exists())
        self.assertTrue(autre.inscriptions.exists())
