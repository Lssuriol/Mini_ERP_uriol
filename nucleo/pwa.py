"""
Soporte para instalar el ERP como aplicación (PWA) en Android, iPhone y computadoras.

- manifest:       nombre, colores e íconos de la app (salen de "Configuración").
- icono:          genera el ícono con el logo de la empresa sobre su color principal.
- service_worker: permite instalar la app y muestra una pantalla amable sin internet.
"""

import hashlib
import io
import json

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from .models import Empresa

TAMANOS_ICONO = (180, 192, 512)


def version_icono(empresa):
    """Cambia cuando cambia el logo o el color, para que los celulares tomen el ícono nuevo."""
    base = f'{empresa.logo.name if empresa.logo else ""}|{empresa.color_principal}|{empresa.nombre_mostrado}'
    return hashlib.md5(base.encode()).hexdigest()[:8]


@require_GET
@cache_control(max_age=3600)
def manifest(request):
    empresa = Empresa.actual()
    version = version_icono(empresa)
    iconos = []
    for tamano in TAMANOS_ICONO:
        url = f'/icono-{tamano}.png?v={version}'
        iconos.append({'src': url, 'sizes': f'{tamano}x{tamano}', 'type': 'image/png', 'purpose': 'any'})
        iconos.append({'src': url, 'sizes': f'{tamano}x{tamano}', 'type': 'image/png', 'purpose': 'maskable'})

    datos = {
        'name': empresa.nombre_mostrado,
        'short_name': empresa.nombre_mostrado[:12],
        'description': empresa.nombre_sistema,
        'lang': 'es',
        'start_url': '/?origen=app',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'any',
        'background_color': '#f5f6f8',
        'theme_color': empresa.color_principal,
        'icons': iconos,
        'shortcuts': [
            {'name': 'Vender', 'url': '/caja/punto-de-venta/'},
            {'name': 'Productos', 'url': '/almacen/productos/'},
        ],
    }
    return HttpResponse(json.dumps(datos, ensure_ascii=False), content_type='application/manifest+json')


def _iniciales(nombre):
    palabras = [p for p in nombre.split() if p[:1].isalnum()]
    return ''.join(p[0] for p in palabras[:2]).upper() or 'E'


@require_GET
@cache_control(max_age=86400)
def icono(request, tamano):
    """Ícono cuadrado: logo (o iniciales) centrado sobre el color principal."""
    from PIL import Image, ImageDraw, ImageFont

    tamano = tamano if tamano in TAMANOS_ICONO else 192
    empresa = Empresa.actual()
    fondo = Image.new('RGBA', (tamano, tamano), empresa.color_principal)

    logo = None
    if empresa.logo:
        try:
            with empresa.logo.open('rb') as archivo:
                logo = Image.open(io.BytesIO(archivo.read())).convert('RGBA')
        except Exception:
            logo = None

    if logo is not None:
        # El logo ocupa el 62% para quedar dentro de la "zona segura" de los íconos adaptables
        limite = int(tamano * 0.62)
        logo.thumbnail((limite, limite), Image.LANCZOS)
        fondo.alpha_composite(logo, ((tamano - logo.width) // 2, (tamano - logo.height) // 2))
    else:
        dibujo = ImageDraw.Draw(fondo)
        texto = _iniciales(empresa.nombre_mostrado)
        try:
            fuente = ImageFont.load_default(size=int(tamano * 0.38))
        except TypeError:
            fuente = ImageFont.load_default()
        caja = dibujo.textbbox((0, 0), texto, font=fuente)
        ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
        dibujo.text(
            ((tamano - ancho) / 2 - caja[0], (tamano - alto) / 2 - caja[1]),
            texto, font=fuente, fill=empresa.texto_sobre_principal,
        )

    salida = io.BytesIO()
    fondo.convert('RGB').save(salida, 'PNG', optimize=True)
    return HttpResponse(salida.getvalue(), content_type='image/png')


SERVICE_WORKER = """
// Service worker del ERP: permite instalar la app y responde sin internet.
const CACHE = 'erp-__VERSION__';
const SIN_CONEXION = '/sin-conexion/';

self.addEventListener('install', (evento) => {
  evento.waitUntil(caches.open(CACHE).then((cache) => cache.add(SIN_CONEXION)));
  self.skipWaiting();
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil(
    caches.keys()
      .then((claves) => Promise.all(claves.filter((c) => c !== CACHE).map((c) => caches.delete(c))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (evento) => {
  const pedido = evento.request;
  if (pedido.method !== 'GET') return;
  const url = new URL(pedido.url);
  if (url.origin !== self.location.origin) return;

  // Estilos, scripts e imágenes: se usan los guardados y se actualizan por detrás
  if (url.pathname.startsWith('/static/')) {
    evento.respondWith(
      caches.open(CACHE).then((cache) =>
        cache.match(pedido).then((guardado) => {
          const red = fetch(pedido).then((respuesta) => {
            if (respuesta.ok) cache.put(pedido, respuesta.clone());
            return respuesta;
          }).catch(() => guardado);
          return guardado || red;
        })
      )
    );
    return;
  }

  // Páginas: siempre datos frescos; sin internet se muestra un aviso
  if (pedido.mode === 'navigate') {
    evento.respondWith(fetch(pedido).catch(() => caches.match(SIN_CONEXION)));
  }
});
"""


@require_GET
def service_worker(request):
    version = getattr(settings, 'VERSION_ESTATICOS', '1')
    respuesta = HttpResponse(SERVICE_WORKER.replace('__VERSION__', str(version)),
                             content_type='application/javascript')
    respuesta['Service-Worker-Allowed'] = '/'
    respuesta['Cache-Control'] = 'no-cache'
    return respuesta


@require_GET
def sin_conexion(request):
    return render(request, 'nucleo/sin_conexion.html')
