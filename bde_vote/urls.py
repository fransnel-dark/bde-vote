from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from . import views

admin.site.site_header = f"BDE-Vote {settings.ETABLISSEMENT['sigle']} — administration technique"
admin.site.site_title = "BDE-Vote"

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("decouvrir/", views.vitrine, name="vitrine"),
    path("comptes/", include("comptes.urls")),
    path("elections/", include("elections.urls")),
    path("campagnes/", include("campagnes.urls")),
    path("vote/", include("vote.urls")),
    path("resultats/", include("resultats.urls")),
    path("django-admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
