"""Formularios del módulo de Almacén: productos, categorías y movimientos manuales."""

from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from django import forms
from django.core.files.base import ContentFile
from django.utils.text import slugify

from nucleo.models import Empresa

from .models import Categoria, MovimientoInventario, Producto


def separar_variantes(texto):
    """Convierte "S, M, L" o una variante por línea en una lista sin repetidos."""
    partes = [p.strip() for linea in (texto or '').splitlines() for p in linea.split(',')]
    vistas, resultado = set(), []
    for parte in partes:
        if parte and parte.lower() not in vistas:
            vistas.add(parte.lower())
            resultado.append(parte)
    return resultado


class FormularioCategoria(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ['nombre', 'descripcion', 'activa']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'campo-formulario'}),
            'descripcion': forms.Textarea(attrs={'class': 'campo-formulario', 'rows': 3}),
        }


class FormularioProducto(forms.ModelForm):
    variantes_multiples = forms.CharField(
        required=False,
        label='Crear varias variantes a la vez',
        widget=forms.Textarea(attrs={'class': 'campo-formulario', 'rows': 2, 'placeholder': 'Ej.: S, M, L, XL'}),
        help_text='Separa con comas o una por línea. Se creará un producto por cada variante, '
                  'cada uno con su propio código y stock.',
    )
    imagen_url = forms.URLField(
        required=False,
        label='Link de imagen (opcional)',
        widget=forms.URLInput(attrs={'class': 'campo-formulario', 'placeholder': 'https://...'}),
    )

    class Meta:
        model = Producto
        fields = [
            'codigo', 'nombre', 'variante', 'marca', 'descripcion', 'categoria', 'imagen',
            'precio_compra', 'precio_venta', 'precio_mayor', 'cantidad_mayor',
            'afectacion_igv', 'stock_minimo', 'unidad_medida', 'activo',
            'es_perecedero',
        ]
        widgets = {
            'codigo': forms.TextInput(attrs={'class': 'campo-formulario', 'placeholder': 'Vacío = se genera automáticamente'}),
            'nombre': forms.TextInput(attrs={'class': 'campo-formulario'}),
            'variante': forms.TextInput(attrs={'class': 'campo-formulario'}),
            'marca': forms.TextInput(attrs={'class': 'campo-formulario', 'placeholder': 'Opcional'}),
            'descripcion': forms.Textarea(attrs={'class': 'campo-formulario', 'rows': 3}),
            'categoria': forms.Select(attrs={'class': 'campo-formulario'}),
            'imagen': forms.ClearableFileInput(attrs={'class': 'campo-formulario', 'accept': 'image/*'}),
            'precio_compra': forms.NumberInput(attrs={'class': 'campo-formulario', 'step': '0.01'}),
            'precio_venta': forms.NumberInput(attrs={'class': 'campo-formulario', 'step': '0.01'}),
            'precio_mayor': forms.NumberInput(attrs={'class': 'campo-formulario', 'step': '0.01', 'placeholder': 'Opcional'}),
            'cantidad_mayor': forms.NumberInput(attrs={'class': 'campo-formulario', 'min': '2', 'placeholder': 'Ej.: 6'}),
            'afectacion_igv': forms.Select(attrs={'class': 'campo-formulario'}),
            'stock_minimo': forms.NumberInput(attrs={'class': 'campo-formulario'}),
            'unidad_medida': forms.TextInput(attrs={'class': 'campo-formulario', 'list': 'unidades-sugeridas'}),
            'es_perecedero': forms.CheckboxInput(attrs={'class': 'campo-formulario-checkbox'}),
        }

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa or Empresa.actual()
        self.fields['codigo'].required = False
        self.fields['categoria'].required = False
        self.fields['categoria'].empty_label = 'Sin categoría'
        self.fields['categoria'].queryset = Categoria.objects.filter(activa=True) | Categoria.objects.filter(
            pk=getattr(self.instance, 'categoria_id', None)
        )

        if self.empresa.usa_variantes:
            self.fields['variante'].label = self.empresa.etiqueta_variante
            self.fields['variante'].widget.attrs['placeholder'] = 'Opcional. Ej.: M, Rojo, 1/2 pulgada'
        else:
            del self.fields['variante']
        # Las variantes múltiples solo tienen sentido al crear un producto nuevo
        if not self.empresa.usa_variantes or self.instance.pk:
            del self.fields['variantes_multiples']
        if not self.empresa.usa_vencimientos:
            del self.fields['es_perecedero']
        if not self.empresa.usa_precio_mayor:
            del self.fields['precio_mayor']
            del self.fields['cantidad_mayor']

    def clean_codigo(self):
        codigo = (self.cleaned_data.get('codigo') or '').strip()
        if not codigo:
            return ''
        qs = Producto.objects.filter(codigo__iexact=codigo)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
            
        if qs.exists():
            raise forms.ValidationError(f"Ya existe un producto registrado con el código '{codigo}'.")
        return codigo

    def clean_imagen_url(self):
        url = (self.cleaned_data.get('imagen_url') or '').strip()
        if not url:
            return ''

        try:
            with urlopen(url, timeout=10) as respuesta:
                content_type = respuesta.headers.get('Content-Type', '')
                if not content_type.startswith('image/'):
                    raise forms.ValidationError('La URL debe apuntar a una imagen válida.')
                datos = respuesta.read(1024)
                if not datos:
                    raise forms.ValidationError('La URL no devolvió datos de imagen.')
        except forms.ValidationError:
            raise
        except Exception:
            raise forms.ValidationError('No se pudo cargar la imagen desde la URL ingresada.')

        return url

    def clean(self):
        datos_limpios = super().clean()
        precio_compra = datos_limpios.get('precio_compra')
        precio_venta = datos_limpios.get('precio_venta')

        if precio_compra is not None and precio_venta is not None and precio_venta < precio_compra:
            self.add_error('precio_venta', 'El precio de venta no puede ser menor al precio de compra.')

        if 'precio_mayor' in self.fields:
            precio_mayor = datos_limpios.get('precio_mayor')
            cantidad_mayor = datos_limpios.get('cantidad_mayor')
            if precio_mayor and not cantidad_mayor:
                self.add_error('cantidad_mayor', 'Indica desde cuántas unidades se cobra el precio por mayor.')
            elif cantidad_mayor and not precio_mayor:
                self.add_error('precio_mayor', 'Indica el precio por mayor, o deja vacíos los dos campos.')
            elif precio_mayor:
                if cantidad_mayor < 2:
                    self.add_error('cantidad_mayor', 'El precio por mayor se aplica desde 2 unidades o más.')
                if precio_venta is not None and precio_mayor >= precio_venta:
                    self.add_error('precio_mayor', 'El precio por mayor debe ser menor al precio de venta.')

        self.lista_variantes = separar_variantes(datos_limpios.get('variantes_multiples'))
        codigo_base = datos_limpios.get('codigo')
        if self.lista_variantes and codigo_base:
            codigos = [self._codigo_variante(codigo_base, v) for v in self.lista_variantes]
            if len({c.lower() for c in codigos}) != len(codigos):
                self.add_error('variantes_multiples', 'Dos variantes generan el mismo código; usa nombres distintos.')
            existentes = list(Producto.objects.filter(codigo__in=codigos).values_list('codigo', flat=True))
            if existentes:
                self.add_error('codigo', 'Ya existen productos con los códigos: ' + ', '.join(existentes) + '.')

        return datos_limpios

    @staticmethod
    def _codigo_variante(codigo_base, variante):
        sufijo = slugify(variante).upper().replace('-', '')[:10] or 'V'
        return f'{codigo_base}-{sufijo}'[:30]

    def guardar_variantes(self):
        """
        Crea un producto por cada variante indicada en "variantes_multiples".
        Devuelve la lista de productos creados (vacía si no se pidieron variantes).
        """
        if not getattr(self, 'lista_variantes', None):
            return []

        codigo_base = self.cleaned_data.get('codigo')
        creados = []
        for indice, variante in enumerate(self.lista_variantes):
            if indice == 0:
                producto = self.save(commit=False)
            else:
                producto = Producto.objects.get(pk=creados[0].pk)
                producto.pk = None
            producto.variante = variante
            producto.codigo = self._codigo_variante(codigo_base, variante) if codigo_base else Producto.generar_codigo()
            producto.stock_actual = 0
            producto.save()
            creados.append(producto)
        return creados

    def save(self, commit=True):
        instancia = super().save(commit=False)
        imagen_url = (self.cleaned_data.get('imagen_url') or '').strip()
        imagen_subida = self.files.get('imagen')

        if imagen_url and not imagen_subida:
            try:
                with urlopen(imagen_url, timeout=10) as respuesta:
                    datos = respuesta.read()
            except Exception as error:
                raise forms.ValidationError('No se pudo descargar la imagen desde la URL ingresada.') from error

            if not datos:
                raise forms.ValidationError('La URL no devolvió datos de imagen.')

            ruta = Path(urlparse(imagen_url).path)
            extension = ruta.suffix.lower() if ruta.suffix else '.jpg'
            if extension not in {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}:
                extension = '.jpg'

            nombre_archivo = f"{slugify(instancia.nombre or 'producto')}{extension}"
            instancia.imagen.save(nombre_archivo, ContentFile(datos), save=False)

        if not instancia.codigo:
            instancia.codigo = Producto.generar_codigo()

        if commit:
            instancia.save()

        return instancia


