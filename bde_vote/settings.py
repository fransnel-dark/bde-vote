"""Configuration du projet BDE-Vote.

Les valeurs sensibles ou propres à l'environnement sont lues dans les variables
d'environnement (ou dans un fichier .env à la racine du projet, voir .env.example).
DJANGO_ENV_FILE permet de lire un autre fichier, par ex. .env.supabase.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _charger_fichier_env(chemin):
    """Charge un fichier .env simple (CLE=valeur) sans dépendance externe."""
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, valeur = ligne.split("=", 1)
        os.environ.setdefault(cle.strip(), valeur.strip().strip('"').strip("'"))


_charger_fichier_env(BASE_DIR / os.environ.get("DJANGO_ENV_FILE", ".env"))


def env(cle, defaut=""):
    return os.environ.get(cle, defaut)


def env_bool(cle, defaut=False):
    return env(cle, "1" if defaut else "0").lower() in {"1", "true", "yes", "oui", "on"}


DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = env("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY doit être défini en production.")
    SECRET_KEY = "dev-uniquement-ne-pas-utiliser-en-production"

ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("DJANGO_CSRF_TRUSTED_ORIGINS").split(",") if o.strip()]
# Hébergement Render : l'adresse publique du service est fournie automatiquement.
if env("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(env("RENDER_EXTERNAL_HOSTNAME"))
    CSRF_TRUSTED_ORIGINS.append(f"https://{env('RENDER_EXTERNAL_HOSTNAME')}")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.forms",
    # Applications du projet
    "comptes",
    "elections",
    "campagnes",
    "vote",
    "resultats",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # sert les fichiers statiques en production
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "comptes.middleware.ChangementMotDePasseObligatoireMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "bde_vote.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "bde_vote.context_processors.etablissement",
            ],
        },
    },
]

FORM_RENDERER = "bde_vote.forms.RenduBootstrap"

WSGI_APPLICATION = "bde_vote.wsgi.application"

# --- Base de données -------------------------------------------------------
# SQLite par défaut pour le développement ; PostgreSQL ou MySQL en production.
DB_ENGINE = env("DB_ENGINE", "sqlite").lower()
if DB_ENGINE in {"postgresql", "postgres", "mysql"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql" if DB_ENGINE == "mysql" else "django.db.backends.postgresql",
            "NAME": env("DB_NAME", "bde_vote"),
            "USER": env("DB_USER", "bde_vote"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", "localhost"),
            "PORT": env("DB_PORT"),
            "ATOMIC_REQUESTS": True,
            "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
        }
    }
    if DB_ENGINE == "mysql":
        DATABASES["default"]["OPTIONS"] = {"charset": "utf8mb4"}
    elif env("DB_SSLMODE"):
        # Bases hébergées (Supabase, Render…) : connexion chiffrée, ex. DB_SSLMODE=require
        DATABASES["default"]["OPTIONS"] = {"sslmode": env("DB_SSLMODE")}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "ATOMIC_REQUESTS": True,
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Authentification ------------------------------------------------------
AUTH_USER_MODEL = "comptes.Utilisateur"
LOGIN_URL = "comptes:connexion"
LOGIN_REDIRECT_URL = "accueil"
LOGOUT_REDIRECT_URL = "comptes:connexion"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalisation --------------------------------------------------
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = env("DJANGO_TIME_ZONE", "Africa/Dakar")
USE_I18N = True
USE_TZ = True

# --- Fichiers statiques et téléversés -------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Fichiers publics (logos des listes)
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
# Fichiers privés (programmes PDF) : jamais servis directement, uniquement via une vue
# qui vérifie que le programme est validé ou que l'utilisateur y a droit.
PRIVATE_MEDIA_ROOT = BASE_DIR / "media_prive"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # En production, fichiers statiques compressés et versionnés (après collectstatic).
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# Stockage objet compatible S3 (Supabase Storage, AWS S3…) pour les hébergeurs dont le disque
# est effacé à chaque redémarrage (Render). Deux compartiments : un public pour les logos, un
# privé pour les programmes PDF (toujours servis par la vue qui vérifie les droits).
S3_ENDPOINT = env("S3_ENDPOINT")
if S3_ENDPOINT:
    _s3 = {
        "endpoint_url": S3_ENDPOINT,
        "access_key": env("S3_ACCESS_KEY_ID"),
        "secret_key": env("S3_SECRET_ACCESS_KEY"),
        "region_name": env("S3_REGION", "eu-central-1"),
        "addressing_style": "path",
        "signature_version": "s3v4",
        "file_overwrite": False,
        "default_acl": None,
    }
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            **_s3,
            "bucket_name": env("S3_BUCKET_PUBLIC", "logos"),
            "querystring_auth": False,
            # Supabase, sans https:// : <projet>.supabase.co/storage/v1/object/public/<compartiment>
            "custom_domain": env("S3_PUBLIC_DOMAIN") or None,
        },
    }
    STOCKAGE_PRIVE = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {**_s3, "bucket_name": env("S3_BUCKET_PRIVE", "programmes"), "querystring_auth": True},
    }
else:
    STOCKAGE_PRIVE = None

FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# --- Identité de l'établissement (marque blanche) ----------------------------
# Toute l'interface lit ces valeurs : pour équiper une autre école, il suffit de
# remplacer le logo dans static/img/ et de renseigner ces variables dans .env.
ETABLISSEMENT = {
    "nom": env("ETABLISSEMENT_NOM", "Dakar Institute of Technology"),
    "sigle": env("ETABLISSEMENT_SIGLE", "DIT"),
    "slogan": env("ETABLISSEMENT_SLOGAN", "Codez votre futur !"),
    "site": env("ETABLISSEMENT_SITE", "https://dit.sn"),
    "adresse": env("ETABLISSEMENT_ADRESSE", "Immeuble 46 – Cité Keur Gorgui, Dakar – Sénégal"),
    "email": env("ETABLISSEMENT_EMAIL", "info@dit.sn"),
    "logo": env("ETABLISSEMENT_LOGO", "img/logo-dit.png"),
    "icone": env("ETABLISSEMENT_ICONE", "img/icone-dit-192.png"),
    "icone_32": env("ETABLISSEMENT_ICONE_32", "img/icone-dit-32.png"),
}

# --- Démonstration ----------------------------------------------------------
# Sur le site en ligne, la démonstration (elections/demo.py) n'existe que si ce mot de passe
# privé est défini : tous les comptes de démonstration le reçoivent. Vide = pas de démonstration.
DEMO_MOT_DE_PASSE = env("DEMO_MOT_DE_PASSE")

# --- E-mails ---------------------------------------------------------------
if env("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "BDE-Vote <no-reply@example.org>")

# --- Sécurité --------------------------------------------------------------
SESSION_COOKIE_AGE = 4 * 60 * 60  # 4 heures
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    if env_bool("DJANGO_SECURE_SSL_REDIRECT", False):
        SECURE_SSL_REDIRECT = True
        SECURE_HSTS_SECONDS = 3600
    if env_bool("DJANGO_BEHIND_PROXY", False):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

import sys  # noqa: E402

if len(sys.argv) > 1 and sys.argv[1] == "test":
    # Hachage rapide pendant les tests uniquement.
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "danger"}
