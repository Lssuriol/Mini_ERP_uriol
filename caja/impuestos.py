"""
Cálculo del IGV de una venta.

Los precios de venta se registran con IGV incluido (lo que paga el cliente).
Cada línea se separa en "valor sin IGV" + "IGV" según la afectación del
producto (gravado, exonerado o inafecto) y la tasa de IGV de la venta.

Este módulo es la única fuente de esos números: los usan los totales de la
venta, el ticket impreso y el envío a Nubefact, para que siempre coincidan.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from almacen.models import AfectacionIGV

CENTIMO = Decimal('0.01')
CERO = Decimal('0.00')


def tasa_texto(tasa):
    """La tasa para mostrar en pantalla: "18" o "10.5"."""
    tasa = Decimal(tasa)
    return str(int(tasa)) if tasa == tasa.to_integral_value() else format(tasa.normalize(), 'f')


def separar_igv(total_linea, afectacion, tasa_porcentaje):
    """Devuelve (valor_sin_igv, igv) de un importe que ya incluye IGV."""
    total_linea = Decimal(total_linea)
    if afectacion != AfectacionIGV.GRAVADO:
        return total_linea, CERO
    factor = Decimal('1') + Decimal(tasa_porcentaje) / Decimal('100')
    valor = (total_linea / factor).quantize(CENTIMO, rounding=ROUND_HALF_UP)
    return valor, total_linea - valor


@dataclass
class LineaDesglosada:
    detalle: object
    afectacion: str
    valor: Decimal
    igv: Decimal
    total: Decimal


@dataclass
class Desglose:
    tasa_igv: Decimal
    lineas: list = field(default_factory=list)
    gravada: Decimal = CERO
    exonerada: Decimal = CERO
    inafecta: Decimal = CERO
    igv: Decimal = CERO
    total: Decimal = CERO

    @property
    def valor_sin_igv(self):
        return self.gravada + self.exonerada + self.inafecta

    @property
    def solo_gravado(self):
        return not self.exonerada and not self.inafecta


def desglosar(lineas, tasa_porcentaje):
    """
    `lineas` es una lista de (detalle, total_linea, afectacion). `detalle`
    puede ser cualquier objeto; se devuelve tal cual en cada línea.
    Los totales son la suma exacta de las líneas.
    """
    resultado = Desglose(tasa_igv=Decimal(tasa_porcentaje))
    for detalle, total_linea, afectacion in lineas:
        valor, igv = separar_igv(total_linea, afectacion, tasa_porcentaje)
        resultado.lineas.append(LineaDesglosada(detalle, afectacion, valor, igv, Decimal(total_linea)))
        if afectacion == AfectacionIGV.EXONERADO:
            resultado.exonerada += valor
        elif afectacion == AfectacionIGV.INAFECTO:
            resultado.inafecta += valor
        else:
            resultado.gravada += valor
        resultado.igv += igv
        resultado.total += Decimal(total_linea)
    return resultado


def desglosar_venta(venta):
    """Desglose de una venta ya registrada, con la tasa y afectaciones que se guardaron."""
    detalles = venta.detalles.select_related('producto').order_by('pk')
    return desglosar(
        [(d, d.subtotal_linea, d.afectacion_igv) for d in detalles],
        venta.tasa_igv,
    )
