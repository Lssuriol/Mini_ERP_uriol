"""Vistas de la app núcleo."""

from django.contrib import messages
from django.shortcuts import redirect, render

from .decoradores import solo_administrador
from .forms import FormularioEmpresa
from .models import Empresa


@solo_administrador
def datos_empresa(request):
    """Permite al Administrador personalizar los datos de su empresa."""
    empresa = Empresa.actual()
    formulario = FormularioEmpresa(request.POST or None, request.FILES or None, instance=empresa)

    if request.method == 'POST' and formulario.is_valid():
        formulario.save()
        messages.success(request, 'Los datos de la empresa se actualizaron correctamente.')
        return redirect('nucleo:datos_empresa')

    return render(request, 'nucleo/datos_empresa.html', {'formulario': formulario, 'empresa': empresa})