class FormularioMovimientoManual(forms.Form):
    """Formulario para registrar entradas de mercadería o ajustes/mermas manuales."""

    OPCIONES_TIPO = [
        (MovimientoInventario.TipoMovimiento.ENTRADA, 'Llegó mercadería (sumar unidades)'),
        (MovimientoInventario.TipoMovimiento.MERMA, 'Producto dañado o perdido (restar unidades)'),
        (MovimientoInventario.TipoMovimiento.AJUSTE, 'Corregir stock: hay menos de lo registrado (restar)'),
    ]

    producto = forms.ModelChoiceField(
        queryset=Producto.objects.filter(activo=True).order_by('nombre'),
        widget=forms.HiddenInput(attrs={'id': 'id_producto_hidden'}),
        label='Producto',
    )
    tipo_movimiento = forms.ChoiceField(
        choices=OPCIONES_TIPO,
        widget=forms.Select(attrs={'class': 'campo-formulario'}),
        label='¿Qué pasó?',
    )
    cantidad = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'campo-formulario'}),
        label='Cantidad',
    )
    motivo = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'campo-formulario', 'placeholder': 'Ej.: Factura del proveedor 123'}),
        label='Nota (opcional)',
    )
    numero_lote = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'campo-formulario', 'placeholder': 'Ej. L-001 (Opcional)'}),
        label='Número de lote',
    )
    fecha_vencimiento = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'class': 'campo-formulario', 'type': 'date'}),
        label='Fecha de vencimiento (Opcional)',
    )

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa or Empresa.actual()
        if not self.empresa.usa_vencimientos:
            del self.fields['numero_lote']
            del self.fields['fecha_vencimiento']

    def clean(self):
        datos_limpios = super().clean()
        producto = datos_limpios.get('producto')
        tipo_movimiento = datos_limpios.get('tipo_movimiento')
        fecha_vencimiento = datos_limpios.get('fecha_vencimiento')

        if (self.empresa.usa_vencimientos and producto
                and tipo_movimiento == MovimientoInventario.TipoMovimiento.ENTRADA):
            if producto.es_perecedero and not fecha_vencimiento:
                self.add_error('fecha_vencimiento', 'La fecha de vencimiento es obligatoria para productos perecederos.')

        return datos_limpios
