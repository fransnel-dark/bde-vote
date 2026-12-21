#!/usr/bin/env bash
# Construction de l'application sur Render (voir render.yaml).
set -o errexit

pip install -r requirements-production.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
# Crée le compte administrateur si DJANGO_ADMIN_MATRICULE et DJANGO_ADMIN_MOT_DE_PASSE sont définis.
python manage.py creer_admin
# Charge la démonstration si DEMO_MOT_DE_PASSE est défini et qu'elle n'existe pas encore.
# Si elle existe déjà, ses comptes reprennent le mot de passe DEMO_MOT_DE_PASSE du moment.
# Un échec ici ne doit jamais bloquer la mise en ligne.
python manage.py peupler_demo --si-absente || echo "Attention : démonstration non chargée."
