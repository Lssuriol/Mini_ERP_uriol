"""Vistas de gestión de categorías de productos."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from nucleo.decoradores import rol_requerido
from nucleo.models import Empresa

from ..forms import FormularioCategoria
from ..models import Categoria

ROLES_ALMACEN = ('ADMINISTRADOR', 'INVENTARIO')


@rol_requerido(*ROLES_ALMACEN)
def lista_categorias(request):
    categorias = Categoria.objects.all()
    empresa = Empresa.actual()
    existentes = {c.nombre.lower() for c in categorias}
    sugeridas = [n for n, _ in empresa.datos_rubro['categorias'] if n.lower() not in existentes]
    contexto = {'categorias': categorias, 'categorias_sugeridas': sugeridas, 'empresa': empresa}
    return render(request, 'almacen/lista_categorias.html', contexto)


@rol_requerido(*ROLES_ALMACEN)
@require_POST
def crear_categorias_sugeridas(request):
    """Crea de un clic las categorías típicas del rubro del negocio."""
    creadas = 0
    for nombre, descripcion in Empresa.actual().datos_rubro['categorias']:
        if not Categoria.objects.filter(nombre__iexact=nombre).exists():
            Categoria.objects.create(nombre=nombre, descripcion=descripcion)
            creadas += 1
    messages.success(request, f'Se crearon {creadas} categorías.')
    return redirect('almacen:lista_categorias')


@rol_requerido(*ROLES_ALMACEN)
def crear_categoria(request):
    if request.method == 'POST':
        formulario = FormularioCategoria(request.POST)
        if formulario.is_valid():
            categoria = formulario.save()
            messages.success(request, f'Categoría "{categoria.nombre}" creada.')
            return redirect('almacen:lista_categorias')
    else:
        formulario = FormularioCategoria()

    return render(request, 'almacen/formulario_categoria.html', {'formulario': formulario, 'titulo': 'Nueva categoría'})


@rol_requerido(*ROLES_ALMACEN)
def editar_categoria(request, categoria_id):
    categoria = get_object_or_404(Categoria, pk=categoria_id)

    if request.method == 'POST':
        formulario = FormularioCategoria(request.POST, instance=categoria)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, f'Categoría "{categoria.nombre}" actualizada.')
            return redirect('almacen:lista_categorias')
    else:
        formulario = FormularioCategoria(instance=categoria)

    contexto = {'formulario': formulario, 'titulo': f'Editar categoría: {categoria.nombre}'}
    return render(request, 'almacen/formulario_categoria.html', contexto)
