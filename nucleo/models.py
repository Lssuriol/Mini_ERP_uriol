"""Modelos base compartidos entre las aplicaciones del ERP."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from .rubros import OPCIONES_RUBRO, datos_rubro

# Copias de las opciones de caja.Venta (no se importan para evitar dependencias circulares)
COMPROBANTES = [
    ('BOLETA', 'Boleta de venta'),
    ('FACTURA', 'Factura'),
    ('NOTA_VENTA', 'Nota de venta'),
]
METODOS_PAGO = [
    ('EFECTIVO', 'Efectivo'),
    ('TARJETA', 'Tarjeta'),
    ('YAPE_PLIN', 'Yape / Plin'),
    ('TRANSFERENCIA', 'Transferencia bancaria'),
]
# Tasas de IGV que acepta el sistema (en %), incluido el IPM
TASAS_IGV = [
    (Decimal('18.00'), '18 % (tasa general)'),
    (Decimal('10.00'), '10 % (restaurantes y hoteles MYPE, Ley 31556)'),
]
validar_color = RegexValidator(r'^#[0-9a-fA-F]{6}$', 'Elige un color válido.')


def _texto_sobre(color_hex):
    """Devuelve blanco o casi negro según qué se lea mejor sobre el color dado."""
    r, g, b = (int(color_hex[i:i + 2], 16) / 255 for i in (1, 3, 5))
    canal = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    luminancia = 0.2126 * canal[0] + 0.7152 * canal[1] + 0.0722 * canal[2]
    return '#111827' if luminancia > 0.35 else '#ffffff'


class ModeloBase(models.Model):
    """
    Modelo abstracto con campos de auditoría comunes a la mayoría
    de entidades del sistema (fechas de creación y actualización).
    """

    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de creación')
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name='Última actualización')

    class Meta:
        abstract = True


class Empresa(models.Model):
    """
    Datos de la empresa que usa esta instalación del ERP.

    Es un registro único (singleton): cada cliente tiene su propia instalación
    y su propia base de datos, y edita aquí su nombre, RUC, logo, etc. sin
    tocar el código. Los valores iniciales salen de las variables de entorno.
    """

    nombre_sistema = models.CharField(
        max_length=60, default='Mini ERP', verbose_name='Nombre del sistema',
        help_text='Nombre del software que se muestra en pestañas y en el panel de administración.',
    )
    razon_social = models.CharField(max_length=150, verbose_name='Razón social')
    nombre_comercial = models.CharField(
        max_length=100, blank=True, verbose_name='Nombre comercial',
        help_text='Nombre corto que se muestra en la interfaz. Si se deja vacío se usa la razón social.',
    )
    ruc = models.CharField(
        max_length=11, verbose_name='RUC',
        validators=[RegexValidator(r'^\d{11}$', 'El RUC debe tener 11 dígitos numéricos.')],
    )
    direccion = models.CharField(max_length=200, blank=True, verbose_name='Dirección fiscal')
    telefono = models.CharField(max_length=30, blank=True, verbose_name='Teléfono')
    email = models.EmailField(blank=True, verbose_name='Correo de contacto')
    eslogan = models.CharField(
        max_length=100, blank=True, default='Control de inventario y ventas', verbose_name='Eslogan',
    )
    logo = models.ImageField(
        upload_to='empresa/', blank=True, null=True, verbose_name='Logo',
        help_text='Imagen cuadrada o horizontal (PNG o JPG). Aparece en el menú y en el inicio de sesión.',
    )

    # --- Tipo de negocio: adapta el inventario a cada rubro ---
    rubro = models.CharField(
        max_length=20, choices=OPCIONES_RUBRO, default='MINIMARKET', verbose_name='Rubro del negocio',
        help_text='Al elegir un rubro se sugieren las opciones de inventario de abajo; puedes ajustarlas.',
    )
    usa_vencimientos = models.BooleanField(
        default=True, verbose_name='Controlar lotes y fechas de vencimiento',
        help_text='Útil para alimentos, medicinas o cosméticos.',
    )
    usa_variantes = models.BooleanField(
        default=False, verbose_name='Usar variantes de producto',
        help_text='Permite registrar un mismo producto en varias tallas, colores, medidas, etc.',
    )
    etiqueta_variante = models.CharField(
        max_length=40, default='Variante', verbose_name='Nombre de la variante',
        help_text='Cómo se llama la variante en tu negocio. Ej.: "Talla / color", "Medida".',
    )
    usa_busqueda_alimentos = models.BooleanField(
        default=True, verbose_name='Completar nombre y foto de alimentos al escanear',
        help_text='Al escanear un código de barras, busca el nombre y la foto del producto en internet. '
                  'Solo funciona con alimentos y bebidas.',
    )

    # --- Precios al vender ---
    usa_precio_mayor = models.BooleanField(
        default=False, verbose_name='Vender también por mayor',
        help_text='Cada producto puede tener un precio por mayor que se aplica solo al llevar cierta cantidad '
                  '(por ejemplo, desde 6 unidades). Déjalo apagado si vendes solo al por menor.',
    )
    permite_cambiar_precio = models.BooleanField(
        default=False, verbose_name='Permitir rebajar el precio al cobrar',
        help_text='El cajero puede bajar el precio de un producto en la venta (por ejemplo, si está manchado o dañado), '
                  'indicando el motivo. Cada rebaja queda en el reporte "Descuentos y rebajas". '
                  'Déjalo apagado si tus precios son siempre fijos.',
    )

    # --- Ventas: comprobantes que entrega el negocio ---
    emite_boleta = models.BooleanField(default=True, verbose_name='Boleta de venta')
    emite_factura = models.BooleanField(
        default=True, verbose_name='Factura',
        help_text='Para clientes que son empresas y necesitan su RUC en el comprobante.',
    )
    emite_nota_venta = models.BooleanField(
        default=True, verbose_name='Nota de venta',
        help_text='Comprobante interno, no se envía a SUNAT. Útil para ventas sin boleta.',
    )
    comprobante_predeterminado = models.CharField(
        max_length=15, choices=COMPROBANTES, default='BOLETA', verbose_name='Comprobante que aparece primero',
        help_text='El que se elige solo al empezar cada venta.',
    )
    envia_sunat = models.BooleanField(
        default=True, verbose_name='Enviar boletas y facturas a SUNAT automáticamente',
        help_text='Necesita una cuenta de facturación electrónica (Nubefact). '
                  'Desactívalo mientras haces pruebas para no emitir comprobantes reales.',
    )

    tasa_igv = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal('18.00'), choices=TASAS_IGV,
        verbose_name='Tasa de IGV',
        help_text='La gran mayoría de negocios paga 18 %. La tasa de 10 % es solo para restaurantes, '
                  'hoteles y alojamientos que son micro o pequeña empresa (Ley 31556). Consulta a tu contador.',
    )

    imprime_automaticamente = models.BooleanField(
        default=False, verbose_name='Imprimir el ticket automáticamente después de cada venta',
        help_text='Abre la ventana de impresión apenas se registra la venta. Si lo dejas apagado, '
                  'puedes imprimir cuando quieras con el botón "Imprimir comprobante".',
    )

    # --- Ventas: formas de pago aceptadas ---
    acepta_efectivo = models.BooleanField(default=True, verbose_name='Efectivo')
    acepta_tarjeta = models.BooleanField(default=True, verbose_name='Tarjeta (débito o crédito)')
    acepta_yape_plin = models.BooleanField(default=True, verbose_name='Yape / Plin')
    acepta_transferencia = models.BooleanField(default=False, verbose_name='Transferencia bancaria')
    pide_datos_tarjeta = models.BooleanField(
        default=True, verbose_name='Anotar los datos del voucher al cobrar con tarjeta',
        help_text='Pide el número de operación y los últimos 4 dígitos de la tarjeta, para cuadrar la caja.',
    )

    # --- Apariencia ---
    color_principal = models.CharField(
        max_length=7, default='#10243e', validators=[validar_color], verbose_name='Color principal',
        help_text='Se usa en el menú lateral y en los títulos.',
    )
    color_acento = models.CharField(
        max_length=7, default='#c8791a', validators=[validar_color], verbose_name='Color de los botones importantes',
        help_text='Se usa en botones como "Cobrar" o "Nuevo producto".',
    )

    class Meta:
        verbose_name = 'Datos de la empresa'
        verbose_name_plural = 'Datos de la empresa'

    def __str__(self):
        return self.nombre_mostrado

    @property
    def nombre_mostrado(self):
        return self.nombre_comercial or self.razon_social

    @property
    def datos_rubro(self):
        return datos_rubro(self.rubro)

    @property
    def unidades_sugeridas(self):
        return self.datos_rubro['unidades']

    def comprobantes_habilitados(self):
        activos = {'BOLETA': self.emite_boleta, 'FACTURA': self.emite_factura, 'NOTA_VENTA': self.emite_nota_venta}
        return [(clave, nombre) for clave, nombre in COMPROBANTES if activos[clave]]

    def metodos_pago_habilitados(self):
        activos = {
            'EFECTIVO': self.acepta_efectivo, 'TARJETA': self.acepta_tarjeta,
            'YAPE_PLIN': self.acepta_yape_plin, 'TRANSFERENCIA': self.acepta_transferencia,
        }
        return [(clave, nombre) for clave, nombre in METODOS_PAGO if activos[clave]]

    @property
    def emite_comprobantes_sunat(self):
        """True si se envían boletas o facturas a SUNAT."""
        return self.envia_sunat and (self.emite_boleta or self.emite_factura)

    @property
    def factor_igv(self):
        """La tasa de IGV como fracción (0.18 para 18 %)."""
        return Decimal(self.tasa_igv) / Decimal('100')

    @property
    def texto_sobre_principal(self):
        return _texto_sobre(self.color_principal)

    @property
    def texto_sobre_acento(self):
        return _texto_sobre(self.color_acento)

    def save(self, *args, **kwargs):
        self.pk = 1  # Siempre un único registro
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # No se permite eliminar los datos de la empresa

    @classmethod
    def actual(cls):
        """Devuelve los datos de la empresa, creándolos desde el .env si no existen."""
        empresa, _ = cls.objects.get_or_create(
            pk=1,
            defaults={
                'nombre_sistema': getattr(settings, 'NOMBRE_SISTEMA', 'Mini ERP'),
                'razon_social': getattr(settings, 'NOMBRE_EMPRESA', 'Mi Empresa S.A.C.'),
                'ruc': getattr(settings, 'RUC_EMPRESA', '00000000000'),
                'direccion': getattr(settings, 'DIRECCION_EMPRESA', ''),
            },
        )
        return empresa
