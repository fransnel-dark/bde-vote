"""Dépouillement : calcul des résultats d'une élection par agrégation des bulletins."""
from dataclasses import dataclass, field

from django.db.models import Count

from campagnes.models import StatutValidation


@dataclass
class LigneResultat:
    candidature: object
    voix: int
    pourcentage_exprimes: float
    pourcentage_votants: float
    rang: int = 0
    est_gagnante: bool = False


@dataclass
class Resultats:
    election: object
    inscrits: int
    votants: int
    bulletins: int
    blancs: int
    exprimes: int
    lignes: list = field(default_factory=list)
    gagnantes: list = field(default_factory=list)

    @property
    def abstentions(self):
        return self.inscrits - self.votants

    @property
    def participation(self):
        return round(100 * self.votants / self.inscrits, 2) if self.inscrits else 0.0

    @property
    def pourcentage_blancs(self):
        return round(100 * self.blancs / self.bulletins, 2) if self.bulletins else 0.0

    @property
    def egalite(self):
        return len(self.gagnantes) > 1

    @property
    def echelle(self):
        """Maximum commun aux barres (listes et blancs) pour qu'elles partagent un même axe."""
        return max([l.voix for l in self.lignes] + [self.blancs, 1])

    @property
    def coherent(self):
        """Contrôle : autant de bulletins dans l'urne que d'émargements."""
        return self.bulletins == self.votants


def _pourcentage(partie, total):
    return round(100 * partie / total, 2) if total else 0.0


def calculer_resultats(election):
    inscrits = election.inscriptions.count()
    votants = election.inscriptions.filter(a_vote=True).count()
    bulletins = election.bulletins.count()
    blancs = election.bulletins.filter(candidature__isnull=True).count()
    exprimes = bulletins - blancs

    voix = dict(
        election.bulletins.filter(candidature__isnull=False)
        .values_list("candidature")
        .annotate(n=Count("pk"))
    )
    # Listes du bulletin + toute liste ayant reçu des voix (par sécurité).
    candidatures = election.candidatures.filter(statut=StatutValidation.VALIDE) | election.candidatures.filter(
        pk__in=voix.keys()
    )
    lignes = [
        LigneResultat(
            candidature=c,
            voix=voix.get(c.pk, 0),
            pourcentage_exprimes=_pourcentage(voix.get(c.pk, 0), exprimes),
            pourcentage_votants=_pourcentage(voix.get(c.pk, 0), bulletins),
        )
        for c in candidatures.distinct()
    ]
    lignes.sort(key=lambda l: (-l.voix, l.candidature.nom.lower()))

    rang_precedent, voix_precedentes = 0, None
    for position, ligne in enumerate(lignes, start=1):
        if ligne.voix != voix_precedentes:
            rang_precedent, voix_precedentes = position, ligne.voix
        ligne.rang = rang_precedent

    gagnantes = []
    if lignes and lignes[0].voix > 0:
        gagnantes = [l for l in lignes if l.voix == lignes[0].voix]
        for ligne in gagnantes:
            ligne.est_gagnante = True

    return Resultats(
        election=election, inscrits=inscrits, votants=votants, bulletins=bulletins,
        blancs=blancs, exprimes=exprimes, lignes=lignes, gagnantes=gagnantes,
    )
