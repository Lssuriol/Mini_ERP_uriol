"""
Modelos del módulo de facturación electrónica.

Este módulo almacena el estado de los comprobantes electrónicos enviados
a la SUNAT (o a un OSE/PSE) y almacena los enlaces a los archivos PDF, XML y CDR.
"""
import uuid
from django.db import models
from django.utils import timezone
from nucleo.models import ModeloBase
from caja.models import Venta

class EstadoSunatBase(ModeloBase):
    """Campos comunes a todo documento enviado a SUNAT: estado, enlaces y errores."""

    class EstadoEmision(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        ENVIANDO = 'ENVIANDO', 'Enviando'
        ACEPTADA = 'ACEPTADA', 'Aceptada por SUNAT'
        RECHAZADA = 'RECHAZADA', 'Rechazada por SUNAT'
        ERROR = 'ERROR', 'Error de comunicación'

    external_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, help_text="ID único para idempotencia")

    estado_emision = models.CharField(max_length=20, choices=EstadoEmision.choices, default=EstadoEmision.PENDIENTE)

    # URLs retornadas por la API (Nubefact, etc)
    enlace_pdf = models.URLField(max_length=500, blank=True)
    enlace_xml = models.URLField(max_length=500, blank=True)
    enlace_cdr = models.URLField(max_length=500, blank=True)
    hash_sunat = models.CharField(max_length=200, blank=True)

    # Respuestas de error
    codigo_respuesta = models.CharField(max_length=50, blank=True)
    motivo_rechazo = models.TextField(blank=True)
    errores_api = models.TextField(blank=True, help_text="Raw error logs for debugging")

    class Meta:
        abstract = True

    @property
    def aceptada(self):
        return self.estado_emision == self.EstadoEmision.ACEPTADA

    def aplicar_respuesta(self, resultado):
        """Guarda en el registro la respuesta del proveedor (aceptada, rechazada o error de red)."""
        if resultado['exito']:
            data = resultado['data']
            self.estado_emision = self.EstadoEmision.ACEPTADA
            self.enlace_pdf = data.get('enlace') or data.get('enlace_del_pdf') or ''
            self.enlace_xml = data.get('enlace_del_xml') or ''
            self.enlace_cdr = data.get('enlace_del_cdr') or ''
            self.hash_sunat = data.get('sunat_hash') or ''
            self.codigo_respuesta = str(data.get('sunat_responsecode') or '0')
            self.motivo_rechazo = data.get('sunat_description') or ''
            self.errores_api = ''
            return

        errores = resultado.get('error', 'Error desconocido')
        if isinstance(errores, str) and 'Error de red' in errores:
            self.estado_emision = self.EstadoEmision.ERROR
            self.motivo_rechazo = "Problemas de conexión con la API o SUNAT."
        else:
            self.estado_emision = self.EstadoEmision.RECHAZADA
            self.motivo_rechazo = str(errores)
        self.errores_api = str(resultado.get('data', ''))


class ComprobanteElectronico(EstadoSunatBase):
    """
    Representa el estado de emisión electrónica de una Venta.
    Almacena los enlaces devueltos por la API de facturación y errores.
    """
    venta = models.OneToOneField(Venta, on_delete=models.CASCADE, related_name='comprobante_electronico')

    serie = models.CharField(max_length=4, blank=True)
    correlativo = models.IntegerField(null=True, blank=True)

    # Control de correos
    correo_enviado = models.BooleanField(default=False)
    fecha_envio_correo = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.venta.numero_comprobante} - {self.get_estado_emision_display()}"

    def marcar_como_enviado_por_correo(self):
        self.correo_enviado = True
        self.fecha_envio_correo = timezone.now()
        self.save(update_fields=['correo_enviado', 'fecha_envio_correo'])


class NotaCreditoElectronica(EstadoSunatBase):
    """
    Nota de crédito que anula ante SUNAT una boleta o factura ya aceptada
    (tipo 01, "anulación de la operación"). Se crea al anular la venta.
    La serie y el número se fijan al crearla, así un reintento no duplica la nota.
    """
    MOTIVO_ANULACION = '1'  # Catálogo 09 de SUNAT: anulación de la operación

    venta = models.OneToOneField(Venta, on_delete=models.CASCADE, related_name='nota_credito')
    serie = models.CharField(max_length=4)
    numero = models.PositiveIntegerField()
    motivo = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = 'Nota de crédito electrónica'
        verbose_name_plural = 'Notas de crédito electrónicas'
        constraints = [
            models.UniqueConstraint(fields=['serie', 'numero'], name='nota_credito_serie_numero_unica'),
        ]

    @property
    def numero_completo(self):
        return f'{self.serie}-{self.numero:06d}'

    def __str__(self):
        return f"NC {self.numero_completo} ({self.venta.numero_comprobante}) - {self.get_estado_emision_display()}"
