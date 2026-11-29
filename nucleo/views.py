"""Vistas de la app núcleo."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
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


@login_required
def manual_uso(request):
    """Manual de uso del sistema, para todos los usuarios."""
    return render(request, 'nucleo/manual.html', {'empresa': Empresa.actual()})


@solo_administrador
def guia_facturacion(request):
    """Abre en el navegador la guía PDF para activar boletas y facturas electrónicas."""
    ruta = settings.BASE_DIR / 'docs' / 'facturacion_electronica_sunat.pdf'
    if not ruta.exists():
        raise Http404('La guía no está disponible.')
    return FileResponse(
        open(ruta, 'rb'), content_type='application/pdf',
        filename='guia_facturacion_electronica.pdf', as_attachment=False,
    )


@solo_administrador
def vista_previa_errores(request, clave=None):
    """Permite al administrador ver cómo se ven las páginas de error, aun con DEBUG=True."""
    from .errores import ERRORES, pagina_error

    if clave is None:
        errores = [{'clave': c, 'codigo': e['codigo'], 'titulo': e['titulo']} for c, e in ERRORES.items()]
        return render(request, 'errores/vista_previa.html', {'errores': errores})
    if clave not in ERRORES:
        raise Http404('Ese error no existe.')
    return pagina_error(request, clave)
