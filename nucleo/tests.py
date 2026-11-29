"""Pruebas de las páginas de ayuda: manual de uso y guía de facturación electrónica."""

from django.test import TestCase, override_settings

from usuarios.models import Usuario

ESTATICOS_SIMPLES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


@override_settings(STORAGES=ESTATICOS_SIMPLES)
class AyudaTests(TestCase):
    def _entrar(self, rol):
        usuario = Usuario.objects.create_user(username=f'u_{rol.lower()}', password='x', rol=rol)
        self.client.force_login(usuario)
        return usuario

    def test_mi_perfil_enlaza_manual_y_guia_para_administrador(self):
        self._entrar(Usuario.Rol.ADMINISTRADOR)
        html = self.client.get('/usuarios/mi-perfil/').content.decode()
        self.assertIn('/configuracion/ayuda/manual/', html)
        self.assertIn('/configuracion/ayuda/guia-facturacion-electronica/', html)

    def test_cajero_ve_el_manual_pero_no_la_guia(self):
        self._entrar(Usuario.Rol.CAJERO)
        html = self.client.get('/usuarios/mi-perfil/').content.decode()
        self.assertIn('/configuracion/ayuda/manual/', html)
        self.assertNotIn('guia-facturacion-electronica', html)
        self.assertEqual(self.client.get('/configuracion/ayuda/guia-facturacion-electronica/').status_code, 403)

    def test_manual_se_muestra_a_todos_los_roles(self):
        for rol in Usuario.Rol.values:
            with self.subTest(rol=rol):
                self._entrar(rol)
                respuesta = self.client.get('/configuracion/ayuda/manual/')
                self.assertEqual(respuesta.status_code, 200)
                html = respuesta.content.decode()
                self.assertIn('Problemas frecuentes', html)
                self.assertEqual('guia-facturacion-electronica' in html, rol == Usuario.Rol.ADMINISTRADOR)

    def test_manual_pide_iniciar_sesion(self):
        respuesta = self.client.get('/configuracion/ayuda/manual/')
        self.assertEqual(respuesta.status_code, 302)

    def test_guia_se_abre_como_pdf(self):
        self._entrar(Usuario.Rol.ADMINISTRADOR)
        respuesta = self.client.get('/configuracion/ayuda/guia-facturacion-electronica/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta['Content-Type'], 'application/pdf')
        self.assertTrue(respuesta['Content-Disposition'].startswith('inline'))
        self.assertTrue(b''.join(respuesta.streaming_content).startswith(b'%PDF'))


SOPORTE = {'SOPORTE_NOMBRE': 'Soporte Demo', 'SOPORTE_WHATSAPP': '987 654 321',
           'SOPORTE_EMAIL': 'soporte@ejemplo.com', 'SOPORTE_HORARIO': 'Lunes a sábado'}
SIN_SOPORTE = {'SOPORTE_NOMBRE': '', 'SOPORTE_WHATSAPP': '', 'SOPORTE_EMAIL': '', 'SOPORTE_HORARIO': ''}


@override_settings(STORAGES=ESTATICOS_SIMPLES, **SOPORTE)
class SoporteTests(TestCase):
    def setUp(self):
        self.client.force_login(Usuario.objects.create_user(username='cajero', password='x', rol=Usuario.Rol.CAJERO))

    def test_mi_perfil_muestra_whatsapp_llamada_y_correo(self):
        html = self.client.get('/usuarios/mi-perfil/').content.decode()
        self.assertIn('https://wa.me/51987654321?text=', html)
        self.assertIn('tel:+51987654321', html)
        self.assertIn('+51 987 654 321', html)
        self.assertIn('mailto:soporte@ejemplo.com', html)
        self.assertIn('Lunes a sábado', html)

    def test_manual_tiene_seccion_de_soporte(self):
        html = self.client.get('/configuracion/ayuda/manual/').content.decode()
        self.assertIn('id="soporte-tecnico"', html)
        self.assertIn('href="#soporte-tecnico"', html)
        self.assertIn('wa.me/51987654321', html)

    def test_pantalla_de_ingreso_ofrece_soporte(self):
        self.client.logout()
        html = self.client.get('/usuarios/ingresar/').content.decode()
        self.assertIn('wa.me/51987654321', html)

    @override_settings(**SIN_SOPORTE)
    def test_sin_datos_no_se_muestra_nada(self):
        html = self.client.get('/usuarios/mi-perfil/').content.decode()
        self.assertNotIn('wa.me', html)
        self.assertNotIn('class="soporte"', html)
        manual = self.client.get('/configuracion/ayuda/manual/').content.decode()
        self.assertNotIn('href="#soporte-tecnico"', manual)
        self.assertIn('Comunícate con la persona o empresa que instaló el sistema', manual)

    def test_pagina_de_error_ofrece_soporte(self):
        html = self.client.get('/no-existe/').content.decode()
        self.assertIn('wa.me/51987654321', html)


# --- Páginas de error ------------------------------------------------------------

from django.db import OperationalError  # noqa: E402
from django.test import Client  # noqa: E402
from django.urls import include, path  # noqa: E402


def _vista_que_falla(request):
    raise ValueError('falla de prueba')


def _vista_sin_base_de_datos(request):
    raise OperationalError('no se pudo conectar')


# URLs de prueba: las del sistema más dos vistas que fallan a propósito
urlpatterns = [
    path('prueba/falla/', _vista_que_falla),
    path('prueba/sin-bd/', _vista_sin_base_de_datos),
    path('caja/api/falla/', _vista_que_falla),
    path('', include('configuracion.urls')),
]
handler400 = 'nucleo.errores.error_400'
handler403 = 'nucleo.errores.error_403'
handler404 = 'nucleo.errores.error_404'
handler500 = 'nucleo.errores.error_500'


@override_settings(STORAGES=ESTATICOS_SIMPLES, ROOT_URLCONF='nucleo.tests', **SOPORTE)
class PaginasDeErrorTests(TestCase):
    def setUp(self):
        self.cliente = Client(raise_request_exception=False)

    def _entrar(self, rol):
        usuario = Usuario.objects.create_user(username=f'e_{rol.lower()}', password='x', rol=rol)
        self.cliente.force_login(usuario)

    def test_404_pagina_no_encontrada(self):
        r = self.cliente.get('/no-existe/')
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, 'No encontramos esta página', status_code=404)
        self.assertContains(r, 'Error 404', status_code=404)

    def test_403_sin_permiso_no_ofrece_soporte(self):
        self._entrar(Usuario.Rol.CAJERO)
        r = self.cliente.get('/configuracion/empresa/')
        self.assertContains(r, 'No tienes acceso a esta sección', status_code=403)
        self.assertNotContains(r, 'wa.me', status_code=403)

    def test_403_formulario_caducado(self):
        cliente = Client(enforce_csrf_checks=True)
        r = cliente.post('/usuarios/ingresar/', {'username': 'a', 'password': 'b'})
        self.assertContains(r, 'La página caducó', status_code=403)

    def test_405_boton_abierto_como_enlace(self):
        self._entrar(Usuario.Rol.ADMINISTRADOR)
        r = self.cliente.get('/almacen/categorias/sugeridas/')
        self.assertContains(r, 'Esta acción no se puede abrir así', status_code=405)
        self.assertEqual(r['Allow'], 'POST')

    @override_settings(ALLOWED_HOSTS=['testserver'])
    def test_400_solicitud_invalida(self):
        r = self.cliente.get('/usuarios/ingresar/', HTTP_HOST='sitio-desconocido.com')
        self.assertContains(r, 'No se pudo procesar lo que enviaste', status_code=400)

    @override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=100)
    def test_413_datos_demasiado_grandes(self):
        r = self.cliente.post('/usuarios/ingresar/', {'username': 'x' * 500, 'password': 'y'})
        self.assertContains(r, 'Lo que enviaste es demasiado grande', status_code=413)

    def test_500_error_del_sistema_muestra_hora_y_soporte(self):
        r = self.cliente.get('/prueba/falla/')
        self.assertContains(r, 'Ocurrió un error en el sistema', status_code=500)
        self.assertContains(r, 'Fecha y hora del error', status_code=500)
        self.assertContains(r, 'wa.me/51987654321', status_code=500)

    def test_503_sin_base_de_datos(self):
        r = self.cliente.get('/prueba/sin-bd/')
        self.assertContains(r, 'No se pudo conectar con la base de datos', status_code=503)
        self.assertEqual(r['Retry-After'], '60')

    @override_settings(MODO_MANTENIMIENTO=True)
    def test_503_modo_mantenimiento(self):
        r = self.cliente.get('/usuarios/ingresar/')
        self.assertContains(r, 'Sistema en mantenimiento', status_code=503)

    def test_la_caja_recibe_json_y_no_una_pagina(self):
        r = self.cliente.get('/caja/api/falla/')
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r['Content-Type'], 'application/json')
        self.assertFalse(r.json()['exito'])
        self.assertIn('error en el sistema', r.json()['mensaje'])

    def test_peticiones_fetch_reciben_json(self):
        r = self.cliente.get('/no-existe/', HTTP_SEC_FETCH_MODE='cors')
        self.assertEqual(r['Content-Type'], 'application/json')
        self.assertEqual(r.json()['error'], 404)


