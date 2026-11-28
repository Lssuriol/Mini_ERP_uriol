"""URLs de la app núcleo: configuración general del sistema."""

from django.urls import path

from . import views

app_name = 'nucleo'

urlpatterns = [
    path('empresa/', views.datos_empresa, name='datos_empresa'),
]
