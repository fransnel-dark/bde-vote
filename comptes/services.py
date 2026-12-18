"""Création de comptes et import de la liste des étudiants (CSV ou Excel)."""
import csv
import io
import secrets
import string
import unicodedata
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from .models import Utilisateur, normaliser_matricule

ALPHABET_MDP = "".join(c for c in string.ascii_letters + string.digits if c not in "O0Il1")
TAILLE_MAX_IMPORT = 5 * 1024 * 1024  # 5 Mo


def generer_mot_de_passe(longueur=10):
    """Mot de passe provisoire lisible (sans caractères ambigus), avec lettres et chiffres."""
    while True:
        mdp = "".join(secrets.choice(ALPHABET_MDP) for _ in range(longueur))
        if any(c.isdigit() for c in mdp) and any(c.isalpha() for c in mdp):
            return mdp


def attribuer_mot_de_passe_provisoire(utilisateur):
    mdp = generer_mot_de_passe()
    utilisateur.set_password(mdp)
    utilisateur.mot_de_passe_provisoire = True
    utilisateur.save(update_fields=["password", "mot_de_passe_provisoire"])
    return mdp


# --- Import -----------------------------------------------------------------

def _cle(texte):
    """Normalise un en-tête : minuscules, sans accents, sans espaces ni tirets."""
    texte = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode()
    return "".join(c for c in texte.lower() if c.isalnum())


COLONNES = {
    "matricule": {"matricule", "numero", "numeroetudiant", "ine", "id"},
    "nom": {"nom", "nomdefamille", "lastname"},
    "prenom": {"prenom", "prenoms", "firstname"},
    "email": {"email", "mail", "courriel", "adresseemail", "adressemail"},
    "filiere": {"filiere", "parcours", "formation", "classe", "departement"},
}


@dataclass
class LigneImport:
    numero: int
    matricule: str
    nom: str
    prenom: str = ""
    email: str = ""
    filiere: str = ""


@dataclass
class RapportImport:
    lignes_lues: int = 0
    comptes_crees: int = 0
    comptes_mis_a_jour: int = 0
    erreurs: list = field(default_factory=list)  # (numéro de ligne, message)
    utilisateurs: list = field(default_factory=list)  # comptes valides importés
    identifiants: list = field(default_factory=list)  # (matricule, nom complet, mot de passe provisoire)
    ajoutes: int = 0  # inscriptions ajoutées à la liste électorale
    deja_inscrits: int = 0


class ErreurFichier(Exception):
    """Le fichier ne peut pas être lu (format, en-têtes...)."""


def _associer_colonnes(entetes):
    correspondance = {}
    for index, entete in enumerate(entetes):
        cle = _cle(entete)
        for nom, synonymes in COLONNES.items():
            if cle in synonymes and nom not in correspondance:
                correspondance[nom] = index
    manquantes = [c for c in ("matricule", "nom") if c not in correspondance]
    if manquantes:
        raise ErreurFichier(
            "Colonnes obligatoires absentes : " + ", ".join(manquantes)
            + ". La première ligne doit contenir les en-têtes (matricule, nom, prenom, email, filiere)."
        )
    return correspondance


def _lignes_depuis_tableau(rangees):
    """Transforme des rangées (en-tête en premier) en objets LigneImport."""
    rangees = iter(rangees)
    entetes = next(rangees, None)
    if not entetes:
        raise ErreurFichier("Le fichier est vide.")
    colonnes = _associer_colonnes(entetes)
    lignes = []
    for numero, rangee in enumerate(rangees, start=2):
        valeurs = ["" if v is None else str(v).strip() for v in rangee]
        if not any(valeurs):
            continue

        def valeur(nom):
            index = colonnes.get(nom)
            if index is None or index >= len(valeurs):
                return ""
            v = valeurs[index]
            # Excel renvoie parfois les matricules numériques sous la forme « 12345.0 »
            return v[:-2] if nom == "matricule" and v.endswith(".0") and v[:-2].isdigit() else v

        lignes.append(LigneImport(numero, valeur("matricule"), valeur("nom"), valeur("prenom"),
                                  valeur("email"), valeur("filiere")))
    return lignes


