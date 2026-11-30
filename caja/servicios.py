"""
Servicio de procesamiento de ventas.

La función `procesar_venta` es el corazón del módulo de Caja: recibe el
carrito armado en el punto de venta y, dentro de una única transacción
atómica, crea el comprobante, sus detalles y descuenta el stock de cada
producto. Si cualquier paso falla (por ejemplo, stock insuficiente), la
transacción completa se revierte y NO queda ningún registro a medias:
ni la venta, ni el detalle, ni la reducción de stock.
"""

import logging
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from almacen.models import MovimientoInventario, Producto
from almacen.servicios import registrar_movimiento

from nucleo.models import Empresa

from .impuestos import desglosar
from .models import DetalleVenta, Venta

logger = logging.getLogger(__name__)

PREFIJOS_COMPROBANTE = {
    Venta.TipoComprobante.BOLETA: getattr(settings, 'SERIE_BOLETA', 'B001'),
    Venta.TipoComprobante.FACTURA: getattr(settings, 'SERIE_FACTURA', 'F001'),
    Venta.TipoComprobante.NOTA_VENTA: 'NV01',
}

# Desde este total (sin incluir) la boleta debe llevar DNI y nombre del cliente.
MONTO_BOLETA_CON_DOCUMENTO = Decimal('700.00')


def _generar_numero_comprobante(tipo_comprobante: str) -> str:
    """Genera el correlativo de la serie (ej. B001-000123).

    Se cuenta por serie: al pasar de la serie de prueba (BBB1) a la real (B001)
    la numeración empieza en 1, como espera SUNAT.
    """
    prefijo = PREFIJOS_COMPROBANTE.get(tipo_comprobante, 'NV01')
    correlativo = Venta.objects.filter(
        tipo_comprobante=tipo_comprobante,
        numero_comprobante__startswith=f'{prefijo}-',
    ).count() + 1
    return f'{prefijo}-{correlativo:06d}'


