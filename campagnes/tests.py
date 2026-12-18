import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from bde_vote.fabriques import MDP_TEST, creer_election, creer_liste, creer_utilisateur, inscrire
from comptes.models import Utilisateur
from elections.models import Election

from .models import Candidature, StatutValidation

DOSSIER_TEMP = tempfile.mkdtemp(prefix="bde_vote_tests_")


@override_settings(MEDIA_ROOT=f"{DOSSIER_TEMP}/media", PRIVATE_MEDIA_ROOT=f"{DOSSIER_TEMP}/prive")
class CampagneTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DOSSIER_TEMP, ignore_errors=True)

    def setUp(self):
        self.election = creer_election()
        self.admin = creer_utilisateur("ADMIN", role=Utilisateur.Role.ADMIN)
        self.directeur = creer_utilisateur("DIR001", role=Utilisateur.Role.DIRECTEUR)
        self.etudiant = creer_utilisateur("ETU001")
        inscrire(self.election, self.etudiant)

    def connecter(self, matricule):
        self.client.logout()
        self.client.login(username=matricule, password=MDP_TEST)

    # --- Administration ---------------------------------------------------
    def test_admin_enregistre_une_liste_et_cree_le_compte_du_directeur(self):
        self.connecter("ADMIN")
        reponse = self.client.post(reverse("campagnes:nouvelle", args=[self.election.pk]), {
            "nom": "Nouvelle Vague", "directeur_matricule": "dir777", "directeur_nom": "Sow",
            "directeur_prenom": "Fatou", "directeur_email": "fatou@example.org",
        })
        self.assertRedirects(reponse, reverse("comptes:identifiants_provisoires"), fetch_redirect_response=False)
        directeur = Utilisateur.objects.get(matricule="DIR777")
        self.assertEqual(directeur.role, Utilisateur.Role.DIRECTEUR)
        self.assertTrue(directeur.mot_de_passe_provisoire)
        candidature = Candidature.objects.get(nom="Nouvelle Vague")
        self.assertEqual(candidature.directeur, directeur)
        self.assertTrue(hasattr(candidature, "programme"))
        page = self.client.get(reverse("comptes:identifiants_provisoires"))
        self.assertContains(page, "DIR777")
        # Affiché une seule fois
        self.assertEqual(self.client.get(reverse("comptes:identifiants_provisoires")).status_code, 302)

    def test_un_etudiant_existant_est_promu_directeur(self):
        self.connecter("ADMIN")
        self.client.post(reverse("campagnes:nouvelle", args=[self.election.pk]), {
            "nom": "Liste ETU", "directeur_matricule": "ETU001", "directeur_nom": "X",
        })
        self.etudiant.refresh_from_db()
        self.assertEqual(self.etudiant.role, Utilisateur.Role.DIRECTEUR)
        self.assertTrue(self.etudiant.check_password(MDP_TEST))  # mot de passe inchangé

    def test_corrections_exigent_un_commentaire(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur,
                            statut_programme=StatutValidation.SOUMIS)
        self.connecter("ADMIN")
        url = reverse("campagnes:decision", args=[liste.pk, "programme"])
        self.client.post(url, {"programme-decision": "corriger", "programme-commentaire": ""})
        liste.programme.refresh_from_db()
        self.assertEqual(liste.programme.statut, StatutValidation.SOUMIS)
        self.client.post(url, {"programme-decision": "corriger", "programme-commentaire": "Précisez le budget."})
        liste.programme.refresh_from_db()
        self.assertEqual(liste.programme.statut, StatutValidation.A_CORRIGER)
        self.assertEqual(liste.programme.commentaire_admin, "Précisez le budget.")

    # --- Directeur de campagne ----------------------------------------------
    def test_directeur_complete_la_fiche_et_la_soumet(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur, statut=StatutValidation.BROUILLON)
        liste.membres.all().delete()
        self.connecter("DIR001")
        reponse = self.client.post(reverse("campagnes:modifier_fiche", args=[liste.pk]), {
            "nom": "Alpha", "slogan": "Toujours plus loin",
            "membres-TOTAL_FORMS": "2", "membres-INITIAL_FORMS": "0",
            "membres-MIN_NUM_FORMS": "0", "membres-MAX_NUM_FORMS": "20",
            "membres-0-prenom": "Awa", "membres-0-nom": "Diallo", "membres-0-poste": "Présidente",
            "membres-1-prenom": "Koffi", "membres-1-nom": "Mensah", "membres-1-poste": "Trésorier",
        })
        self.assertRedirects(reponse, liste.get_absolute_url())
        self.assertEqual(list(liste.membres.values_list("prenom", "ordre")), [("Awa", 0), ("Koffi", 1)])
        self.client.post(reverse("campagnes:soumettre_fiche", args=[liste.pk]))
        liste.refresh_from_db()
        self.assertEqual(liste.statut, StatutValidation.SOUMIS)

    def test_soumission_refusee_si_fiche_incomplete(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur, statut=StatutValidation.BROUILLON)
        Candidature.objects.filter(pk=liste.pk).update(slogan="")
        self.connecter("DIR001")
        self.client.post(reverse("campagnes:soumettre_fiche", args=[liste.pk]))
        liste.refresh_from_db()
        self.assertEqual(liste.statut, StatutValidation.BROUILLON)

    def test_un_directeur_ne_modifie_pas_la_liste_d_un_autre(self):
        autre = creer_liste(self.election, "Bravo", statut=StatutValidation.BROUILLON)
        self.connecter("DIR001")
        self.assertEqual(self.client.get(reverse("campagnes:modifier_fiche", args=[autre.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("campagnes:modifier_programme", args=[autre.pk])).status_code, 403)

    def test_programme_non_modifiable_une_fois_le_vote_ouvert(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur,
                            statut_programme=StatutValidation.A_CORRIGER)
        Election.objects.filter(pk=self.election.pk).update(statut=Election.Statut.OUVERT)
        self.connecter("DIR001")
        url = reverse("campagnes:modifier_programme", args=[liste.pk])
        self.assertRedirects(self.client.get(url), liste.get_absolute_url())
        self.client.post(url, {"resume": "Modifié pendant le vote", "axes-TOTAL_FORMS": "0",
                               "axes-INITIAL_FORMS": "0", "axes-MIN_NUM_FORMS": "0", "axes-MAX_NUM_FORMS": "12"})
        liste.programme.refresh_from_db()
        self.assertNotEqual(liste.programme.resume, "Modifié pendant le vote")

    # --- Visibilité -----------------------------------------------------------
    def test_programme_visible_seulement_apres_validation(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur,
                            statut_programme=StatutValidation.SOUMIS)
        self.connecter("ETU001")
        url = liste.get_absolute_url()
        self.assertNotContains(self.client.get(url), "Résumé secret de Alpha")
        liste.programme.statut = StatutValidation.VALIDE
        liste.programme.save()
        self.assertContains(self.client.get(url), "Résumé secret de Alpha")

    def test_liste_non_validee_invisible_des_etudiants(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur, statut=StatutValidation.SOUMIS)
        self.connecter("ETU001")
        self.assertEqual(self.client.get(liste.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("elections:detail", args=[self.election.pk])), "Alpha")

    def test_pdf_du_programme_protege(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur,
                            statut_programme=StatutValidation.BROUILLON)
        self.connecter("DIR001")
        pdf = SimpleUploadedFile("prog.pdf", b"%PDF-1.4\n%test\n", content_type="application/pdf")
        self.client.post(reverse("campagnes:modifier_programme", args=[liste.pk]), {
            "resume": "Résumé", "document": pdf, "axes-TOTAL_FORMS": "1", "axes-INITIAL_FORMS": "1",
            "axes-MIN_NUM_FORMS": "0", "axes-MAX_NUM_FORMS": "12",
            "axes-0-id": liste.programme.axes.get().pk, "axes-0-programme": liste.programme.pk,
            "axes-0-titre": "Axe", "axes-0-description": "",
        })
        liste.programme.refresh_from_db()
        self.assertTrue(liste.programme.document.name.startswith("programmes/"))
        url = reverse("campagnes:programme_pdf", args=[liste.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.connecter("ETU001")
        self.assertEqual(self.client.get(url).status_code, 404)
        liste.programme.statut = StatutValidation.VALIDE
        liste.programme.save()
        reponse = self.client.get(url)
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "application/pdf")

    def test_un_faux_pdf_est_refuse(self):
        liste = creer_liste(self.election, "Alpha", directeur=self.directeur,
                            statut_programme=StatutValidation.BROUILLON)
        self.connecter("DIR001")
        faux = SimpleUploadedFile("prog.pdf", b"<html>pas un pdf</html>", content_type="application/pdf")
        reponse = self.client.post(reverse("campagnes:modifier_programme", args=[liste.pk]), {
            "resume": "Résumé", "document": faux, "axes-TOTAL_FORMS": "0", "axes-INITIAL_FORMS": "0",
            "axes-MIN_NUM_FORMS": "0", "axes-MAX_NUM_FORMS": "12",
        })
        self.assertContains(reponse, "PDF valide")
