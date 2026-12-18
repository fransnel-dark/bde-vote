import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from bde_vote.fabriques import MDP_TEST, creer_election, creer_liste, creer_utilisateur
from elections.models import Election, InscriptionElectorale

from .models import Utilisateur
from .services import ErreurFichier, lire_fichier_etudiants


class ImportEtudiantsTests(TestCase):
    def setUp(self):
        self.election = creer_election()
        creer_utilisateur("ADMIN", role=Utilisateur.Role.ADMIN)
        self.client.login(username="ADMIN", password=MDP_TEST)
        self.url = reverse("elections:importer_electeurs", args=[self.election.pk])

    def importer(self, nom, contenu):
        return self.client.post(self.url, {"fichier": SimpleUploadedFile(nom, contenu)})

    def test_import_csv_cree_les_comptes_et_la_liste_electorale(self):
        existant = creer_utilisateur("ETU003", last_name="Ancien")
        csv = (
            "Matricule;Nom;Prénom;E-mail;Filière\n"
            "etu001;Diallo;Awa;awa@example.org;Informatique\n"
            "ETU002;Martin;Lucas;;Gestion\n"
            "ETU003;Koné;Mariam;mariam@example.org;Droit\n"
            "ETU001;Doublon;X;;\n"
            ";SansMatricule;Y;;\n"
            "ETU004;;SansNom;;\n"
            "ETU005;Mail;Faux;pas-un-email;\n"
        ).encode("cp1252")
        reponse = self.importer("etudiants.csv", csv)
        rapport = reponse.context["rapport"]
        self.assertEqual(rapport.comptes_crees, 2)
        self.assertEqual(rapport.comptes_mis_a_jour, 1)
        self.assertEqual(rapport.ajoutes, 3)
        self.assertEqual(len(rapport.erreurs), 4)

        awa = Utilisateur.objects.get(matricule="ETU001")
        self.assertEqual((awa.first_name, awa.last_name, awa.filiere), ("Awa", "Diallo", "Informatique"))
        self.assertTrue(awa.mot_de_passe_provisoire)
        existant.refresh_from_db()
        self.assertEqual(existant.last_name, "Koné")
        self.assertTrue(existant.check_password(MDP_TEST))  # mot de passe conservé
        self.assertEqual(InscriptionElectorale.objects.filter(election=self.election).count(), 3)

        # Les mots de passe provisoires se téléchargent une seule fois
        url = reverse("elections:telecharger_identifiants", args=[self.election.pk])
        fichier = self.client.get(url)
        contenu = fichier.content.decode("utf-8-sig")
        self.assertIn("ETU001", contenu)
        self.assertNotIn("ETU003", contenu)
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_reimport_n_inscrit_pas_deux_fois(self):
        csv = b"matricule,nom\nETU001,Diallo\n"
        self.importer("a.csv", csv)
        rapport = self.importer("a.csv", csv).context["rapport"]
        self.assertEqual((rapport.ajoutes, rapport.deja_inscrits), (0, 1))
        self.assertEqual(InscriptionElectorale.objects.count(), 1)

    def test_import_excel(self):
        from openpyxl import Workbook

        classeur = Workbook()
        feuille = classeur.active
        feuille.append(["matricule", "nom", "prenom", "filiere"])
        feuille.append([2027008, "Ouédraogo", "Ibrahim", "Droit"])
        tampon = io.BytesIO()
        classeur.save(tampon)
        self.importer("etudiants.xlsx", tampon.getvalue())
        self.assertTrue(Utilisateur.objects.filter(matricule="2027008", last_name="Ouédraogo").exists())

    def test_fichier_sans_colonnes_obligatoires(self):
        fichier = SimpleUploadedFile("x.csv", b"prenom;email\nAwa;a@b.c\n")
        with self.assertRaises(ErreurFichier):
            lire_fichier_etudiants(fichier)

    def test_format_refuse(self):
        reponse = self.importer("etudiants.pdf", b"%PDF-1.4")
        self.assertContains(reponse, "Format non pris en charge")


