"""Panel principal del ERP: resumen del día visible al iniciar sesión."""

import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Sum
from django.shortcuts import render
from django.utils import timezone

from almacen.models import Producto
from caja.models import DetalleVenta, Venta

from ..indicadores import comparar, resumen_periodo

DIAS_SEMANA = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
DIAS_CORTOS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']


@login_required
def panel_principal(request):
    """
    Resumen del día comparado con el mismo día de la semana pasada.

    Se compara contra el mismo día de la semana (y no contra ayer) porque la
    mayoría de negocios vende distinto según el día: un sábado se compara con
    otro sábado.
    """
    hoy = timezone.localdate()
    mismo_dia_semana_pasada = hoy - timedelta(days=7)

    resumen_hoy = resumen_periodo(hoy, hoy)
    resumen_anterior = resumen_periodo(mismo_dia_semana_pasada, mismo_dia_semana_pasada)
    variaciones = comparar(resumen_hoy, resumen_anterior)

    # --- Productos por reponer (en o bajo su stock mínimo) ---
    por_reponer = Producto.objects.select_related('categoria').filter(
        activo=True, stock_actual__lte=F('stock_minimo'),
    )
    cantidad_por_reponer = por_reponer.count()
    cantidad_agotados = por_reponer.filter(stock_actual=0).count()
    productos_stock_bajo = por_reponer.order_by('stock_actual', 'nombre')[:8]

    # --- Lo más vendido en los últimos 30 días (no histórico: refleja lo que se vende hoy) ---
    hace_30_dias = hoy - timedelta(days=29)
    productos_mas_vendidos = (
        DetalleVenta.objects.filter(
            venta__estado=Venta.Estado.COMPLETADA,
            venta__fecha_creacion__date__gte=hace_30_dias,
        )
        .values('producto__nombre', 'producto__variante')
        .annotate(unidades_vendidas=Sum('cantidad'), monto=Sum('subtotal_linea'))
        .order_by('-unidades_vendidas')[:5]
    )

    ultimas_ventas = (
        Venta.objects.select_related('cajero')
        .prefetch_related('detalles__producto')
        .order_by('-fecha_creacion')[:6]
    )

    # --- Ventas de los últimos 7 días (gráfico de barras) ---
    ventas_7_dias = (
        Venta.objects.filter(
            fecha_creacion__date__gte=hoy - timedelta(days=6),
            estado=Venta.Estado.COMPLETADA,
        )
        .values('fecha_creacion__date')
        .annotate(total_dia=Sum('total'), cantidad_dia=Count('id'))
    )
    por_fecha = {str(v['fecha_creacion__date']): v for v in ventas_7_dias}
    etiquetas_7d, datos_7d, cantidades_7d = [], [], []
    for i in range(6, -1, -1):
        dia = hoy - timedelta(days=i)
        fila = por_fecha.get(str(dia), {})
        etiquetas_7d.append(DIAS_CORTOS[dia.weekday()] + ' ' + dia.strftime('%d/%m'))
        datos_7d.append(round(float(fila.get('total_dia') or 0), 2))
        cantidades_7d.append(fila.get('cantidad_dia') or 0)

    contexto = {
        'hoy': resumen_hoy,
        'anterior': resumen_anterior,
        'variaciones': variaciones,
        'nombre_dia_comparado': DIAS_SEMANA[mismo_dia_semana_pasada.weekday()],
        'texto_comparacion': f'vs. {DIAS_SEMANA[mismo_dia_semana_pasada.weekday()]} pasado',
        'cantidad_por_reponer': cantidad_por_reponer,
        'cantidad_agotados': cantidad_agotados,
        'productos_stock_bajo': productos_stock_bajo,
        'productos_mas_vendidos': productos_mas_vendidos,
        'ultimas_ventas': ultimas_ventas,
        'grafico_7d_etiquetas': json.dumps(etiquetas_7d),
        'grafico_7d_datos': json.dumps(datos_7d),
        'grafico_7d_cantidades': json.dumps(cantidades_7d),
    }
    return render(request, 'reportes/panel_principal.html', contexto)
