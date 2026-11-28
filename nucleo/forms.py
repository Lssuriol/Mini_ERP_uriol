"""Formularios de la app núcleo."""

from django import forms

from .models import Empresa


class FormularioEmpresa(forms.ModelForm):
    """Edición de los datos de la empresa (solo Administrador)."""

    class Meta:
        model = Empresa
        fields = [
            'razon_social', 'nombre_comercial', 'ruc', 'direccion',
            'telefono', 'email', 'eslogan', 'nombre_sistema', 'logo',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre, campo in self.fields.items():
            if nombre != 'logo':
                campo.widget.attrs['class'] = 'campo-formulario'
