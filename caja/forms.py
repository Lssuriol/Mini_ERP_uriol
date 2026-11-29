"""Formularios del módulo de Caja."""

from django import forms

from nucleo.models import Empresa

from .models import Venta


class FormularioDatosVenta(forms.Form):
    """Datos generales del comprobante, previos al armado del carrito en el POS."""

    tipo_comprobante = forms.ChoiceField(
        choices=Venta.TipoComprobante.choices,
        widget=forms.Select(attrs={'class': 'campo-formulario'}),
        label='Comprobante',
    )
    metodo_pago = forms.ChoiceField(
        choices=Venta.MetodoPago.choices,
        widget=forms.Select(attrs={'class': 'campo-formulario'}),
        label='Forma de pago',
    )
    cliente_nombre = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'campo-formulario', 'placeholder': 'Cliente varios'}),
        label='Nombre del cliente',
    )
    cliente_documento = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'campo-formulario', 'placeholder': 'DNI o RUC (opcional)', 'inputmode': 'numeric'}),
        label='DNI o RUC del cliente',
    )
    cliente_email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'campo-formulario', 'placeholder': 'Para enviarle su comprobante'}),
        label='Correo del cliente (opcional)',
    )

    comentario = forms.CharField(
        required=False,
        max_length=255,
        widget=forms.Textarea(attrs={
            'class': 'campo-formulario', 'rows': 2, 'maxlength': 255,
            'placeholder': 'Ej.: Recoge mañana en tienda',
        }),
        label='Comentario (opcional)',
        help_text='Solo lo ve tu equipo, no sale en el ticket.',
    )

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        empresa = empresa or Empresa.actual()
        comprobantes = empresa.comprobantes_habilitados()
        metodos = empresa.metodos_pago_habilitados()
        self.fields['tipo_comprobante'].choices = comprobantes
        self.fields['metodo_pago'].choices = metodos
        self.fields['tipo_comprobante'].initial = empresa.comprobante_predeterminado
        self.fields['metodo_pago'].initial = metodos[0][0] if metodos else None
        # Si solo hay una opción no tiene sentido mostrar una lista para elegir
        self.comprobante_unico = comprobantes[0][1] if len(comprobantes) == 1 else ''
        self.metodo_unico = metodos[0][1] if len(metodos) == 1 else ''
        if self.comprobante_unico:
            self.fields['tipo_comprobante'].widget = forms.HiddenInput()
        if self.metodo_unico:
            self.fields['metodo_pago'].widget = forms.HiddenInput()
        # El correo solo sirve para enviar comprobantes electrónicos
        if not empresa.emite_comprobantes_sunat:
            del self.fields['cliente_email']


class FormularioAnulacionVenta(forms.Form):
    motivo_anulacion = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'campo-formulario', 'rows': 3}),
        label='¿Por qué se anula esta venta?',
    )
