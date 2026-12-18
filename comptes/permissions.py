"""Contrôles d'accès par rôle."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def admin_requis(vue):
    """Réserve une vue aux administrateurs."""

    @login_required
    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        if not request.user.est_admin:
            raise PermissionDenied("Réservé à l'administration.")
        return vue(request, *args, **kwargs)

    return enveloppe
