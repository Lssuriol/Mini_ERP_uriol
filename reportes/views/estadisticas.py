"""
Estadísticas de ventas por periodo, comparadas con el periodo anterior.

Todo se calcula para el periodo elegido (7, 30, 90 o 365 días) y se compara
con el periodo inmediatamente anterior del mismo largo. Así el dueño ve si el
negocio crece o cae, qué productos dejan ganancia y dónde tiene dinero parado.
"""

import json
from datetime import timedelta

from django.db.models import DecimalField, ExpressionWrapper, F, Q, Sum, Count
from django.db.models.functions import Coalesce, TruncMonth
from django.shortcuts import render
from django.utils import timezone

from almacen.models import Producto
from caja.models import DetalleVenta, Venta
from nucleo.decoradores import rol_requerido

from ..indicadores import comparar, resumen_periodo

ROLES_REPORTES = ('ADMINISTRADOR', 'CAJERO', 'INVENTARIO')

PERIODOS = [
    (7, 'Últimos 7 días'),
    (30, 'Últimos 30 días'),
    (90, 'Últimos 3 meses'),
    (365, 'Último año'),
]
MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']


def _como_numero(valor):
    return round(float(valor or 0), 2)


@rol_requerido(*ROLES_REPORTES)
def estadisticas_ventas(request):
    hoy = timezone.localdate()
    try:
        dias = int(request.GET.get('dias', 30))
    except ValueError:
        dias = 30
    if dias not in dict(PERIODOS):
        dias = 30

    desde = hoy - timedelta(days=dias - 1)
    anterior_hasta = desde - timedelta(days=1)
    anterior_desde = anterior_hasta - timedelta(days=dias - 1)

    actual = resumen_periodo(desde, hoy)
    anterior = resumen_periodo(anterior_desde, anterior_hasta)
    variaciones = comparar(actual, anterior)

    ventas_periodo = Venta.objects.filter(
        estado=Venta.Estado.COMPLETADA, fecha_creacion__date__gte=desde, fecha_creacion__date__lte=hoy,
    )
    detalles_periodo = DetalleVenta.objects.filter(venta__in=ventas_periodo)

    # ===== Tendencia: por día (hasta 3 meses) o por mes (último año) =====
    etiquetas_tendencia, datos_tendencia = [], []
    if dias <= 90:
        por_dia = {
            str(f['fecha_creacion__date']): f['total_dia']
            for f in ventas_periodo.values('fecha_creacion__date').annotate(total_dia=Sum('total'))
        }
        for i in range(dias - 1, -1, -1):
            dia = hoy - timedelta(days=i)
            etiquetas_tendencia.append(dia.strftime('%d/%m'))
            datos_tendencia.append(_como_numero(por_dia.get(str(dia))))
    else:
        por_mes = (
            ventas_periodo.annotate(mes=TruncMonth('fecha_creacion'))
            .values('mes').annotate(total_mes=Sum('total')).order_by('mes')
        )
        for fila in por_mes:
            etiquetas_tendencia.append(f"{MESES[fila['mes'].month - 1]} {fila['mes'].year}")
            datos_tendencia.append(_como_numero(fila['total_mes']))

    # ===== Formas de pago =====
    nombres_pago = dict(Venta.MetodoPago.choices)
    ventas_por_metodo_pago = [
        {
            'nombre': nombres_pago.get(m['metodo_pago'], m['metodo_pago']),
            'cantidad': m['cantidad'],
            'total': m['total'],
        }
        for m in ventas_periodo.values('metodo_pago')
        .annotate(total=Sum('total'), cantidad=Count('id')).order_by('-total')
    ]

    # ===== Categorías =====
    ventas_por_categoria = [
        {'nombre': c['producto__categoria__nombre'] or 'Sin categoría', 'monto': c['monto']}
        for c in detalles_periodo.values('producto__categoria__nombre')
        .annotate(monto=Sum('subtotal_linea')).order_by('-monto')
    ]

    # ===== Productos más vendidos, con su ganancia =====
    costo_linea = ExpressionWrapper(
        F('cantidad') * F('producto__precio_compra'), output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    productos_mas_vendidos = list(
        detalles_periodo
        .values('producto__nombre', 'producto__variante', 'producto__categoria__nombre')
        .annotate(unidades_vendidas=Sum('cantidad'), monto_total=Sum('subtotal_linea'), costo=Sum(costo_linea))
        .order_by('-unidades_vendidas')[:10]
    )
    for p in productos_mas_vendidos:
        p['nombre'] = (
            f"{p['producto__nombre']} ({p['producto__variante']})" if p['producto__variante'] else p['producto__nombre']
        )
        p['ganancia'] = (p['monto_total'] or 0) - (p['costo'] or 0)
        p['margen'] = round(float(p['ganancia'] / p['monto_total'] * 100), 1) if p['monto_total'] else None

    # ===== Productos que no se venden y dinero parado en ellos =====
    productos_menos_vendidos = (
        Producto.objects.filter(activo=True)
        .select_related('categoria')
        .annotate(unidades_vendidas=Coalesce(Sum(
            'detalles_venta__cantidad',
            filter=Q(
                detalles_venta__venta__estado=Venta.Estado.COMPLETADA,
                detalles_venta__venta__fecha_creacion__date__gte=desde,
            ),
        ), 0))
        .annotate(dinero_parado=ExpressionWrapper(
            F('stock_actual') * F('precio_compra'), output_field=DecimalField(max_digits=12, decimal_places=2),
        ))
        .order_by('unidades_vendidas', '-dinero_parado', 'nombre')[:10]
    )
    vendidos_en_periodo = detalles_periodo.values('producto_id')
    sin_ventas = Producto.objects.filter(activo=True, stock_actual__gt=0).exclude(
        id__in=vendidos_en_periodo,
    ).aggregate(
        cantidad=Count('id', distinct=True),
        dinero=Sum(F('stock_actual') * F('precio_compra'), output_field=DecimalField(max_digits=14, decimal_places=2)),
    )

    # ===== Anulaciones del periodo =====
    anuladas = Venta.objects.filter(
        estado=Venta.Estado.ANULADA, fecha_creacion__date__gte=desde, fecha_creacion__date__lte=hoy,
    ).aggregate(total=Sum('total'), cantidad=Count('id'))
    total_anulado = anuladas['total'] or 0
    porcentaje_anulado = (
        round(float(total_anulado) / (float(actual['total']) + float(total_anulado)) * 100, 1)
        if (actual['total'] or total_anulado) else 0
    )

    contexto = {
        'periodos': PERIODOS,
        'dias': dias,
        'nombre_periodo': dict(PERIODOS)[dias].lower(),
        'desde': desde,
        'hasta': hoy,
        'actual': actual,
        'anterior': anterior,
        'variaciones': variaciones,
        'productos_mas_vendidos': productos_mas_vendidos,
        'productos_menos_vendidos': productos_menos_vendidos,
        'sin_ventas_cantidad': sin_ventas['cantidad'] or 0,
        'sin_ventas_dinero': sin_ventas['dinero'] or 0,
        'ventas_por_metodo_pago': ventas_por_metodo_pago,
        'total_anulado': total_anulado,
        'cantidad_anuladas': anuladas['cantidad'] or 0,
        'porcentaje_anulado': porcentaje_anulado,
        'grafico_tendencia_etiquetas': json.dumps(etiquetas_tendencia),
        'grafico_tendencia_datos': json.dumps(datos_tendencia),
        'grafico_metodo_etiquetas': json.dumps([m['nombre'] for m in ventas_por_metodo_pago]),
        'grafico_metodo_datos': json.dumps([_como_numero(m['total']) for m in ventas_por_metodo_pago]),
        'grafico_cat_etiquetas': json.dumps([c['nombre'] for c in ventas_por_categoria]),
        'grafico_cat_datos': json.dumps([_como_numero(c['monto']) for c in ventas_por_categoria]),
        'grafico_top_nombres': json.dumps([p['nombre'] for p in productos_mas_vendidos]),
        'grafico_top_unidades': json.dumps([p['unidades_vendidas'] for p in productos_mas_vendidos]),
    }
    return render(request, 'reportes/estadisticas_ventas.html', contexto)
