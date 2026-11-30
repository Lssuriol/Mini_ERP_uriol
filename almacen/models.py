"""
Modelos del módulo de Almacén: categorías, productos (y variantes), lotes y movimientos.

El control de stock se mantiene en tiempo real mediante el campo
`stock_actual` de Producto, el cual se actualiza automáticamente
cada vez que se registra un MovimientoInventario (entrada o salida).
"""

from django.core.validators import MinValueValidator
from django.db import models

from nucleo.models import ModeloBase


class Categoria(ModeloBase):
    """Categoría de productos (ej. Abarrotes, Disfraces infantiles, Herramientas)."""

    nombre = models.CharField(max_length=100, unique=True, verbose_name='Nombre')
    descripcion = models.TextField(blank=True, verbose_name='Descripción')
    activa = models.BooleanField(default=True, verbose_name='¿Categoría activa?')

    class Meta:
        verbose_name = 'Categoría'
        verbose_name_plural = 'Categorías'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class AfectacionIGV(models.TextChoices):
    """Cómo trata SUNAT el IGV de un producto. Casi todo es GRAVADO."""

    GRAVADO = 'GRAVADO', 'Con IGV (lo normal)'
    EXONERADO = 'EXONERADO', 'Exonerado de IGV'
    INAFECTO = 'INAFECTO', 'Inafecto (no lleva IGV)'


class Producto(ModeloBase):
    """
    Producto (o variante de producto) con su stock controlado en tiempo real.

    Cada variante (ej. talla M de un disfraz) es un Producto propio con su
    código y su stock, de modo que el POS, las ventas y los movimientos
    funcionan igual para cualquier rubro de negocio.
    """

    codigo = models.CharField(max_length=30, unique=True, verbose_name='Código / SKU')
    nombre = models.CharField(max_length=150, verbose_name='Nombre')
    variante = models.CharField(
        max_length=80, blank=True, verbose_name='Variante',
        help_text='Talla, color, medida, presentación, etc. Ej.: "Talla M - Rojo".',
    )
    marca = models.CharField(max_length=80, blank=True, verbose_name='Marca')
    descripcion = models.TextField(blank=True, verbose_name='Descripción')
    # Si se borra la categoría, el producto se conserva y queda "Sin categoría"
    categoria = models.ForeignKey(
        Categoria, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='productos', verbose_name='Categoría',
    )
    imagen = models.ImageField(upload_to='productos/', blank=True, null=True, verbose_name='Imagen')

    precio_compra = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)],
        verbose_name='Precio de compra',
    )
    precio_venta = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)],
        verbose_name='Precio de venta',
    )

    precio_mayor = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        verbose_name='Precio por mayor',
        help_text='Opcional. Precio por unidad cuando el cliente lleva la cantidad indicada o más.',
    )
    cantidad_mayor = models.PositiveIntegerField(
        null=True, blank=True, verbose_name='Por mayor desde',
        help_text='Desde cuántas unidades se cobra el precio por mayor. Ej.: 6.',
    )

    stock_actual = models.PositiveIntegerField(default=0, verbose_name='Stock actual')
    stock_minimo = models.PositiveIntegerField(default=5, verbose_name='Stock mínimo')
    unidad_medida = models.CharField(max_length=20, default='UND', verbose_name='Unidad de medida')
    afectacion_igv = models.CharField(
        max_length=10, choices=AfectacionIGV.choices, default=AfectacionIGV.GRAVADO, verbose_name='IGV',
        help_text='Casi todos los productos llevan IGV. Cámbialo solo si tu contador te lo indica '
                  '(por ejemplo: libros, frutas y verduras frescas o ventas en la Amazonía).',
    )

    activo = models.BooleanField(default=True, verbose_name='¿Producto activo?')
    es_perecedero = models.BooleanField(default=False, verbose_name='¿Es perecedero?')

    class Meta:
        verbose_name = 'Producto'
        verbose_name_plural = 'Productos'
        ordering = ['nombre']
        indexes = [models.Index(fields=['codigo']), models.Index(fields=['nombre'])]

    def __str__(self):
        return f'{self.codigo} - {self.nombre_completo}'

    @property
    def nombre_completo(self):
        """Nombre con su variante, para mostrar en POS, tickets y reportes."""
        return f'{self.nombre} ({self.variante})' if self.variante else self.nombre

    @classmethod
    def generar_codigo(cls):
        """Genera un código interno correlativo (P000001...) para productos sin código de barras."""
        siguiente = (cls.objects.order_by('-id').values_list('id', flat=True).first() or 0) + 1
        while True:
            codigo = f'P{siguiente:06d}'
            if not cls.objects.filter(codigo__iexact=codigo).exists():
                return codigo
            siguiente += 1

    @property
    def tiene_precio_mayor(self):
        return bool(self.precio_mayor and self.cantidad_mayor)

    @property
    def stock_bajo(self):
        """Indica si el producto se encuentra en o por debajo de su stock mínimo."""
        return self.stock_actual <= self.stock_minimo

    @property
    def margen_ganancia(self):
        if self.precio_compra:
            return self.precio_venta - self.precio_compra
        return self.precio_venta


