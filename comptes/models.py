from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


def normaliser_matricule(matricule):
    return (matricule or "").strip().upper()


class UtilisateurManager(BaseUserManager):
    use_in_migrations = True

    def _creer(self, matricule, password, **champs):
        matricule = normaliser_matricule(matricule)
        if not matricule:
            raise ValueError("Le matricule est obligatoire.")
        champs["email"] = self.normalize_email(champs.get("email", ""))
        utilisateur = self.model(matricule=matricule, **champs)
        if password:
            utilisateur.set_password(password)
        else:
            utilisateur.set_unusable_password()
        utilisateur.save(using=self._db)
        return utilisateur

    def create_user(self, matricule, password=None, **champs):
        champs.setdefault("is_staff", False)
        champs.setdefault("is_superuser", False)
        champs.setdefault("role", Utilisateur.Role.ETUDIANT)
        return self._creer(matricule, password, **champs)

    def create_superuser(self, matricule, password=None, **champs):
        champs.setdefault("is_staff", True)
        champs.setdefault("is_superuser", True)
        champs.setdefault("role", Utilisateur.Role.ADMIN)
        if not champs["is_staff"] or not champs["is_superuser"]:
            raise ValueError("Un super-utilisateur doit avoir is_staff=True et is_superuser=True.")
        return self._creer(matricule, password, **champs)

    def get_by_natural_key(self, matricule):
        return self.get(matricule__iexact=normaliser_matricule(matricule))


class Utilisateur(AbstractUser):
    """Compte de connexion : administrateur, directeur de campagne ou étudiant.

    La connexion se fait avec le matricule. Le nom et le prénom utilisent les champs
    `last_name` et `first_name` hérités de Django.
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrateur"
        DIRECTEUR = "directeur", "Directeur de campagne"
        ETUDIANT = "etudiant", "Étudiant"

    username = None
    matricule = models.CharField("matricule", max_length=30, unique=True)
    email = models.EmailField("e-mail", blank=True)
    filiere = models.CharField("filière", max_length=120, blank=True)
    role = models.CharField("rôle", max_length=20, choices=Role.choices, default=Role.ETUDIANT)
    mot_de_passe_provisoire = models.BooleanField(
        "mot de passe provisoire",
        default=False,
        help_text="Si coché, l'utilisateur doit changer son mot de passe à la prochaine connexion.",
    )

    USERNAME_FIELD = "matricule"
    REQUIRED_FIELDS = ["last_name", "first_name", "email"]

    objects = UtilisateurManager()

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        ordering = ["last_name", "first_name"]

    def __str__(self):
        nom = self.get_full_name()
        return f"{nom} ({self.matricule})" if nom else self.matricule

    def save(self, *args, **kwargs):
        self.matricule = normaliser_matricule(self.matricule)
        super().save(*args, **kwargs)

    def get_full_name(self):
        return " ".join(p for p in [self.first_name, self.last_name.upper() if self.last_name else ""] if p)

    @property
    def est_admin(self):
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def est_directeur(self):
        return self.role == self.Role.DIRECTEUR
