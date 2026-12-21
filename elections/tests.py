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

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="")
    def test_refusee_en_ligne_sans_mot_de_passe_prive(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        self.assertFalse(Utilisateur.objects.filter(matricule="ADMIN").exists())
        # Au déploiement, --si-absente ne bloque jamais la mise en ligne.
        call_command("peupler_demo", "--si-absente", stdout=StringIO())
        self.assertFalse(Election.objects.filter(titre__startswith="[Démo]").exists())

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="Secret-Demo-123")
    def test_en_ligne_les_comptes_recoivent_le_mot_de_passe_prive(self):
        from io import StringIO

        from django.core.management import call_command

        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        etudiant = Utilisateur.objects.get(matricule="ETU2026001")
        self.assertTrue(etudiant.check_password("Secret-Demo-123"))
        self.assertFalse(etudiant.check_password("Etudiant-Demo-2026"))
        passee = Election.objects.get(titre__startswith="[Démo]", statut=Election.Statut.PUBLIE)
        self.assertEqual(passee.bulletins.count(), passee.inscriptions.filter(a_vote=True).count())

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="Secret-Demo-123")
    def test_admin_demo_sans_droits_sur_le_compte_admin(self):
        from io import StringIO

        from django.core.management import call_command

        admin = Utilisateur.objects.create_superuser(matricule="ADMIN", password="Mot-De-Passe-Perso-9")
        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Mot-De-Passe-Perso-9"))

        admin_demo = Utilisateur.objects.get(matricule="ADMINDEMO")
        self.assertTrue(admin_demo.check_password("Secret-Demo-123"))
        self.assertTrue(admin_demo.est_admin)
        self.assertFalse(admin_demo.is_superuser or admin_demo.is_staff)
        # Il voit l'espace administration, mais ne peut pas prendre la main sur le compte ADMIN.
        self.assertTrue(self.client.login(matricule="ADMINDEMO", password="Secret-Demo-123"))
        reponse = self.client.post(reverse("comptes:reinitialiser_mot_de_passe", args=[admin.pk]))
        self.assertEqual(reponse.status_code, 403)
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Mot-De-Passe-Perso-9"))

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="Secret-Demo-123")
    def test_admin_demo_reste_connecte_apres_reinitialisation(self):
        from io import StringIO

        from django.core.management import call_command

        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        self.assertTrue(self.client.login(matricule="ADMINDEMO", password="Secret-Demo-123"))
        with self.settings(MEDIA_ROOT=self.dossier_temporaire(), PRIVATE_MEDIA_ROOT=self.dossier_temporaire()):
            reponse = self.client.post(reverse("elections:reinitialiser_demo"))
        self.assertRedirects(reponse, reverse("accueil"))
        self.assertEqual(self.client.get(reverse("accueil")).wsgi_request.user.matricule, "ADMINDEMO")
        self.assertEqual(Election.objects.filter(titre__startswith="[Démo]").count(), 2)

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="Secret-Demo-123")
    def test_deploiement_recree_le_compte_admin_demo(self):
        from io import StringIO

        from django.core.management import call_command

        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        Utilisateur.objects.filter(matricule="ADMINDEMO").delete()
        # Démo déjà présente : le déploiement suivant remet seulement le compte ADMINDEMO.
        call_command("peupler_demo", "--si-absente", stdout=StringIO())
        self.assertTrue(Utilisateur.objects.get(matricule="ADMINDEMO").check_password("Secret-Demo-123"))
        self.assertEqual(Election.objects.filter(titre__startswith="[Démo]").count(), 2)

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="Ancien-Secret-123")
    def test_deploiement_donne_le_nouveau_mot_de_passe_a_tous_les_comptes_de_demo(self):
        from io import StringIO

        from django.core.management import call_command

        from campagnes.services import creer_candidature

        admin = Utilisateur.objects.create_superuser(matricule="ADMIN", password="Mot-De-Passe-Perso-9")
        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        demo = Election.objects.get(titre__startswith="[Démo]", statut=Election.Statut.PREPARATION)
        # Une liste ajoutée pendant la démo : son directeur reçoit un mot de passe provisoire.
        creer_candidature(demo, "Liste ajoutée", "DIR004", "Diallo")
        # Un compte de démo qui sert aussi dans une vraie élection n'est jamais touché.
        partage = Utilisateur.objects.get(matricule="ETU2026002")
        inscrire(creer_election(titre="Élection réelle"), partage)

        with self.settings(DEMO_MOT_DE_PASSE="Nouveau-Secret-456"):
            sortie = StringIO()
            call_command("peupler_demo", "--si-absente", stdout=sortie)

        for matricule in ("ADMINDEMO", "DIR001", "DIR003", "DIR004", "ETU2026001", "ETU2026005"):
            compte = Utilisateur.objects.get(matricule=matricule)
            self.assertTrue(compte.check_password("Nouveau-Secret-456"), matricule)
        self.assertFalse(Utilisateur.objects.get(matricule="DIR004").mot_de_passe_provisoire)
        self.assertIn("remis sur 8 compte(s)", sortie.getvalue())  # 4 directeurs, 4 étudiants sur 5
        partage.refresh_from_db()
        self.assertTrue(partage.check_password("Ancien-Secret-123"))
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Mot-De-Passe-Perso-9"))
        self.assertEqual(Election.objects.filter(titre__startswith="[Démo]").count(), 2)

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="Secret-Demo-123")
    def test_deploiement_ne_deconnecte_pas_un_compte_de_demo_a_jour(self):
        from io import StringIO

        from django.core.management import call_command

        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        self.assertTrue(self.client.login(matricule="ETU2026001", password="Secret-Demo-123"))
        avant = Utilisateur.objects.get(matricule="ETU2026001").password
        sortie = StringIO()
        call_command("peupler_demo", "--si-absente", stdout=sortie)
        self.assertNotIn("remis sur", sortie.getvalue())
        self.assertEqual(Utilisateur.objects.get(matricule="ETU2026001").password, avant)
        self.assertEqual(self.client.get(reverse("accueil")).wsgi_request.user.matricule, "ETU2026001")

    @override_settings(DEBUG=False, DEMO_MOT_DE_PASSE="")
    def test_bouton_de_demo_absent_en_ligne_sans_mot_de_passe(self):
        admin = creer_utilisateur("ADM1", role=Utilisateur.Role.ADMIN)
        self.client.force_login(admin)
        self.assertNotContains(self.client.get(reverse("accueil")), "Démonstration")
        reponse = self.client.post(reverse("elections:reinitialiser_demo"))
        self.assertEqual(reponse.status_code, 404)

    def test_bouton_de_demo_reserve_a_l_administration(self):
        from elections import demo

        etudiant = creer_utilisateur("ETU1")
        self.client.force_login(etudiant)
        self.assertEqual(self.client.post(reverse("elections:reinitialiser_demo")).status_code, 403)
        self.assertFalse(demo.demo_existe())
        admin = creer_utilisateur("ADM1", role=Utilisateur.Role.ADMIN)
        self.client.force_login(admin)
        with self.settings(MEDIA_ROOT=self.dossier_temporaire(), PRIVATE_MEDIA_ROOT=self.dossier_temporaire()):
            reponse = self.client.post(reverse("elections:reinitialiser_demo"))
        self.assertRedirects(reponse, reverse("accueil"))
        self.assertEqual(Election.objects.filter(titre__startswith="[Démo]").count(), 2)

    def dossier_temporaire(self):
        import shutil
        import tempfile

        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        return dossier

    def test_reinitialiser_recree_une_demo_ouvrable(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        from vote.services import enregistrer_vote

        call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("peupler_demo", "--electeurs", "5", "--sans-fichiers", stdout=StringIO())

        # La démo a servi (vote ouvert, un bulletin) puis sa plage de vote est dépassée.
        demo = Election.objects.get(titre__startswith="[Démo]", statut=Election.Statut.PREPARATION)
        services.ouvrir_vote(demo)
        enregistrer_vote(Utilisateur.objects.get(matricule="ETU2026001"), demo, None)
        Election.objects.filter(pk=demo.pk).update(fin_vote=timezone.now() - timedelta(hours=1))
        # Un étudiant importé dans une autre élection ne doit jamais être supprimé.
        autre = creer_election(titre="Élection réelle")
        inscrire(autre, creer_utilisateur("ETU2026099"))

        call_command("peupler_demo", "--electeurs", "5", "--reinitialiser", "--sans-fichiers", stdout=StringIO())

        nouvelle = Election.objects.exclude(statut=Election.Statut.PUBLIE).get(titre__startswith="[Démo]")
        self.assertEqual(nouvelle.statut, Election.Statut.PREPARATION)
        self.assertGreater(nouvelle.fin_vote, timezone.now() + timedelta(days=6))
        self.assertEqual(services.controles_ouverture(nouvelle)[0], [])
        self.assertEqual(nouvelle.inscriptions.count(), 5 + 3)
        self.assertTrue(Utilisateur.objects.filter(matricule="ETU2026099").exists())
        self.assertTrue(autre.inscriptions.exists())
