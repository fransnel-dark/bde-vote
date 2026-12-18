"""Petits utilitaires d'affichage partagés par les gabarits."""
from django import forms, template
from django.utils.html import format_html

register = template.Library()

COULEURS_ELECTION = {
    "preparation": "secondary",
    "ouvert": "success",
    "clos": "warning",
    "publie": "primary",
}

COULEURS_VALIDATION = {
    "brouillon": ("secondary", "bi-pencil"),
    "soumis": ("info", "bi-hourglass-split"),
    "a_corriger": ("warning", "bi-exclamation-triangle"),
    "valide": ("success", "bi-check-circle"),
    "rejete": ("danger", "bi-x-circle"),
}


@register.simple_tag
def badge_election(election):
    couleur = COULEURS_ELECTION.get(election.statut, "secondary")
    return format_html('<span class="badge rounded-pill text-bg-{}">{}</span>', couleur,
                       election.get_statut_display())


@register.simple_tag
def badge_validation(objet):
    couleur, icone = COULEURS_VALIDATION.get(objet.statut, ("secondary", "bi-circle"))
    return format_html(
        '<span class="badge rounded-pill text-bg-{}"><i class="bi {} me-1" aria-hidden="true"></i>{}</span>',
        couleur, icone, objet.get_statut_display(),
    )


@register.filter
def est_case_a_cocher(champ):
    return isinstance(champ.field.widget, forms.CheckboxInput)


@register.filter
def est_choix_radio(champ):
    return isinstance(champ.field.widget, forms.RadioSelect)


@register.filter
def largeur(valeur, maximum):
    """Largeur en % d'une barre, proportionnelle au maximum (format CSS avec point décimal)."""
    try:
        valeur, maximum = float(valeur), float(maximum)
    except (TypeError, ValueError):
        return "0"
    if maximum <= 0:
        return "0"
    return f"{min(100.0, 100.0 * valeur / maximum):.2f}"


@register.filter
def initiales(texte):
    mots = [m for m in str(texte).replace("-", " ").split() if m]
    return "".join(m[0] for m in mots[:2]).upper() or "?"
