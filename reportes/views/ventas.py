"""Reportes de ventas diarias y estadísticas generales del minimarket."""

import datetime
import json
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Count, Sum, F, Q
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.utils import timezone

from almacen.models import Producto
from caja.models import DetalleVenta, Venta
from nucleo.decoradores import rol_requerido

ROLES_REPORTES = ('ADMINISTRADOR', 'CAJERO', 'INVENTARIO')


@rol_requerido(*ROLES_REPORTES)
def ventas_por_fecha(request):
    """
    Reporte de ventas en un rango de fechas.
    """
    hoy = timezone.localdate()
    fecha_inicio_str = request.GET.get('fecha_inicio', hoy.isoformat())
    fecha_fin_str = request.GET.get('fecha_fin', hoy.isoformat())
    
    try:
        fecha_inicio = datetime.date.fromisoformat(fecha_inicio_str)
        fecha_fin = datetime.date.fromisoformat(fecha_fin_str)
    except ValueError:
        fecha_inicio = hoy
        fecha_fin = hoy
        fecha_inicio_str = fecha_inicio.isoformat()
        fecha_fin_str = fecha_fin.isoformat()

    ventas_rango = (
        Venta.objects.filter(
            fecha_creacion__date__gte=fecha_inicio,
            fecha_creacion__date__lte=fecha_fin
        )
        .select_related('cajero')
        .prefetch_related('detalles__producto')
        .order_by('-fecha_creacion')
    )

    resumen = ventas_rango.filter(estado=Venta.Estado.COMPLETADA).aggregate(
        total_vendido=Sum('total'),
        total_ventas=Count('id'),
    )

    page_obj = Paginator(ventas_rango, 20).get_page(request.GET.get('page'))

    contexto = {
        'page_obj': page_obj,
        'fecha_inicio': fecha_inicio_str,
        'fecha_fin': fecha_fin_str,
        'total_vendido': resumen['total_vendido'] or 0,
        'total_ventas': resumen['total_ventas'] or 0,
    }
    return render(request, 'reportes/ventas_diarias.html', contexto)