def lire_fichier_etudiants(fichier):
    """Lit un fichier CSV ou Excel (.xlsx) et renvoie la liste des lignes."""
    nom = (fichier.name or "").lower()
    if fichier.size and fichier.size > TAILLE_MAX_IMPORT:
        raise ErreurFichier("Le fichier dépasse 5 Mo.")
    contenu = fichier.read()

    if nom.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        try:
            classeur = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
        except Exception as exc:  # fichier corrompu ou non Excel
            raise ErreurFichier("Fichier Excel illisible.") from exc
        feuille = classeur.worksheets[0]
        return _lignes_depuis_tableau(feuille.iter_rows(values_only=True))

    if nom.endswith((".csv", ".txt")):
        for encodage in ("utf-8-sig", "cp1252"):
            try:
                texte = contenu.decode(encodage)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ErreurFichier("Encodage du fichier CSV non reconnu (utilisez UTF-8).")
        try:
            separateur = csv.Sniffer().sniff(texte[:4096], delimiters=";,\t").delimiter
        except csv.Error:
            separateur = ";" if texte.count(";") > texte.count(",") else ","
        return _lignes_depuis_tableau(csv.reader(io.StringIO(texte), delimiter=separateur))

    raise ErreurFichier("Format non pris en charge : utilisez un fichier .csv ou .xlsx.")


def importer_etudiants(lignes):
    """Crée ou met à jour les comptes étudiants correspondant aux lignes lues.

    - Un nouveau compte reçoit un mot de passe provisoire (à changer à la 1re connexion).
    - Un compte existant garde son mot de passe et son rôle ; ses informations sont mises à jour.
    - Les lignes invalides sont signalées dans le rapport et ignorées.
    """
    rapport = RapportImport(lignes_lues=len(lignes))
    vus = set()
    for ligne in lignes:
        matricule = normaliser_matricule(ligne.matricule)
        if not matricule:
            rapport.erreurs.append((ligne.numero, "Matricule manquant."))
            continue
        if len(matricule) > 30:
            rapport.erreurs.append((ligne.numero, f"Matricule « {matricule} » trop long (30 caractères max)."))
            continue
        if matricule in vus:
            rapport.erreurs.append((ligne.numero, f"Matricule « {matricule} » en double dans le fichier."))
            continue
        if not ligne.nom:
            rapport.erreurs.append((ligne.numero, f"Nom manquant pour le matricule « {matricule} »."))
            continue
        email = ligne.email.strip().lower()
        if email:
            try:
                validate_email(email)
            except ValidationError:
                rapport.erreurs.append((ligne.numero, f"Adresse e-mail invalide : « {email} »."))
                continue
        vus.add(matricule)

        with transaction.atomic():
            utilisateur = Utilisateur.objects.filter(matricule=matricule).first()
            if utilisateur is None:
                mdp = generer_mot_de_passe()
                utilisateur = Utilisateur.objects.create_user(
                    matricule=matricule,
                    password=mdp,
                    last_name=ligne.nom[:150],
                    first_name=ligne.prenom[:150],
                    email=email,
                    filiere=ligne.filiere[:120],
                    role=Utilisateur.Role.ETUDIANT,
                    mot_de_passe_provisoire=True,
                )
                rapport.comptes_crees += 1
                rapport.identifiants.append((matricule, utilisateur.get_full_name(), mdp))
            else:
                if utilisateur.est_admin:
                    rapport.erreurs.append(
                        (ligne.numero, f"Le matricule « {matricule} » appartient à un administrateur : ignoré.")
                    )
                    continue
                utilisateur.last_name = ligne.nom[:150]
                utilisateur.first_name = ligne.prenom[:150] or utilisateur.first_name
                utilisateur.email = email or utilisateur.email
                utilisateur.filiere = ligne.filiere[:120] or utilisateur.filiere
                utilisateur.save()
                rapport.comptes_mis_a_jour += 1
        rapport.utilisateurs.append(utilisateur)
    return rapport
