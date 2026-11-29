"""
Rubros de negocio soportados por el ERP.

Cada rubro define una configuración inicial sugerida (qué módulos se
activan, qué categorías y unidades de medida se proponen). El administrador
puede ajustar cada opción por separado en "Datos de la empresa".
"""

RUBROS = {
    'MINIMARKET': {
        'nombre': 'Minimarket / bodega / abarrotes',
        'usa_vencimientos': True,
        'usa_variantes': False,
        'usa_busqueda_alimentos': True,
        'etiqueta_variante': 'Presentación',
        'unidades': ['UND', 'KG', 'LT', 'CAJA', 'PAQUETE', 'SIXPACK', 'DOCENA', 'BOLSA'],
        'categorias': [
            ('Abarrotes', 'Productos de primera necesidad y despensa'),
            ('Bebidas', 'Gaseosas, jugos, agua y bebidas en general'),
            ('Lácteos', 'Leche, yogurt, quesos y derivados'),
            ('Limpieza', 'Productos de limpieza para el hogar'),
            ('Cuidado personal', 'Higiene y cuidado personal'),
            ('Snacks', 'Galletas, golosinas y piqueos'),
        ],
    },
    'ROPA': {
        'nombre': 'Ropa, calzado y disfraces',
        'usa_vencimientos': False,
        'usa_variantes': True,
        'usa_busqueda_alimentos': False,
        'etiqueta_variante': 'Talla / color',
        'unidades': ['UND', 'PAR', 'JUEGO', 'SET', 'DOCENA', 'CAJA'],
        'categorias': [
            ('Disfraces infantiles', 'Disfraces para niños y niñas'),
            ('Disfraces adultos', 'Disfraces para adultos'),
            ('Accesorios', 'Máscaras, pelucas, sombreros y complementos'),
            ('Maquillaje', 'Maquillaje artístico y de fantasía'),
            ('Decoración', 'Artículos de decoración para fiestas'),
        ],
    },
    'FERRETERIA': {
        'nombre': 'Ferretería / materiales',
        'usa_vencimientos': False,
        'usa_variantes': True,
        'usa_busqueda_alimentos': False,
        'etiqueta_variante': 'Medida / modelo',
        'unidades': ['UND', 'CAJA', 'PAQUETE', 'METRO', 'ROLLO', 'KG', 'GALON', 'JUEGO'],
        'categorias': [
            ('Herramientas', 'Herramientas manuales y eléctricas'),
            ('Electricidad', 'Cables, interruptores y accesorios eléctricos'),
            ('Gasfitería', 'Tuberías, llaves y accesorios'),
            ('Pinturas', 'Pinturas, solventes y accesorios'),
            ('Fijaciones', 'Clavos, tornillos, pernos y tarugos'),
        ],
    },
    'GENERAL': {
        'nombre': 'Comercio general / otro',
        'usa_vencimientos': False,
        'usa_variantes': True,
        'usa_busqueda_alimentos': False,
        'etiqueta_variante': 'Variante',
        'unidades': ['UND', 'CAJA', 'PAQUETE', 'DOCENA', 'JUEGO', 'PAR', 'KG', 'METRO'],
        'categorias': [
            ('General', 'Productos en general'),
        ],
    },
}

OPCIONES_RUBRO = [(clave, datos['nombre']) for clave, datos in RUBROS.items()]


def datos_rubro(clave):
    return RUBROS.get(clave, RUBROS['GENERAL'])
