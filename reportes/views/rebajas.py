"""Reporte de descuentos: ventas por mayor y precios rebajados en la caja."""

import datetime
from decimal import Decimal

from django.core.paginator import Paginator
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.utils import timezone

from caja.models import DetalleVenta, Venta
from nucleo.decoradores import solo_administrador

CERO = Decimal('0.00')


def _fecha(texto, por_defecto):
    try:
        return datetime.date.fromisoformat(texto)
    except (TypeError, ValueError):
        return por_defecto


@solo_administrador
def reporte_rebajas(request):
    """
    Cuánto se dejó de cobrar frente al precio normal: por ventas por mayor y por rebajas
    hechas en la caja (con su motivo y quién las hizo). Solo cuenta ventas no anuladas.
    """
    hoy = timezone.localdate()
    fecha_inicio = _fecha(request.GET.get('fecha_inicio'), hoy.replace(day=1))
    fecha_fin = _fecha(request.GET.get('fecha_fin'), hoy)
    tipo = request.GET.get('tipo', '')

    descuento = ExpressionWrapper(
        (F('precio_lista') - F('precio_unitario')) * F('cantidad'),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    lineas = (
        DetalleVenta.objects.filter(
            venta__estado=Venta.Estado.COMPLETADA,
            venta__fecha_creacion__date__gte=fecha_inicio,
            venta__fecha_creacion__date__lte=fecha_fin,
            tipo_precio__in=[DetalleVenta.TipoPrecio.MAYOR, DetalleVenta.TipoPrecio.REBAJA],
        )
        .select_related('venta', 'venta__cajero', 'producto')
        .annotate(descuento_total=descuento)
        .order_by('-venta__fecha_creacion')
    )
    rebajas = lineas.filter(tipo_precio=DetalleVenta.TipoPrecio.REBAJA)

    def total(qs):
        return qs.aggregate(t=Coalesce(Sum('descuento_total'), CERO))['t']

    resumen = {
        'rebajas': total(rebajas),
        'por_mayor': total(lineas.filter(tipo_precio=DetalleVenta.TipoPrecio.MAYOR)),
        'unidades_rebajadas': rebajas.aggregate(u=Coalesce(Sum('cantidad'), 0))['u'],
    }
    motivos = dict(DetalleVenta.MotivoRebaja.choices)
    por_motivo = [
        {'motivo': motivos.get(f['motivo_rebaja'], 'Sin motivo'), 'unidades': f['unidades'], 'total': f['total']}
        for f in rebajas.values('motivo_rebaja')
        .annotate(total=Coalesce(Sum('descuento_total'), CERO), unidades=Sum('cantidad'))
        .order_by('-total')
    ]
    por_cajero = list(
        rebajas.values('venta__cajero__first_name', 'venta__cajero__last_name', 'venta__cajero__username')
        .annotate(total=Coalesce(Sum('descuento_total'), CERO), unidades=Sum('cantidad'))
        .order_by('-total')
    )

    if tipo in (DetalleVenta.TipoPrecio.MAYOR, DetalleVenta.TipoPrecio.REBAJA):
        lineas = lineas.filter(tipo_precio=tipo)

    return render(request, 'reportes/reporte_rebajas.html', {
        'page_obj': Paginator(lineas, 30).get_page(request.GET.get('page')),
        'fecha_inicio': fecha_inicio.isoformat(),
        'fecha_fin': fecha_fin.isoformat(),
        'tipo': tipo,
        'resumen': resumen,
        'por_motivo': por_motivo,
        'por_cajero': por_cajero,
    })
