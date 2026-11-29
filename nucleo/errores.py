"""
Páginas de error del sistema.

Cada error (del lado del usuario 4xx o del servidor 5xx) muestra una página propia que
explica en lenguaje simple qué pasó y qué hacer. Si la petición viene de una pantalla que
espera datos (la caja, los buscadores), se responde en JSON con el mismo mensaje.

Se conectan en configuracion/urls.py (handler400/403/404/500), en settings.CSRF_FAILURE_VIEW
y en el middleware PaginasDeError (405 y modo mantenimiento).
"""

import logging
import sys
from functools import lru_cache

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import DatabaseError, InterfaceError, OperationalError
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone

logger = logging.getLogger(__name__)

# Qué se muestra en cada caso. 'acciones': inicio, atras, recargar, ingresar.
ERRORES = {
    'solicitud': {
        'codigo': 400, 'icono': 'alerta',
        'titulo': 'No se pudo procesar lo que enviaste',
        'mensaje': 'Los datos llegaron incompletos o con un formato que el sistema no reconoce.',
        'sugerencias': ['Vuelve a la página anterior y repite la operación.',
                        'Si usaste un enlace guardado o copiado, ábrelo de nuevo desde el menú.'],
        'acciones': ['atras', 'inicio'],
    },
    'permiso': {
        'codigo': 403, 'icono': 'candado',
        'titulo': 'No tienes acceso a esta sección',
        'mensaje': 'Tu usuario no tiene permiso para ver esta página.',
        'sugerencias': ['Si necesitas usarla, pide al administrador del negocio que revise tu rol en Usuarios.',
                        'Puede que hayas ingresado con otro usuario: revisa tu nombre arriba a la derecha.'],
        'acciones': ['inicio', 'atras'],
        'sin_soporte': True,
    },
    'caducada': {
        'codigo': 403, 'icono': 'reloj',
        'titulo': 'La página caducó',
        'mensaje': 'Por seguridad, el formulario dejó de ser válido. Suele pasar cuando la página estuvo '
                   'abierta mucho tiempo o se cerró la sesión en otra pestaña.',
        'sugerencias': ['Vuelve atrás, recarga la página (tecla F5) y repite la operación.',
                        'Si te pide ingresar de nuevo, hazlo con tu usuario y contraseña.',
                        'Lo que no llegaste a guardar no se registró: revísalo antes de repetirlo.'],
        'acciones': ['atras', 'inicio'],
    },
    'no_encontrada': {
        'codigo': 404, 'icono': 'buscar',
        'titulo': 'No encontramos esta página',
        'mensaje': 'La dirección no existe o lo que buscas fue eliminado (por ejemplo, un producto o usuario borrado).',
        'sugerencias': ['Revisa que la dirección esté bien escrita.',
                        'Usa el menú para llegar a la sección que buscas.'],
        'acciones': ['inicio', 'atras'],
    },
    'metodo': {
        'codigo': 405, 'icono': 'alerta',
        'titulo': 'Esta acción no se puede abrir así',
        'mensaje': 'Esta dirección solo funciona al pulsar un botón dentro del sistema, no abriéndola directamente.',
        'sugerencias': ['Vuelve a la página anterior y usa el botón correspondiente.'],
        'acciones': ['atras', 'inicio'],
        'sin_soporte': True,
    },
    'muy_grande': {
        'codigo': 413, 'icono': 'archivo',
        'titulo': 'Lo que enviaste es demasiado grande',
        'mensaje': 'El archivo o los datos superan el tamaño que acepta el sistema.',
        'sugerencias': ['Si subiste una imagen (logo o foto de producto), usa una más liviana.',
                        'Puedes reducirla tomando una captura de pantalla o con cualquier editor de fotos.'],
        'acciones': ['atras', 'inicio'],
    },
    'servidor': {
        'codigo': 500, 'icono': 'error',
        'titulo': 'Ocurrió un error en el sistema',
        'mensaje': 'No se pudo completar lo que pediste por un problema del sistema, no por algo que hayas hecho mal.',
        'sugerencias': ['Vuelve a intentarlo en unos minutos.',
                        'Si estabas registrando una venta, revisa en Ventas realizadas si quedó guardada antes de repetirla.',
                        'Si el error se repite, avisa a soporte técnico qué estabas haciendo y la hora que aparece abajo.'],
        'acciones': ['recargar', 'inicio'],
        'mostrar_hora': True,
    },
    'base_datos': {
        'codigo': 503, 'icono': 'conexion',
        'titulo': 'No se pudo conectar con la base de datos',
        'mensaje': 'El sistema no logra comunicarse con el lugar donde se guarda la información. '
                   'Suele ser algo pasajero. Tus datos están a salvo.',
        'sugerencias': ['Espera un minuto y pulsa Reintentar.',
                        'Si estabas registrando una venta, revisa en Ventas realizadas si quedó guardada antes de repetirla.',
                        'Si pasan varios minutos y sigue igual, avisa a soporte técnico.'],
        'acciones': ['recargar'],
        'mostrar_hora': True,
    },
    'mantenimiento': {
        'codigo': 503, 'icono': 'herramienta',
        'titulo': 'Sistema en mantenimiento',
        'mensaje': 'Estamos actualizando el sistema. Volverá a estar disponible en unos minutos.',
        'sugerencias': ['Espera unos minutos y pulsa Reintentar.'],
        'acciones': ['recargar'],
    },
}


