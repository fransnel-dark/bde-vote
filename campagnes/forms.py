from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from bde_vote.forms import BootstrapMixin
from comptes.models import Utilisateur, normaliser_matricule

from .models import AxeProgramme, Candidature, MembreListe, Programme


def _nom_deja_pris(election, nom, exclure_pk=None):
    qs = Candidature.objects.filter(election=election, nom__iexact=nom.strip())
    if exclure_pk:
        qs = qs.exclude(pk=exclure_pk)
    return qs.exists()


class NouvelleCandidatureForm(BootstrapMixin, forms.Form):
    """Enregistrement d'une liste par l'administration, avec le compte de son Directeur de campagne."""

    nom = forms.CharField(label="Nom de la liste", max_length=120)
    directeur_matricule = forms.CharField(
        label="Matricule du Directeur de campagne", max_length=30,
        help_text="Si un compte existe déjà avec ce matricule (étudiant importé), il devient Directeur de campagne.",
    )
    directeur_nom = forms.CharField(label="Nom", max_length=150)
    directeur_prenom = forms.CharField(label="Prénom", max_length=150, required=False)
    directeur_email = forms.EmailField(label="E-mail", required=False)

    def __init__(self, *args, election, **kwargs):
        self.election = election
        super().__init__(*args, **kwargs)

    def clean_nom(self):
        nom = self.cleaned_data["nom"].strip()
        if _nom_deja_pris(self.election, nom):
            raise forms.ValidationError("Une liste porte déjà ce nom pour cette élection.")
        return nom

    def clean_directeur_matricule(self):
        matricule = normaliser_matricule(self.cleaned_data["directeur_matricule"])
        existant = Utilisateur.objects.filter(matricule=matricule).first()
        if existant and existant.est_admin:
            raise forms.ValidationError("Ce matricule appartient à un administrateur.")
        if existant and Candidature.objects.filter(election=self.election, directeur=existant).exists():
            raise forms.ValidationError("Cette personne dirige déjà une liste pour cette élection.")
        return matricule


class FicheCandidatureForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Candidature
        fields = ["nom", "slogan", "logo"]
        widgets = {"logo": forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg,image/webp"})}
        help_texts = {"logo": "Image PNG, JPEG ou WebP, 2 Mo maximum. Idéalement carrée."}

    def clean_nom(self):
        nom = self.cleaned_data["nom"].strip()
        if _nom_deja_pris(self.instance.election, nom, exclure_pk=self.instance.pk):
            raise forms.ValidationError("Une autre liste porte déjà ce nom pour cette élection.")
        return nom


class FormsetBootstrap(BaseInlineFormSet):
    def add_fields(self, form, index):
        super().add_fields(form, index)
        if "DELETE" in form.fields:
            form.fields["DELETE"].widget.attrs["class"] = "form-check-input"
            form.fields["DELETE"].label = "Supprimer"


class MembreForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = MembreListe
        fields = ["prenom", "nom", "poste", "filiere"]
        widgets = {"poste": forms.TextInput(attrs={"list": "postes-suggeres"})}


MembreFormSet = inlineformset_factory(
    Candidature, MembreListe, form=MembreForm, formset=FormsetBootstrap, extra=0, can_delete=True, max_num=20, validate_max=True,
)


class ProgrammeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Programme
        fields = ["resume", "document"]
        widgets = {
            "resume": forms.Textarea(attrs={"rows": 6, "placeholder": "Présentez votre projet en quelques lignes."}),
            "document": forms.ClearableFileInput(attrs={"accept": "application/pdf"}),
        }
        help_texts = {"document": "Programme détaillé au format PDF (facultatif, 5 Mo maximum)."}


class AxeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = AxeProgramme
        fields = ["titre", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


AxeFormSet = inlineformset_factory(
    Programme, AxeProgramme, form=AxeForm, formset=FormsetBootstrap, extra=0, can_delete=True, max_num=12, validate_max=True,
)


class DecisionForm(BootstrapMixin, forms.Form):
    VALIDER, CORRIGER, REJETER = "valider", "corriger", "rejeter"

    decision = forms.ChoiceField(
        label="Décision",
        choices=[(VALIDER, "Valider"), (CORRIGER, "Demander des corrections"), (REJETER, "Rejeter")],
        widget=forms.RadioSelect,
    )
    commentaire = forms.CharField(
        label="Commentaire pour le Directeur de campagne", required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Obligatoire pour une demande de corrections ou un rejet.",
    )

    def __init__(self, *args, rejet_possible=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not rejet_possible:
            self.fields["decision"].choices = self.fields["decision"].choices[:2]

    def clean(self):
        donnees = super().clean()
        if donnees.get("decision") in {self.CORRIGER, self.REJETER} and not donnees.get("commentaire", "").strip():
            self.add_error("commentaire", "Expliquez ce qui doit être corrigé ou le motif du rejet.")
        return donnees