@override_settings(STORAGES=ESTATICOS_SIMPLES)
class VistaPreviaErroresTests(TestCase):
    def test_administrador_ve_cada_pagina_de_error(self):
        from nucleo.errores import ERRORES
        self.client.force_login(Usuario.objects.create_user(username='adm', password='x', rol=Usuario.Rol.ADMINISTRADOR))
        lista = self.client.get('/configuracion/errores/')
        self.assertEqual(lista.status_code, 200)
        for clave, error in ERRORES.items():
            with self.subTest(clave=clave):
                self.assertContains(lista, f'/configuracion/errores/{clave}/')
                r = self.client.get(f'/configuracion/errores/{clave}/')
                self.assertContains(r, error['titulo'], status_code=error['codigo'])

    def test_cajero_no_puede_verla(self):
        self.client.force_login(Usuario.objects.create_user(username='caj', password='x', rol=Usuario.Rol.CAJERO))
        self.assertEqual(self.client.get('/configuracion/errores/').status_code, 403)


class PaginaErrorSinEstaticosTests(TestCase):
    """Sin haber corrido collectstatic, la página de error igual debe verse con su diseño."""

    def test_error_con_estilos_aunque_falten_los_estaticos(self):
        cliente = Client(raise_request_exception=False)
        with override_settings(ROOT_URLCONF='nucleo.tests'):
            r = cliente.get('/prueba/falla/')
        self.assertContains(r, 'Ocurrió un error en el sistema', status_code=500)
        self.assertContains(r, '.error__titulo', status_code=500)  # CSS en línea
        self.assertNotContains(r, '/static/', status_code=500)