class ConnexionTests(TestCase):
    def test_connexion_par_matricule_insensible_a_la_casse(self):
        creer_utilisateur("ETU001")
        reponse = self.client.post(reverse("comptes:connexion"), {"username": " etu001 ", "password": MDP_TEST})
        self.assertRedirects(reponse, reverse("accueil"))

    def test_mot_de_passe_provisoire_a_changer_avant_tout(self):
        utilisateur = creer_utilisateur("ETU001", mot_de_passe_provisoire=True)
        self.client.login(username="ETU001", password=MDP_TEST)
        self.assertRedirects(self.client.get(reverse("accueil")), reverse("comptes:changer_mot_de_passe"))
        self.client.post(reverse("comptes:changer_mot_de_passe"), {
            "old_password": MDP_TEST, "new_password1": "Nouveau-Mdp-2026!", "new_password2": "Nouveau-Mdp-2026!",
        })
        utilisateur.refresh_from_db()
        self.assertFalse(utilisateur.mot_de_passe_provisoire)
        self.assertEqual(self.client.get(reverse("accueil")).status_code, 200)

    def test_pages_protegees_exigent_une_connexion(self):
        url = reverse("elections:liste")
        reponse = self.client.get(url)
        self.assertRedirects(reponse, f"{reverse('comptes:connexion')}?next={url}")


class VitrineTests(TestCase):
    """Page de présentation : ouverte aux visiteurs, sans rien révéler du scrutin."""

    def test_visiteur_voit_la_presentation_et_le_lien_de_connexion(self):
        reponse = self.client.get(reverse("accueil"))
        self.assertEqual(reponse.status_code, 200)
        self.assertTemplateUsed(reponse, "vitrine.html")
        self.assertContains(reponse, reverse("comptes:connexion"))
        self.assertContains(reponse, "Aucun scrutin programmé")

    def test_seul_le_calendrier_du_scrutin_est_public(self):
        election = creer_election(titre="Élection du BDE", statut=Election.Statut.OUVERT)
        creer_liste(election, "Liste Horizon")
        reponse = self.client.get(reverse("accueil"))
        self.assertEqual(reponse.context["scrutin"], election)
        self.assertContains(reponse, "Élection du BDE")
        self.assertNotContains(reponse, "Liste Horizon")
        self.assertNotContains(reponse, "Résumé secret")

    def test_scrutin_ouvert_mis_en_avant_avant_un_scrutin_publie(self):
        creer_election(titre="Ancienne élection", statut=Election.Statut.PUBLIE)
        ouverte = creer_election(titre="Élection en cours", statut=Election.Statut.OUVERT)
        self.assertEqual(self.client.get(reverse("vitrine")).context["scrutin"], ouverte)

    def test_utilisateur_connecte_garde_son_tableau_de_bord(self):
        creer_utilisateur("ETU001")
        self.client.login(username="ETU001", password=MDP_TEST)
        self.assertTemplateUsed(self.client.get(reverse("accueil")), "accueil.html")
        self.assertEqual(self.client.get(reverse("vitrine")).status_code, 200)

    def test_admin_reinitialise_un_mot_de_passe(self):
        creer_utilisateur("ADMIN", role=Utilisateur.Role.ADMIN)
        etudiant = creer_utilisateur("ETU001")
        self.client.login(username="ADMIN", password=MDP_TEST)
        reponse = self.client.post(reverse("comptes:reinitialiser_mot_de_passe", args=[etudiant.pk]),
                                   {"retour": "https://site-externe.example/"})
        self.assertRedirects(reponse, reverse("comptes:identifiants_provisoires"), fetch_redirect_response=False)
        page = self.client.get(reverse("comptes:identifiants_provisoires"))
        self.assertNotContains(page, "site-externe")  # pas de redirection ouverte
        etudiant.refresh_from_db()
        self.assertTrue(etudiant.mot_de_passe_provisoire)
        self.assertFalse(etudiant.check_password(MDP_TEST))


class CreerAdminTests(TestCase):
    """Commande lancée à chaque déploiement : crée l'admin une seule fois, sans jamais écraser son mot de passe."""

    def test_cree_puis_ne_touche_plus_au_compte(self):
        from io import StringIO
        from unittest import mock

        from django.core.management import call_command

        with mock.patch.dict("os.environ", {"DJANGO_ADMIN_MATRICULE": "chef", "DJANGO_ADMIN_MOT_DE_PASSE": "Premier-2026"}):
            call_command("creer_admin", stdout=StringIO())
        admin = Utilisateur.objects.get(matricule="CHEF")
        self.assertTrue(admin.est_admin and admin.is_superuser)
        self.assertTrue(admin.check_password("Premier-2026"))

        with mock.patch.dict("os.environ", {"DJANGO_ADMIN_MATRICULE": "CHEF", "DJANGO_ADMIN_MOT_DE_PASSE": "Autre-2026"}):
            call_command("creer_admin", stdout=StringIO())
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Premier-2026"))

    def test_sans_variables_ne_fait_rien(self):
        from io import StringIO
        from unittest import mock

        from django.core.management import call_command

        with mock.patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("DJANGO_ADMIN_MATRICULE", None)
            call_command("creer_admin", stdout=StringIO())
        self.assertFalse(Utilisateur.objects.filter(is_superuser=True).exists())
