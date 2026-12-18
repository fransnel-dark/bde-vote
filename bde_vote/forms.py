"""Outils de formulaires partagés : rendu Bootstrap 5 de tous les formulaires."""
from django import forms
from django.forms.renderers import TemplatesSetting


class RenduBootstrap(TemplatesSetting):
    """Rend `{{ form }}` et `{{ champ.as_field_group }}` avec des gabarits Bootstrap."""

    form_template_name = "forms/formulaire.html"
    field_template_name = "forms/champ.html"


class DateHeureLocaleInput(forms.DateTimeInput):
    """Sélecteur date + heure natif du navigateur (adapté aux smartphones)."""

    input_type = "datetime-local"

    def __init__(self, attrs=None):
        super().__init__(attrs=attrs, format="%Y-%m-%dT%H:%M")


class BootstrapMixin:
    """Ajoute les classes CSS Bootstrap aux widgets et marque les champs en erreur."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in self.fields.values():
            widget = champ.widget
            if isinstance(widget, forms.HiddenInput):
                continue
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
                classe = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                classe = "form-select"
            else:
                classe = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {classe}".strip()

    def full_clean(self):
        super().full_clean()
        for nom in self.errors:
            if nom in self.fields:
                widget = self.fields[nom].widget
                if "is-invalid" not in widget.attrs.get("class", ""):
                    widget.attrs["class"] = f"{widget.attrs.get('class', '')} is-invalid".strip()
