import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone


def valider_annee_universitaire(valeur):
    correspondance = re.fullmatch(r"(\d{4})-(\d{4})", valeur or "")
    if not correspondance or int(correspondance.group(2)) != int(correspondance.group(1)) + 1:
        raise ValidationError("Format attendu : 2026-2027 (deux années consécutives).")


class Election(models.Model):
    class Statut(models.TextChoices):
        PREPARATION = "preparation", "En préparation"
        OUVERT = "ouvert", "Vote ouvert"
        CLOS = "clos", "Vote clôturé"
        PUBLIE = "publie", "Résultats publiés"

    titre = models.CharField("titre", max_length=200)
    annee_universitaire = models.CharField(
        "année universitaire", max_length=9, validators=[valider_annee_universitaire]
    )
    description = models.TextField("description", blank=True)
    debut_campagne = models.DateTimeField("début de la campagne")
    fin_campagne = models.DateTimeField("fin de la campagne")
    debut_vote = models.DateTimeField("ouverture du scrutin")
    fin_vote = models.DateTimeField("fermeture du scrutin")
    statut = models.CharField("statut", max_length=20, choices=Statut.choices, default=Statut.PREPARATION)

    cree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="elections_creees", verbose_name="créée par",
    )
    cree_le = models.DateTimeField("créée le", auto_now_add=True)
    ouvert_le = models.DateTimeField("vote ouvert le", null=True, blank=True)
    clos_le = models.DateTimeField("vote clôturé le", null=True, blank=True)
    publie_le = models.DateTimeField("résultats publiés le", null=True, blank=True)

    class Meta:
        verbose_name = "élection"
        verbose_name_plural = "élections"
        ordering = ["-debut_vote"]

    def __str__(self):
        return f"{self.titre} ({self.annee_universitaire})"

    def get_absolute_url(self):
        return reverse("elections:detail", args=[self.pk])

    def clean(self):
        erreurs = {}
        if self.debut_campagne and self.fin_campagne and self.fin_campagne <= self.debut_campagne:
            erreurs["fin_campagne"] = "La campagne doit se terminer après son début."
        if self.fin_campagne and self.debut_vote and self.debut_vote < self.fin_campagne:
            erreurs["debut_vote"] = "Le scrutin ne peut pas s'ouvrir avant la fin de la campagne."
        if self.debut_vote and self.fin_vote and self.fin_vote <= self.debut_vote:
            erreurs["fin_vote"] = "La fermeture du scrutin doit être postérieure à son ouverture."
        if erreurs:
            raise ValidationError(erreurs)

    # --- État -------------------------------------------------------------
    @property
    def en_preparation(self):
        return self.statut == self.Statut.PREPARATION

    @property
    def dans_plage_de_vote(self):
        return self.debut_vote <= timezone.now() <= self.fin_vote

    @property
    def vote_en_cours(self):
        """Vrai si un étudiant inscrit peut voter maintenant."""
        return self.statut == self.Statut.OUVERT and self.dans_plage_de_vote

    @property
    def resultats_disponibles(self):
        """Le dépouillement n'est possible qu'après la clôture du vote."""
        return self.statut in {self.Statut.CLOS, self.Statut.PUBLIE}

    @property
    def resultats_publies(self):
        return self.statut == self.Statut.PUBLIE

    @property
    def calendrier_modifiable(self):
        return self.statut in {self.Statut.PREPARATION, self.Statut.OUVERT}

    @property
    def phase(self):
        """Libellé lisible de la phase actuelle, en tenant compte du calendrier."""
        maintenant = timezone.now()
        if self.statut == self.Statut.PREPARATION:
            if maintenant < self.debut_campagne:
                return "Campagne à venir"
            if maintenant <= self.fin_campagne:
                return "Campagne en cours"
            return "En attente d'ouverture du vote"
        if self.statut == self.Statut.OUVERT:
            if maintenant < self.debut_vote:
                return "Vote ouvert prochainement"
            if maintenant <= self.fin_vote:
                return "Vote en cours"
            return "Plage de vote terminée"
        return self.get_statut_display()

    # --- Chiffres ---------------------------------------------------------
    @property
    def nb_inscrits(self):
        return self.inscriptions.count()

    @property
    def nb_votants(self):
        return self.inscriptions.filter(a_vote=True).count()

    @property
    def taux_participation(self):
        inscrits = self.nb_inscrits
        return round(100 * self.nb_votants / inscrits, 1) if inscrits else 0.0


class InscriptionElectorale(models.Model):
    """Ligne de la liste électorale (et d'émargement) d'une élection.

    Indique seulement SI l'électeur a voté, jamais POUR QUI : le choix est enregistré
    dans un Bulletin (application vote) qui ne contient aucun lien vers l'électeur.
    Aucune date de vote n'est conservée ici, pour qu'on ne puisse pas rapprocher
    l'ordre des émargements de celui des bulletins.
    """

    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="inscriptions")
    electeur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="inscriptions", verbose_name="électeur"
    )
    a_vote = models.BooleanField("a voté", default=False)
    inscrit_le = models.DateTimeField("inscrit le", auto_now_add=True)

    class Meta:
        verbose_name = "inscription électorale"
        verbose_name_plural = "inscriptions électorales"
        constraints = [
            models.UniqueConstraint(fields=["election", "electeur"], name="inscription_unique_par_election"),
        ]
        indexes = [models.Index(fields=["election", "a_vote"])]

    def __str__(self):
        return f"{self.electeur} — {self.election}"
