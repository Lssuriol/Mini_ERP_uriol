"""
URLs raíz del proyecto Mini ERP.

Cada módulo de negocio expone sus propias URLs bajo un prefijo dedicado.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from nucleo import pwa

urlpatterns = [
    # App instalable (PWA)
    path('manifest.webmanifest', pwa.manifest, name='manifest'),
    path('sw.js', pwa.service_worker, name='service_worker'),
    path('icono-<int:tamano>.png', pwa.icono, name='icono_app'),
    path('sin-conexion/', pwa.sin_conexion, name='sin_conexion'),

    path('admin/', admin.site.urls),

    path('', RedirectView.as_view(pattern_name='reportes:panel_principal', permanent=False)),

    path('usuarios/', include('usuarios.urls')),
    path('almacen/', include('almacen.urls')),
    path('caja/', include('caja.urls')),
    path('facturacion/', include('facturacion.urls')),
    path('reportes/', include('reportes.urls')),
    path('configuracion/', include('nucleo.urls')),
]

# Páginas de error propias (ver nucleo/errores.py)
handler400 = 'nucleo.errores.error_400'
handler403 = 'nucleo.errores.error_403'
handler404 = 'nucleo.errores.error_404'
handler500 = 'nucleo.errores.error_500'

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
