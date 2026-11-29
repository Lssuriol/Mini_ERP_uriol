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

    def test_pagina_de_error_funciona_sin_base_de_datos(self):
        from django.template.loader import render_to_string
        html = render_to_string('500.html')
        self.assertIn('wa.me/51987654321', html)
