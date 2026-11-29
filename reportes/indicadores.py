"""
Cálculos de indicadores compartidos por Inicio y Estadísticas.

Todos los indicadores se calculan para un rango de fechas y se comparan con
un periodo anterior del mismo largo, para saber si el negocio va mejor o peor.
"""

from decimal import Decimal

from django.db.models import Count, F, Sum

from caja.models import DetalleVenta, Venta


def _a_decimal(valor):
    return Decimal(str(valor or 0)).quantize(Decimal('0.01'))


def resumen_periodo(desde, hasta):
    """
    Totales de ventas completadas entre `desde` y `hasta` (fechas, ambas incluidas).

    Devuelve: total vendido, n° de ventas, venta promedio, costo de lo vendido,
    ganancia estimada y margen (% de lo vendido que queda como ganancia).
    """
    ventas = Venta.objects.filter(
        estado=Venta.Estado.COMPLETADA,
        fecha_creacion__date__gte=desde,
        fecha_creacion__date__lte=hasta,
    )
    resumen = ventas.aggregate(total=Sum('total'), cantidad=Count('id'))
    detalle = DetalleVenta.objects.filter(venta__in=ventas).aggregate(
        ingresos=Sum('subtotal_linea'),
        costo=Sum(F('cantidad') * F('producto__precio_compra')),
    )

    total = _a_decimal(resumen['total'])
    cantidad = resumen['cantidad'] or 0
    ingresos = _a_decimal(detalle['ingresos'])
    costo = _a_decimal(detalle['costo'])
    ganancia = ingresos - costo

    return {
        'total': total,
        'cantidad': cantidad,
        'promedio': (total / cantidad).quantize(Decimal('0.01')) if cantidad else Decimal('0.00'),
        'costo': costo,
        'ganancia': ganancia,
        'margen': round(float(ganancia / ingresos * 100), 1) if ingresos else None,
    }


def variacion(actual, anterior):
    """
    Cambio porcentual de `anterior` a `actual`, listo para mostrar.

    Devuelve un dict con el porcentaje y si subió o bajó, o None si no hay
    con qué comparar (el periodo anterior fue cero).
    """
    actual = float(actual or 0)
    anterior = float(anterior or 0)
    if anterior == 0:
        return None
    porcentaje = round((actual - anterior) / anterior * 100, 1)
    return {
        'porcentaje': abs(porcentaje),
        'sube': porcentaje > 0,
        'baja': porcentaje < 0,
    }


def comparar(actual, anterior, campos=('total', 'cantidad', 'promedio', 'ganancia')):
    """Variación de cada indicador del periodo actual frente al anterior."""
    return {campo: variacion(actual[campo], anterior[campo]) for campo in campos}
