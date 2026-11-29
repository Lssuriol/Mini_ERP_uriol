"""Vistas del historial de movimientos de inventario y registro manual."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render

from nucleo.decoradores import rol_requerido

from ..forms import FormularioMovimientoManual
from ..models import MovimientoInventario, Producto
from ..servicios import registrar_movimiento

ROLES_ALMACEN = ('ADMINISTRADOR', 'INVENTARIO')


@rol_requerido(*ROLES_ALMACEN)
def lista_movimientos(request):
    """
    Historial de movimientos de inventario.

    Se usa select_related('producto', 'usuario') para traer en una sola
    consulta los datos relacionados y evitar el problema N+1 al listar.
    """
    movimientos = MovimientoInventario.objects.select_related('producto', 'usuario', 'lote')
    page_obj = Paginator(movimientos, 20).get_page(request.GET.get('page'))
    return render(request, 'almacen/lista_movimientos.html', {'page_obj': page_obj})


@rol_requerido(*ROLES_ALMACEN)
def registrar_movimiento_manual(request):
    """Registra manualmente una entrada de mercadería, ajuste o merma."""
    if request.method == 'POST':
        formulario = FormularioMovimientoManual(request.POST)
        if formulario.is_valid():
            try:
                registrar_movimiento(
                    producto=formulario.cleaned_data['producto'],
                    tipo_movimiento=formulario.cleaned_data['tipo_movimiento'],
                    cantidad=formulario.cleaned_data['cantidad'],
                    usuario=request.user,
                    motivo=formulario.cleaned_data['motivo'],
                    numero_lote=formulario.cleaned_data.get('numero_lote', ''),
                    fecha_vencimiento=formulario.cleaned_data.get('fecha_vencimiento'),
                )
                messages.success(request, 'Stock actualizado.')
                return redirect('almacen:lista_movimientos')
            except ValidationError as error:
                messages.error(request, error.message if hasattr(error, 'message') else str(error))
    else:
        # Desde Productos se puede llegar con el producto ya elegido (?producto=ID)
        inicial = {'tipo_movimiento': MovimientoInventario.TipoMovimiento.ENTRADA}
        producto_id = request.GET.get('producto', '')
        if producto_id.isdigit() and Producto.objects.filter(pk=producto_id, activo=True).exists():
            inicial['producto'] = producto_id
        formulario = FormularioMovimientoManual(initial=inicial)

    # Producto ya elegido (por enlace o tras un error) para mostrarlo seleccionado
    producto_elegido = None
    valor = formulario['producto'].value()
    if valor and str(valor).isdigit():
        p = Producto.objects.filter(pk=valor).first()
        if p:
            producto_elegido = {'id': p.id, 'nombre': p.nombre_completo, 'codigo': p.codigo, 'stock_actual': p.stock_actual}

    contexto = {'formulario': formulario, 'producto_elegido': producto_elegido}
    return render(request, 'almacen/formulario_movimiento.html', contexto)
