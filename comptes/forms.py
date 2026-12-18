from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm

from bde_vote.forms import BootstrapMixin

from .models import normaliser_matricule


class ConnexionForm(BootstrapMixin, AuthenticationForm):
    error_messages = {
        "invalid_login": "Matricule ou mot de passe incorrect.",
        "inactive": "Ce compte est désactivé.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Matricule"
        self.fields["username"].widget.attrs.update({"autocapitalize": "characters", "placeholder": "Ex. : ETU2026001"})

    def clean_username(self):
        return normaliser_matricule(self.cleaned_data.get("username"))


class ChangementMotDePasseForm(BootstrapMixin, PasswordChangeForm):
    pass


class ReinitialisationMotDePasseForm(BootstrapMixin, PasswordResetForm):
    pass


class NouveauMotDePasseForm(BootstrapMixin, SetPasswordForm):
    pass


class ImportEtudiantsForm(BootstrapMixin, forms.Form):
    fichier = forms.FileField(
        label="Fichier des étudiants",
        help_text=(
            "Format <strong>.csv</strong> (séparateur ; ou ,) ou <strong>.xlsx</strong>. "
            "Première ligne = en-têtes : <code>matricule</code>, <code>nom</code>, "
            "<code>prenom</code>, <code>email</code>, <code>filiere</code>. 5 Mo maximum."
        ),
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,.xlsx,.txt"}),
    )
