"""Vistas de la app núcleo."""

from django.contrib import messages
from django.shortcuts import redirect, render

from .decoradores import solo_administrador
from .forms import FormularioEmpresa
from .models import Empresa
from .rubros import RUBROS


# (nombre, color principal, color de botones)
PALETAS = [
    ('Azul noche', '#10243e', '#c8791a'),
    ('Verde bosque', '#14532d', '#16a34a'),
    ('Morado', '#3b0764', '#db2777'),
    ('Rojo vino', '#7f1d1d', '#ea580c'),
    ('Grafito', '#1f2937', '#2563eb'),
    ('Turquesa', '#134e4a', '#0d9488'),
]


@solo_administrador
def datos_empresa(request):
    """Permite al Administrador personalizar los datos de su empresa."""
    empresa = Empresa.actual()
    formulario = FormularioEmpresa(request.POST or None, request.FILES or None, instance=empresa)

    if request.method == 'POST' and formulario.is_valid():
        formulario.save()
        messages.success(request, 'Configuración guardada.')
        return redirect('nucleo:datos_empresa')

    presets = {
        clave: {k: datos[k] for k in ('usa_vencimientos', 'usa_variantes', 'usa_busqueda_alimentos', 'etiqueta_variante')}
        for clave, datos in RUBROS.items()
    }
    contexto = {
        'formulario': formulario, 'empresa': empresa, 'presets_rubro': presets, 'paletas': PALETAS,
    }
    return render(request, 'nucleo/datos_empresa.html', contexto)
