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
