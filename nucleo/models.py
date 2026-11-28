"""Modelos base compartidos entre las aplicaciones del ERP."""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models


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
    logo = models.ImageField(upload_to='empresa/', blank=True, null=True, verbose_name='Logo')

    class Meta:
        verbose_name = 'Datos de la empresa'
        verbose_name_plural = 'Datos de la empresa'

    def __str__(self):
        return self.nombre_mostrado

    @property
    def nombre_mostrado(self):
        return self.nombre_comercial or self.razon_social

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
