import uuid

from django.db import models

from campagnes.models import Candidature
from elections.models import Election


class Bulletin(models.Model):
    """Bulletin déposé dans l'urne.

    Secret du vote : ce modèle ne contient AUCUN lien vers l'électeur, et
    volontairement aucune date. Son identifiant est un UUID aléatoire, pour que
    l'ordre des bulletins ne révèle pas l'ordre de passage des votants ; à la
    clôture, l'urne est brassée (vote/services.py, brasser_l_urne).
    Un bulletin sans candidature est un vote blanc.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    election = models.ForeignKey(Election, on_delete=models.PROTECT, related_name="bulletins")
    candidature = models.ForeignKey(
        Candidature, on_delete=models.PROTECT, null=True, blank=True, related_name="bulletins",
        verbose_name="liste choisie",
    )

    class Meta:
        verbose_name = "bulletin"
        verbose_name_plural = "bulletins"

    def __str__(self):
        return "Bulletin blanc" if self.est_blanc else f"Bulletin {self.candidature}"

    @property
    def est_blanc(self):
        return self.candidature_id is None
