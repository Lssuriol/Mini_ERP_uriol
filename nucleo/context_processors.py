"""Context processors: inyectan datos disponibles en todos los templates."""


from django.conf import settings

from .models import Empresa


def datos_empresa_contexto():
    """Datos de la empresa listos para usar en templates (web y correos)."""
    empresa = Empresa.actual()
    return {
        'empresa': empresa,
        'nombre_sistema': empresa.nombre_sistema,
        'nombre_empresa': empresa.nombre_mostrado,
        'razon_social_empresa': empresa.razon_social,
        'ruc_empresa': empresa.ruc,
        'direccion_empresa': empresa.direccion,
    }


def datos_globales(request):
    """Expone datos de la empresa y alertas de stock a todos los templates."""
    contexto = datos_empresa_contexto()
    contexto['v'] = getattr(settings, 'VERSION_ESTATICOS', '1')

    if request.user.is_authenticated:
        from django.db.models import F

        from almacen.models import Producto
        # Misma regla que "Productos por reponer" en Inicio: el mínimo de cada producto
        contexto['total_alertas_stock'] = Producto.objects.filter(
            activo=True,
            stock_actual__lte=F('stock_minimo'),
        ).count()

    return contexto
