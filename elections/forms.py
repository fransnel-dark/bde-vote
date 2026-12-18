from django import forms
from django.utils import timezone

from bde_vote.forms import BootstrapMixin, DateHeureLocaleInput

from .models import Election

CHAMPS_DATES = ["debut_campagne", "fin_campagne", "debut_vote", "fin_vote"]


def annee_universitaire_courante():
    aujourd_hui = timezone.localdate()
    debut = aujourd_hui.year if aujourd_hui.month >= 8 else aujourd_hui.year - 1
    return f"{debut}-{debut + 1}"


class ElectionForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Election
        fields = ["titre", "annee_universitaire", "description", *CHAMPS_DATES]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            **{champ: DateHeureLocaleInput() for champ in CHAMPS_DATES},
        }
        help_texts = {
            "debut_vote": "Le vote n'est possible qu'entre l'ouverture et la fermeture du scrutin.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in CHAMPS_DATES:
            self.fields[champ].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"]
        if not self.instance.pk:
            self.fields["titre"].initial = "Élection du Bureau des Étudiants"
            self.fields["annee_universitaire"].initial = annee_universitaire_courante()
            self.fields["annee_universitaire"].widget.attrs["placeholder"] = "2026-2027"
        elif self.instance.statut == Election.Statut.OUVERT:
            # Vote ouvert : seule la fermeture du scrutin peut encore être ajustée.
            for nom, champ in self.fields.items():
                if nom != "fin_vote":
                    champ.disabled = True
            self.fields["fin_vote"].help_text = "Le vote est ouvert : seule la fermeture du scrutin reste modifiable."


class FiltreElecteursForm(BootstrapMixin, forms.Form):
    q = forms.CharField(label="Recherche", required=False,
                        widget=forms.TextInput(attrs={"placeholder": "Matricule, nom ou prénom"}))
    filiere = forms.ChoiceField(label="Filière", required=False)
    a_vote = forms.ChoiceField(
        label="Émargement", required=False,
        choices=[("", "Tous"), ("oui", "A voté"), ("non", "N'a pas voté")],
    )

    def __init__(self, *args, filieres=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["filiere"].choices = [("", "Toutes")] + [(f, f) for f in filieres]
