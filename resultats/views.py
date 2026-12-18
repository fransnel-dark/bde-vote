import csv
import io

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.text import slugify

from comptes.permissions import admin_requis
from elections.views import election_visible_ou_404

from .services import calculer_resultats


def _election_si_resultats_visibles(request, pk):
    """Aucun résultat n'est visible avant la clôture ; les électeurs attendent la publication."""
    election = election_visible_ou_404(request.user, pk)
    visible = election.resultats_disponibles if request.user.est_admin else election.resultats_publies
    if not visible:
        messages.info(request, "Aucun résultat n'est disponible avant la clôture du vote"
                      + ("." if request.user.est_admin else " et la publication des résultats."))
        return election, False
    return election, True


@login_required
def resultats(request, election_pk):
    election, visible = _election_si_resultats_visibles(request, election_pk)
    if not visible:
        return redirect("elections:detail", pk=election.pk)
    return render(request, "resultats/resultats.html", {
        "election": election, "r": calculer_resultats(election),
    })


@admin_requis
def proces_verbal(request, election_pk):
    election, visible = _election_si_resultats_visibles(request, election_pk)
    if not visible:
        return redirect("elections:gestion", pk=election.pk)
    return render(request, "resultats/proces_verbal.html", {
        "election": election, "r": calculer_resultats(election), "edite_le": timezone.now(),
    })


def _nom_fichier(election, extension):
    return f"resultats-{slugify(election.titre)}-{election.annee_universitaire}.{extension}"


def _tableau(r):
    entetes = ["Rang", "Liste", "Voix", "% des exprimés", "% des votants"]
    lignes = [
        [l.rang, l.candidature.nom, l.voix, l.pourcentage_exprimes, l.pourcentage_votants] for l in r.lignes
    ]
    synthese = [
        ["Inscrits", r.inscrits],
        ["Votants", r.votants],
        ["Participation (%)", r.participation],
        ["Bulletins blancs", r.blancs],
        ["Suffrages exprimés", r.exprimes],
    ]
    return entetes, lignes, synthese


@admin_requis
def export_csv(request, election_pk):
    election, visible = _election_si_resultats_visibles(request, election_pk)
    if not visible:
        return redirect("elections:gestion", pk=election.pk)
    r = calculer_resultats(election)
    entetes, lignes, synthese = _tableau(r)
    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = f'attachment; filename="{_nom_fichier(election, "csv")}"'
    reponse.write("﻿")
    ecrivain = csv.writer(reponse, delimiter=";")
    ecrivain.writerow([str(election)])
    ecrivain.writerows(synthese)
    ecrivain.writerow([])
    ecrivain.writerow(entetes)
    ecrivain.writerows(lignes)
    return reponse


@admin_requis
def export_xlsx(request, election_pk):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    election, visible = _election_si_resultats_visibles(request, election_pk)
    if not visible:
        return redirect("elections:gestion", pk=election.pk)
    r = calculer_resultats(election)
    entetes, lignes, synthese = _tableau(r)

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Résultats"
    feuille.append([str(election)])
    feuille["A1"].font = Font(bold=True, size=14)
    feuille.append([f"Édité le {timezone.localtime().strftime('%d/%m/%Y à %H:%M')}"])
    feuille.append([])
    for ligne in synthese:
        feuille.append(ligne)
        feuille.cell(row=feuille.max_row, column=1).font = Font(bold=True)
    feuille.append([])
    feuille.append(entetes)
    for cellule in feuille[feuille.max_row]:
        cellule.font = Font(bold=True, color="FFFFFF")
        cellule.fill = PatternFill("solid", fgColor="1F3A5F")
        cellule.alignment = Alignment(horizontal="center")
    for ligne in lignes:
        feuille.append(ligne)
    for colonne, largeur in zip("ABCDE", (22, 40, 10, 16, 16)):
        feuille.column_dimensions[colonne].width = largeur

    tampon = io.BytesIO()
    classeur.save(tampon)
    reponse = HttpResponse(
        tampon.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    reponse["Content-Disposition"] = f'attachment; filename="{_nom_fichier(election, "xlsx")}"'
    return reponse
