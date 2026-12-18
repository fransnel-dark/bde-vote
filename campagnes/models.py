import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.urls import reverse
from django.utils.functional import cached_property

from elections.models import Election

TAILLE_MAX_LOGO = 2 * 1024 * 1024  # 2 Mo
TAILLE_MAX_PDF = 5 * 1024 * 1024  # 5 Mo


class StockagePrive(FileSystemStorage):
    """Stockage hors de MEDIA_ROOT : les PDF ne sont servis que par une vue contrôlée."""

    @cached_property
    def base_location(self):
        return self._value_or_setting(self._location, settings.PRIVATE_MEDIA_ROOT)

    def _clear_cached_properties(self, setting, **kwargs):
        super()._clear_cached_properties(setting, **kwargs)
        if setting == "PRIVATE_MEDIA_ROOT":
            self.__dict__.pop("base_location", None)
            self.__dict__.pop("location", None)


def stockage_prive():
    """Disque local par défaut ; compartiment S3 privé si S3_ENDPOINT est configuré (production)."""
    configuration = getattr(settings, "STOCKAGE_PRIVE", None)
    if configuration:
        from django.utils.module_loading import import_string

        return import_string(configuration["BACKEND"])(**configuration.get("OPTIONS", {}))
    return StockagePrive()


def chemin_logo(instance, nom_fichier):
    return f"logos/{uuid.uuid4().hex}{Path(nom_fichier).suffix.lower()}"


def chemin_programme(instance, nom_fichier):
    return f"programmes/{uuid.uuid4().hex}.pdf"


def valider_logo(fichier):
    if fichier.size > TAILLE_MAX_LOGO:
        raise ValidationError("Le logo ne doit pas dépasser 2 Mo.")


def valider_pdf(fichier):
    if fichier.size > TAILLE_MAX_PDF:
        raise ValidationError("Le document ne doit pas dépasser 5 Mo.")
    if not fichier.name.lower().endswith(".pdf"):
        raise ValidationError("Seuls les fichiers PDF sont acceptés.")
    position = fichier.tell() if hasattr(fichier, "tell") else 0
    fichier.seek(0)
    entete = fichier.read(5)
    fichier.seek(position)
    if entete != b"%PDF-":
        raise ValidationError("Ce fichier n'est pas un PDF valide.")


class StatutValidation(models.TextChoices):
    BROUILLON = "brouillon", "Brouillon"
    SOUMIS = "soumis", "En attente de validation"
    A_CORRIGER = "a_corriger", "Corrections demandées"
    VALIDE = "valide", "Validé"
    REJETE = "rejete", "Rejeté"


STATUTS_MODIFIABLES = {StatutValidation.BROUILLON, StatutValidation.A_CORRIGER}


class Candidature(models.Model):
    """Liste candidate à une élection, représentée par son Directeur de campagne."""

    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="candidatures")
    nom = models.CharField("nom de la liste", max_length=120)
    slogan = models.CharField("slogan", max_length=200, blank=True)
    logo = models.ImageField("logo", upload_to=chemin_logo, blank=True, validators=[valider_logo])
    directeur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="candidatures_dirigees",
        verbose_name="directeur de campagne",
    )
    statut = models.CharField("statut", max_length=20, choices=StatutValidation.choices,
                              default=StatutValidation.BROUILLON)
    commentaire_admin = models.TextField("commentaire de l'administration", blank=True)
    cree_le = models.DateTimeField("créée le", auto_now_add=True)
    soumise_le = models.DateTimeField("soumise le", null=True, blank=True)
    decision_le = models.DateTimeField("décision le", null=True, blank=True)

    class Meta:
        verbose_name = "candidature"
        verbose_name_plural = "candidatures"
        ordering = ["nom"]
        constraints = [
            models.UniqueConstraint(fields=["election", "nom"], name="nom_de_liste_unique_par_election"),
            models.UniqueConstraint(fields=["election", "directeur"], name="un_directeur_par_liste_et_election"),
        ]

    def __str__(self):
        return self.nom

    def get_absolute_url(self):
        return reverse("campagnes:detail", args=[self.pk])

    @property
    def est_validee(self):
        return self.statut == StatutValidation.VALIDE

    @property
    def modifiable(self):
        """Le directeur peut modifier la fiche tant qu'elle n'est ni soumise ni validée, et avant le vote."""
        return self.election.en_preparation and self.statut in STATUTS_MODIFIABLES

    def manques_pour_soumission(self):
        manques = []
        if not self.slogan.strip():
            manques.append("le slogan")
        if not self.membres.exists():
            manques.append("au moins un membre")
        return manques


class MembreListe(models.Model):
    candidature = models.ForeignKey(Candidature, on_delete=models.CASCADE, related_name="membres")
    prenom = models.CharField("prénom", max_length=100)
    nom = models.CharField("nom", max_length=100)
    poste = models.CharField("poste", max_length=100, help_text="Ex. : Président(e), Trésorier(ère)…")
    filiere = models.CharField("filière", max_length=120, blank=True)
    ordre = models.PositiveSmallIntegerField("ordre", default=0)

    class Meta:
        verbose_name = "membre de la liste"
        verbose_name_plural = "membres de la liste"
        ordering = ["ordre", "pk"]

    def __str__(self):
        return f"{self.prenom} {self.nom} — {self.poste}"


class Programme(models.Model):
    """Programme d'une liste : visible des étudiants uniquement une fois validé."""

    candidature = models.OneToOneField(Candidature, on_delete=models.CASCADE, related_name="programme")
    resume = models.TextField("résumé", blank=True)
    document = models.FileField(
        "document PDF", upload_to=chemin_programme, storage=stockage_prive, blank=True, validators=[valider_pdf],
    )
    statut = models.CharField("statut de validation", max_length=20, choices=StatutValidation.choices,
                              default=StatutValidation.BROUILLON)
    commentaire_admin = models.TextField("commentaire de l'administration", blank=True)
    modifie_le = models.DateTimeField("modifié le", auto_now=True)
    soumis_le = models.DateTimeField("soumis le", null=True, blank=True)
    decision_le = models.DateTimeField("décision le", null=True, blank=True)

    class Meta:
        verbose_name = "programme"
        verbose_name_plural = "programmes"

    def __str__(self):
        return f"Programme de {self.candidature}"

    @property
    def est_valide(self):
        return self.statut == StatutValidation.VALIDE

    @property
    def modifiable(self):
        """Le programme ne peut plus être modifié une fois le vote ouvert."""
        return self.candidature.election.en_preparation and self.statut in STATUTS_MODIFIABLES

    def manques_pour_soumission(self):
        manques = []
        if not self.resume.strip():
            manques.append("le résumé")
        if not self.axes.exists():
            manques.append("au moins un axe")
        return manques


class AxeProgramme(models.Model):
    programme = models.ForeignKey(Programme, on_delete=models.CASCADE, related_name="axes")
    titre = models.CharField("titre de l'axe", max_length=150)
    description = models.TextField("description", blank=True)
    ordre = models.PositiveSmallIntegerField("ordre", default=0)

    class Meta:
        verbose_name = "axe du programme"
        verbose_name_plural = "axes du programme"
        ordering = ["ordre", "pk"]

    def __str__(self):
        return self.titre
