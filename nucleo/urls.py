"""URLs de la app núcleo: configuración general del sistema."""

from django.urls import path

from . import views

app_name = 'nucleo'

urlpatterns = [
    path('empresa/', views.datos_empresa, name='datos_empresa'),
    path('ayuda/manual/', views.manual_uso, name='manual_uso'),
    path('ayuda/guia-facturacion-electronica/', views.guia_facturacion, name='guia_facturacion'),
    path('errores/', views.vista_previa_errores, name='vista_previa_errores'),
    path('errores/<slug:clave>/', views.vista_previa_errores, name='vista_previa_error'),
]