class Lote(ModeloBase):
    """
    Agrupación de unidades de un producto ingresadas en una fecha específica,
    permitiendo control de fechas de vencimiento y trazabilidad (FIFO).
    """

    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name='lotes', verbose_name='Producto'
    )
    numero_lote = models.CharField(max_length=50, blank=True, verbose_name='Número de Lote')
    fecha_vencimiento = models.DateField(null=True, blank=True, verbose_name='Fecha de vencimiento')
    
    stock_inicial = models.PositiveIntegerField(verbose_name='Stock inicial')
    stock_actual = models.PositiveIntegerField(verbose_name='Stock actual')

    class Meta:
        verbose_name = 'Lote'
        verbose_name_plural = 'Lotes'
        ordering = ['fecha_creacion']

    def __str__(self):
        vencimiento = f" (Vence: {self.fecha_vencimiento.strftime('%d/%m/%Y')})" if self.fecha_vencimiento else ""
        return f"{self.producto.nombre_completo} - Lote: {self.numero_lote or 'N/A'}{vencimiento}"


class MovimientoInventario(ModeloBase):
    """
    Registro histórico de cada entrada o salida de stock de un producto.

    Toda modificación al stock (compras, ajustes, ventas) queda trazada
    aquí, permitiendo auditar el movimiento del inventario en el tiempo.
    """

    class TipoMovimiento(models.TextChoices):
        ENTRADA = 'ENTRADA', 'Ingreso de mercadería'
        SALIDA = 'SALIDA', 'Venta'
        AJUSTE = 'AJUSTE', 'Corrección de stock'
        MERMA = 'MERMA', 'Producto dañado o perdido'

    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, related_name='movimientos', verbose_name='Producto',
    )
    lote = models.ForeignKey(
        Lote, on_delete=models.SET_NULL, null=True, blank=True, related_name='movimientos', verbose_name='Lote',
    )
    tipo_movimiento = models.CharField(max_length=10, choices=TipoMovimiento.choices, verbose_name='Tipo de movimiento')
    cantidad = models.PositiveIntegerField(verbose_name='Cantidad')
    stock_resultante = models.PositiveIntegerField(verbose_name='Stock resultante')
    motivo = models.CharField(max_length=255, blank=True, verbose_name='Motivo / observación')
    usuario = models.ForeignKey(
        'usuarios.Usuario', on_delete=models.PROTECT, related_name='movimientos_inventario', verbose_name='Registrado por',
    )

    class Meta:
        verbose_name = 'Movimiento de inventario'
        verbose_name_plural = 'Movimientos de inventario'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f'{self.get_tipo_movimiento_display()} - {self.producto.nombre_completo} ({self.cantidad})'