def _decimal(valor):
    try:
        return Decimal(str(valor)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    except Exception:
        raise ValidationError('Hay un precio mal escrito en la venta.')


def precio_de_linea(*, producto, linea, cantidad, empresa):
    # `cantidad`: unidades de ESTE producto en toda la venta (suma de sus líneas), para el precio por mayor
    """
    Decide a qué precio se cobra una línea del carrito y por qué.

    - Precio normal: el precio de venta del producto.
    - Precio por mayor: si el negocio vende por mayor y el producto tiene precio por mayor. Se aplica
      solo desde la cantidad indicada, salvo que el cajero lo elija ('por_mayor': true) o lo quite (false).
    - Rebaja: el cajero escribió un precio menor ('precio'), con su motivo. Solo si el negocio lo permite.
      Nunca se acepta un precio mayor al normal ni de cero.

    Devuelve (precio_unitario, tipo_precio, motivo, nota).
    """
    nombre = producto.nombre_completo
    precio = producto.precio_venta
    tipo = DetalleVenta.TipoPrecio.NORMAL

    if empresa.usa_precio_mayor and producto.tiene_precio_mayor:
        por_mayor = linea.get('por_mayor')
        if por_mayor is None:
            por_mayor = cantidad >= producto.cantidad_mayor
        if por_mayor:
            precio = producto.precio_mayor
            tipo = DetalleVenta.TipoPrecio.MAYOR
    elif linea.get('por_mayor'):
        raise ValidationError(f'"{nombre}" no tiene precio por mayor.')

    if linea.get('precio') in (None, ''):
        return precio, tipo, '', ''

    nuevo = _decimal(linea['precio'])
    if nuevo == precio:
        return precio, tipo, '', ''
    if not empresa.permite_cambiar_precio:
        raise ValidationError('En este negocio los precios no se pueden cambiar al vender.')
    if nuevo <= 0:
        raise ValidationError(f'El precio de "{nombre}" debe ser mayor a cero.')
    if nuevo > precio:
        raise ValidationError(f'El precio de "{nombre}" solo se puede bajar, no subir (máximo S/ {precio}).')

    motivo = linea.get('motivo') or ''
    if motivo not in DetalleVenta.MotivoRebaja.values:
        raise ValidationError(f'Indica el motivo de la rebaja de "{nombre}".')
    nota = (linea.get('nota') or '').strip()[:120]
    if motivo == DetalleVenta.MotivoRebaja.OTRO and not nota:
        raise ValidationError(f'Escribe el motivo de la rebaja de "{nombre}".')
    return nuevo, DetalleVenta.TipoPrecio.REBAJA, motivo, nota


from facturacion.servicios import emitir_nota_credito, procesar_emision_electronica

@transaction.atomic
def procesar_venta(*, carrito, cajero, tipo_comprobante, metodo_pago, cliente_nombre='', cliente_documento='', cliente_email='', comentario='', pos_operador='', pos_tipo_tarjeta='', pos_numero_autorizacion='', pos_ultimos_digitos=''):
    """
    Procesa una venta completa de forma atómica.

    `carrito` es una lista de diccionarios: [{'producto_id': 1, 'cantidad': 2}, ...]
    Cada línea puede traer además 'por_mayor', 'precio', 'motivo' y 'nota' (ver precio_de_linea).
    Un mismo producto puede venir en varias líneas con precios distintos (ej. 7 a precio normal y 3 rebajadas).

    Si el stock de algún producto no alcanza, se lanza ValidationError y
    transaction.atomic se encarga de deshacer TODO lo realizado hasta ese
    punto (la venta creada, los detalles y cualquier descuento de stock
    ya aplicado), evitando que el stock disminuya para una venta fallida.
    """
    if not carrito:
        raise ValidationError('Agrega al menos un producto.')

    empresa = Empresa.actual()
    if tipo_comprobante not in dict(empresa.comprobantes_habilitados()):
        raise ValidationError('Ese comprobante no está activado.')
    if metodo_pago not in dict(empresa.metodos_pago_habilitados()):
        raise ValidationError('Esa forma de pago no está activada.')

    if tipo_comprobante == Venta.TipoComprobante.FACTURA:
        if len(cliente_documento or '') != 11 or not cliente_nombre or cliente_nombre.strip().lower() == 'cliente varios':
            raise ValidationError('La factura necesita RUC y razón social.')

    venta = Venta.objects.create(
        numero_comprobante=_generar_numero_comprobante(tipo_comprobante),
        tipo_comprobante=tipo_comprobante,
        metodo_pago=metodo_pago,
        cliente_nombre=cliente_nombre or 'Cliente varios',
        cliente_documento=cliente_documento,
        cliente_email=cliente_email,
        comentario=(comentario or '').strip()[:255],
        pos_operador=pos_operador,
        pos_tipo_tarjeta=pos_tipo_tarjeta,
        pos_numero_autorizacion=pos_numero_autorizacion,
        pos_ultimos_digitos=pos_ultimos_digitos,
        cajero=cajero,
        tasa_igv=empresa.tasa_igv,
        subtotal=Decimal('0.00'),
        igv=Decimal('0.00'),
        total=Decimal('0.00'),
    )

    lineas = []

    # Unidades de cada producto en toda la venta (un producto puede venir en varias líneas)
    unidades_por_producto = {}
    for linea in carrito:
        clave = int(linea['producto_id'])
        unidades_por_producto[clave] = unidades_por_producto.get(clave, 0) + int(linea['cantidad'])

    for linea in carrito:
        producto = Producto.objects.select_related('categoria').get(pk=linea['producto_id'])
        cantidad = int(linea['cantidad'])

        if cantidad <= 0:
            raise ValidationError(f'La cantidad de "{producto.nombre_completo}" debe ser mayor a cero.')

        # Descuenta el stock; si no alcanza, lanza ValidationError y
        # transaction.atomic revierte toda la venta.
        registrar_movimiento(
            producto=producto,
            tipo_movimiento=MovimientoInventario.TipoMovimiento.SALIDA,
            cantidad=cantidad,
            usuario=cajero,
            motivo=f'Venta {venta.numero_comprobante}',
        )

        precio, tipo_precio, motivo, nota = precio_de_linea(
            producto=producto, linea=linea, cantidad=unidades_por_producto[producto.pk], empresa=empresa,
        )
        subtotal_linea = (precio * cantidad).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        DetalleVenta.objects.create(
            venta=venta,
            producto=producto,
            cantidad=cantidad,
            precio_unitario=precio,
            precio_lista=producto.precio_venta,
            tipo_precio=tipo_precio,
            motivo_rebaja=motivo,
            nota_rebaja=nota,
            subtotal_linea=subtotal_linea,
            afectacion_igv=producto.afectacion_igv,
        )

        lineas.append((None, subtotal_linea, producto.afectacion_igv))

    # El precio de venta incluye IGV; solo los productos gravados lo llevan.
    desglose = desglosar(lineas, venta.tasa_igv)
    venta.subtotal = desglose.valor_sin_igv
    venta.igv = desglose.igv
    venta.total = desglose.total

    # SUNAT: una boleta de más de S/ 700 debe identificar al cliente.
    # Se valida antes de guardar y de enviar; si falla, se revierte todo (stock incluido).
    if tipo_comprobante == Venta.TipoComprobante.BOLETA and venta.total > MONTO_BOLETA_CON_DOCUMENTO:
        documento = (cliente_documento or '').strip()
        nombre = (cliente_nombre or '').strip()
        if not (documento.isdigit() and len(documento) in (8, 11)) or not nombre or nombre.lower() == 'cliente varios':
            raise ValidationError(
                f'Boletas de más de S/ {MONTO_BOLETA_CON_DOCUMENTO:.0f} necesitan el DNI y el nombre del cliente.'
            )

    venta.save(update_fields=['subtotal', 'igv', 'total'])

    # Intentar emitir comprobante electrónico (se hace dentro de la misma petición)
    if empresa.envia_sunat and tipo_comprobante in [Venta.TipoComprobante.BOLETA, Venta.TipoComprobante.FACTURA]:
        try:
            procesar_emision_electronica(venta)
        except Exception:
            logger.exception('Error al emitir el comprobante de la venta %s', venta.numero_comprobante)
            # Si falla de forma catastrófica (ej. error de sintaxis), no revertimos la venta de Django.
            # Se registrará como Error en el admin o logs.
            pass

    return venta


@transaction.atomic
def anular_venta(*, venta: Venta, usuario, motivo: str):
    """
    Anula una venta y repone el stock de todos sus productos, de forma atómica.

    Si la boleta o factura ya fue aceptada en SUNAT, además se emite una nota
    de crédito por "anulación de la operación". Si ese envío falla (por ejemplo,
    sin internet), la anulación se guarda igual y la nota queda pendiente para
    reintentarla desde el detalle de la venta.
    """
    if venta.estado == Venta.Estado.ANULADA:
        raise ValidationError('Esta venta ya se encuentra anulada.')

    for detalle in venta.detalles.select_related('producto').all():
        registrar_movimiento(
            producto=detalle.producto,
            tipo_movimiento=MovimientoInventario.TipoMovimiento.ENTRADA,
            cantidad=detalle.cantidad,
            usuario=usuario,
            motivo=f'Anulación de venta {venta.numero_comprobante}',
        )

    venta.estado = Venta.Estado.ANULADA
    venta.motivo_anulacion = motivo
    venta.save(update_fields=['estado', 'motivo_anulacion'])

    if venta.tipo_comprobante in (Venta.TipoComprobante.BOLETA, Venta.TipoComprobante.FACTURA):
        try:
            emitir_nota_credito(venta)
        except Exception:
            logger.exception('Error al emitir la nota de crédito de la venta %s', venta.numero_comprobante)
    return venta
