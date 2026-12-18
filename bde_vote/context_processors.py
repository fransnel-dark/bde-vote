from django.conf import settings


def etablissement(request):
    """Rend l'identité de l'établissement (nom, logo, slogan…) disponible dans tous les gabarits."""
    return {"etablissement": settings.ETABLISSEMENT}
