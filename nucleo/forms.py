"""Formularios de la app núcleo."""

from django import forms

from .models import Empresa

# Secciones de la página de configuración: (título, descripción, campos)
SECCIONES = [
    ('Tu empresa', 'Estos datos salen en los tickets, comprobantes y correos.', [
        'razon_social', 'nombre_comercial', 'ruc', 'direccion', 'telefono', 'email', 'logo', 'eslogan',
    ]),
    ('Qué vendes', 'Elige tu tipo de negocio y el sistema te muestra solo lo que necesitas.', [
        'rubro', 'usa_variantes', 'etiqueta_variante', 'usa_vencimientos', 'usa_busqueda_alimentos',
    ]),
    ('Precios al vender', 'Elige si vendes por mayor y si en la caja se puede rebajar un precio.', [
        'usa_precio_mayor', 'permite_cambiar_precio',
    ]),
    ('Comprobantes que entregas', 'Marca los que usa tu negocio. En la caja solo aparecerán estos.', [
        'emite_boleta', 'emite_factura', 'emite_nota_venta', 'comprobante_predeterminado', 'envia_sunat',
        'tasa_igv', 'imprime_automaticamente',
    ]),
    ('Formas de pago que aceptas', 'En la caja solo aparecerán las que marques.', [
        'acepta_efectivo', 'acepta_tarjeta', 'acepta_yape_plin', 'acepta_transferencia', 'pide_datos_tarjeta',
    ]),
    ('Apariencia', 'Los colores de tu marca. Los cambios se ven al guardar.', [
        'color_principal', 'color_acento', 'nombre_sistema',
    ]),
]


class FormularioEmpresa(forms.ModelForm):
    """Configuración general del negocio (solo Administrador)."""

    quitar_logo = forms.BooleanField(required=False, label='Quitar el logo actual')

    class Meta:
        model = Empresa
        fields = [campo for _, _, campos in SECCIONES for campo in campos]
        widgets = {
            'logo': forms.FileInput(attrs={'accept': 'image/*'}),
            'color_principal': forms.TextInput(attrs={'type': 'color'}),
            'color_acento': forms.TextInput(attrs={'type': 'color'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre, campo in self.fields.items():
            es_especial = isinstance(campo.widget, (forms.CheckboxInput, forms.ClearableFileInput))
            if not es_especial and nombre not in ('color_principal', 'color_acento', 'quitar_logo'):
                campo.widget.attrs['class'] = 'campo-formulario'

    def save(self, commit=True):
        empresa = super().save(commit=False)
        if self.cleaned_data.get('quitar_logo') and not self.files.get('logo'):
            empresa.logo = None
        if commit:
            empresa.save()
        return empresa

    def secciones(self):
        return [
            {
                'titulo': titulo, 'descripcion': descripcion,
                'campos': [self[c] for c in campos] + (
                    [self['quitar_logo']] if 'logo' in campos and self.instance.logo else []
                ),
            }
            for titulo, descripcion, campos in SECCIONES
        ]

    def clean(self):
        datos = super().clean()
        comprobantes = {
            'BOLETA': datos.get('emite_boleta'),
            'FACTURA': datos.get('emite_factura'),
            'NOTA_VENTA': datos.get('emite_nota_venta'),
        }
        if not any(comprobantes.values()):
            self.add_error('emite_boleta', 'Marca al menos un comprobante.')
        elif not comprobantes.get(datos.get('comprobante_predeterminado')):
            self.add_error(
                'comprobante_predeterminado',
                'Este comprobante no está marcado arriba. Elige uno de los que sí entregas.',
            )

        if not any(datos.get(c) for c in ('acepta_efectivo', 'acepta_tarjeta', 'acepta_yape_plin', 'acepta_transferencia')):
            self.add_error('acepta_efectivo', 'Marca al menos una forma de pago.')

        for campo in ('color_principal', 'color_acento'):
            if datos.get(campo):
                datos[campo] = datos[campo].lower()
        return datos
