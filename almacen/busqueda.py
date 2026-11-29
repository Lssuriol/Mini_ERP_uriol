"""
Búsqueda de productos compartida por la caja y por Ingresos y salidas.

Ordena los resultados por parecido con lo escrito: primero el código exacto
(lector de código de barras), luego los nombres que empiezan con el texto,
y al final los que solo lo contienen en medio.
"""

from django.db.models import Case, IntegerField, Q, Value, When


def buscar_productos(productos, termino, limite=12):
    """Filtra `productos` (un queryset) por `termino` y los ordena por parecido."""
    termino = (termino or '').strip()
    if not termino:
        return productos.order_by('nombre', 'variante')[:limite]

    # Cada palabra escrita debe aparecer en el nombre, código, variante o marca
    # (así "carne res" encuentra "Carne de Res").
    palabras = termino.split()
    for palabra in palabras:
        productos = productos.filter(
            Q(nombre__icontains=palabra) | Q(codigo__icontains=palabra)
            | Q(variante__icontains=palabra) | Q(marca__icontains=palabra)
        )

    primera = palabras[0]
    productos = productos.annotate(relevancia=Case(
        When(codigo__iexact=termino, then=Value(0)),
        When(nombre__iexact=termino, then=Value(1)),
        When(nombre__istartswith=termino, then=Value(2)),
        When(codigo__istartswith=termino, then=Value(3)),
        When(nombre__istartswith=primera, then=Value(4)),
        When(nombre__icontains=' ' + primera, then=Value(5)),
        When(Q(variante__istartswith=primera) | Q(marca__istartswith=primera), then=Value(6)),
        default=Value(7),
        output_field=IntegerField(),
    ))
    return productos.order_by('relevancia', 'nombre', 'variante')[:limite]
