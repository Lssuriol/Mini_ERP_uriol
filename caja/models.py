"""
Modelos del módulo de Caja: ventas y su detalle (facturación).

Cada venta agrupa uno o más productos vendidos (DetalleVenta). El total
de la venta se calcula a partir de la suma de sus detalles más el IGV.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from almacen.models import AfectacionIGV
from nucleo.models import ModeloBase


class Venta(ModeloBase):
    """Comprobante de venta emitido por un cajero."""

    class TipoComprobante(models.TextChoices):
        BOLETA = 'BOLETA', 'Boleta de venta'
        FACTURA = 'FACTURA', 'Factura'
        NOTA_VENTA = 'NOTA_VENTA', 'Nota de venta'

    class MetodoPago(models.TextChoices):
        EFECTIVO = 'EFECTIVO', 'Efectivo'
        TARJETA = 'TARJETA', 'Tarjeta'
        YAPE_PLIN = 'YAPE_PLIN', 'Yape / Plin'
        TRANSFERENCIA = 'TRANSFERENCIA', 'Transferencia bancaria'

    class Estado(models.TextChoices):
        COMPLETADA = 'COMPLETADA', 'Completada'
        ANULADA = 'ANULADA', 'Anulada'

    numero_comprobante = models.CharField(max_length=20, unique=True, verbose_name='N° de comprobante')
    tipo_comprobante = models.CharField(
        max_length=15, choices=TipoComprobante.choices, default=TipoComprobante.BOLETA,
        verbose_name='Tipo de comprobante',
    )
    metodo_pago = models.CharField(max_length=15, choices=MetodoPago.choices, default=MetodoPago.EFECTIVO)

    cliente_nombre = models.CharField(max_length=150, blank=True, default='Cliente varios', verbose_name='Cliente')
    cliente_documento = models.CharField(max_length=15, blank=True, verbose_name='DNI / RUC del cliente')
    cliente_email = models.EmailField(blank=True, null=True, verbose_name='Correo del cliente')
    comentario = models.CharField(
        max_length=255, blank=True, verbose_name='Comentario de la venta',
        help_text='Nota interna: n° de operación de Yape, encargo, entrega, etc. No se imprime en el ticket.',
    )

    # --- Campos para POS Físico (solo para método_pago == TARJETA) ---
    pos_operador = models.CharField(max_length=50, blank=True, verbose_name='Operador POS (ej. Niubiz)')
    pos_tipo_tarjeta = models.CharField(max_length=50, blank=True, verbose_name='Tipo de tarjeta')
    pos_numero_autorizacion = models.CharField(max_length=50, blank=True, verbose_name='N° Autorización')
    pos_ultimos_digitos = models.CharField(max_length=4, blank=True, verbose_name='Últimos 4 dígitos')

    cajero = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='ventas_realizadas', verbose_name='Cajero',
    )

    subtotal = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    igv = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    total = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    # Tasa de IGV vigente al momento de la venta (en %). Se guarda para que una
    # anulación o un reenvío posterior use la misma tasa, aunque luego cambie.
    tasa_igv = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'), verbose_name='Tasa de IGV (%)')

    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.COMPLETADA)
    motivo_anulacion = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = 'Venta'
        verbose_name_plural = 'Ventas'
        ordering = ['-fecha_creacion']
        indexes = [models.Index(fields=['numero_comprobante']), models.Index(fields=['fecha_creacion'])]

    def __str__(self):
        return f'{self.get_tipo_comprobante_display()} {self.numero_comprobante}'

    @property
    def tasa_igv_texto(self):
        """La tasa para mostrar: "18" o "10.5"."""
        from .impuestos import tasa_texto
        return tasa_texto(self.tasa_igv)


class DetalleVenta(models.Model):
    """Línea de detalle de una venta: un producto, su cantidad y su subtotal."""

    class TipoPrecio(models.TextChoices):
        NORMAL = 'NORMAL', 'Precio normal'
        MAYOR = 'MAYOR', 'Precio por mayor'
        REBAJA = 'REBAJA', 'Precio rebajado'

    class MotivoRebaja(models.TextChoices):
        DANADO = 'DANADO', 'Producto dañado o manchado'
        CLIENTE = 'CLIENTE', 'Rebaja al cliente'
        MAYOR = 'MAYOR', 'Precio especial por cantidad'
        OTRO = 'OTRO', 'Otro motivo'

    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name='detalles', verbose_name='Venta')
    producto = models.ForeignKey(
        'almacen.Producto', on_delete=models.PROTECT, related_name='detalles_venta', verbose_name='Producto',
    )
    cantidad = models.PositiveIntegerField(verbose_name='Cantidad')
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Precio unitario')
    subtotal_linea = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Subtotal')
    # Precio normal del producto al momento de vender (para saber cuánto se rebajó)
    precio_lista = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, verbose_name='Precio normal',
    )
    tipo_precio = models.CharField(
        max_length=10, choices=TipoPrecio.choices, default=TipoPrecio.NORMAL, verbose_name='Tipo de precio',
    )
    motivo_rebaja = models.CharField(
        max_length=10, choices=MotivoRebaja.choices, blank=True, verbose_name='Motivo de la rebaja',
    )
    nota_rebaja = models.CharField(max_length=120, blank=True, verbose_name='Detalle de la rebaja')
    # Copia de la afectación del producto al momento de vender
    afectacion_igv = models.CharField(
        max_length=10, choices=AfectacionIGV.choices, default=AfectacionIGV.GRAVADO, verbose_name='IGV',
    )

    class Meta:
        verbose_name = 'Detalle de venta'
        verbose_name_plural = 'Detalles de venta'

    def __str__(self):
        return f'{self.producto.nombre_completo} x{self.cantidad}'

    @property
    def descuento(self):
        """Cuánto menos se cobró frente al precio normal (0 si se cobró el precio normal)."""
        if self.precio_lista is None or self.precio_unitario >= self.precio_lista:
            return Decimal('0.00')
        return (self.precio_lista - self.precio_unitario) * self.cantidad