def _quiere_json(request):
    """La caja, los buscadores y los botones que usan fetch() piden datos (JSON), no una página."""
    ruta = request.path
    return (
        request.headers.get('Sec-Fetch-Mode') in ('cors', 'same-origin', 'no-cors')
        or request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or '/api/' in ruta
        or ruta.endswith('-json/')
        or 'application/json' in request.headers.get('Accept', '')
        or request.content_type == 'application/json'
    )


@lru_cache(maxsize=1)
def _estilos():
    """CSS de la página de error, leído de los archivos fuente (no depende de collectstatic)."""
    from django.contrib.staticfiles import finders
    partes = []
    for nombre in ('css/variables.css', 'css/layout.css', 'css/formularios.css', 'css/componentes.css', 'css/errores.css'):
        ruta = finders.find(nombre)
        if ruta:
            with open(ruta, encoding='utf-8') as archivo:
                partes.append(archivo.read())
    return '\n'.join(partes)


def _datos_empresa():
    """Nombre y colores de la empresa, si la base de datos responde."""
    try:
        from .context_processors import datos_empresa_contexto
        return datos_empresa_contexto()
    except Exception:  # sin base de datos la página igual debe mostrarse
        return {}


def pagina_error(request, clave, detalle='', usar_base_datos=True):
    """Arma la respuesta (página o JSON) para el error indicado."""
    error = ERRORES[clave]
    mensaje = detalle or error['mensaje']

    if request is not None and _quiere_json(request):
        return JsonResponse(
            {'exito': False, 'error': error['codigo'], 'mensaje': f"{error['titulo']}. {mensaje}"},
            status=error['codigo'],
        )

    contexto = _datos_empresa() if usar_base_datos else {}
    usuario = getattr(request, 'user', None) if usar_base_datos else None
    contexto.update({
        **error,
        'mensaje': mensaje,
        'clave': clave,
        'estilos': _estilos(),
        'conectado': bool(usuario and usuario.is_authenticated),
        'hora': timezone.localtime().strftime('%d/%m/%Y %H:%M') if error.get('mostrar_hora') else '',
    })
    try:
        html = render_to_string('errores/error.html', contexto, request=None)
    except Exception:  # último recurso: nunca fallar al mostrar un error
        logger.exception('No se pudo dibujar la página de error')
        html = f"<h1>{error['titulo']}</h1><p>{mensaje}</p><p><a href=\"/\">Volver al inicio</a></p>"
    respuesta = HttpResponse(html, status=error['codigo'])
    if error['codigo'] == 503:
        respuesta['Retry-After'] = '60'
    return respuesta


# --- Manejadores que usa Django -------------------------------------------------

def error_400(request, exception=None):
    if isinstance(exception, RequestDataTooBig):
        return pagina_error(request, 'muy_grande')
    return pagina_error(request, 'solicitud')


def error_403(request, exception=None):
    return pagina_error(request, 'permiso')


def error_csrf(request, reason=''):
    return pagina_error(request, 'caducada')


def error_404(request, exception=None):
    return pagina_error(request, 'no_encontrada')


def error_500(request):
    """Si la causa es la base de datos, se explica como tal (y no se vuelve a consultarla)."""
    excepcion = sys.exc_info()[1]
    if isinstance(excepcion, (OperationalError, InterfaceError)):
        return pagina_error(request, 'base_datos', usar_base_datos=False)
    sin_bd = isinstance(excepcion, DatabaseError)
    return pagina_error(request, 'servidor', usar_base_datos=not sin_bd)


class PaginasDeError:
    """
    - Modo mantenimiento (MODO_MANTENIMIENTO=True en el .env): todos ven la página de mantenimiento.
    - Respuestas 405 vacías (botones que solo aceptan POST abiertos como enlace): se muestra una página.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, 'MODO_MANTENIMIENTO', False) and not request.path.startswith(settings.STATIC_URL):
            return pagina_error(request, 'mantenimiento', usar_base_datos=False)

        respuesta = self.get_response(request)
        if respuesta.status_code == 405 and not respuesta.content:
            permitidos = respuesta.get('Allow')
            respuesta = pagina_error(request, 'metodo')
            if permitidos:
                respuesta['Allow'] = permitidos
        return respuesta
