"""Pruebas de precios en la caja: precio por mayor y rebajas, según la configuración del negocio."""

from decimal import Decimal as D
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from almacen.models import Producto
from caja.models import DetalleVenta, Venta
from caja.servicios import procesar_venta
from nucleo.models import Empresa
from usuarios.models import Usuario

ESTATICOS_SIMPLES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


class BasePrecios(TestCase):
    def setUp(self):
        mock.patch('caja.servicios.procesar_emision_electronica').start()
        self.addCleanup(mock.patch.stopall)
        self.cajero = Usuario.objects.create_user(username='cajero', password='x', rol=Usuario.Rol.CAJERO)
        self.empresa = Empresa.actual()
        self.polo = Producto.objects.create(
            codigo='POLO', nombre='Polo', precio_compra=D('20.00'), precio_venta=D('40.00'),
            precio_mayor=D('35.00'), cantidad_mayor=6, stock_actual=50,
        )

    def _configurar(self, mayor=False, rebajas=False):
        self.empresa.usa_precio_mayor = mayor
        self.empresa.permite_cambiar_precio = rebajas
        self.empresa.save()

    def _vender(self, *lineas):
        return procesar_venta(
            carrito=list(lineas), cajero=self.cajero,
            tipo_comprobante=Venta.TipoComprobante.NOTA_VENTA, metodo_pago=Venta.MetodoPago.EFECTIVO,
        )


class PrecioPorMayorTests(BasePrecios):
    def test_sin_venta_por_mayor_siempre_precio_normal(self):
        self._configurar(mayor=False)
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 10})
        self.assertEqual(venta.total, D('400.00'))
        self.assertEqual(venta.detalles.get().tipo_precio, DetalleVenta.TipoPrecio.NORMAL)

    def test_por_mayor_se_aplica_desde_la_cantidad_indicada(self):
        self._configurar(mayor=True)
        self.assertEqual(self._vender({'producto_id': self.polo.id, 'cantidad': 5}).total, D('200.00'))
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 6})
        detalle = venta.detalles.get()
        self.assertEqual(venta.total, D('210.00'))
        self.assertEqual((detalle.tipo_precio, detalle.precio_lista), (DetalleVenta.TipoPrecio.MAYOR, D('40.00')))
        self.assertEqual(detalle.descuento, D('30.00'))

    def test_cajero_puede_elegir_por_mayor_o_precio_normal(self):
        self._configurar(mayor=True)
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 2, 'por_mayor': True})
        self.assertEqual(venta.total, D('70.00'))
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 8, 'por_mayor': False})
        self.assertEqual(venta.total, D('320.00'))

    def test_cantidad_por_mayor_cuenta_todas_las_lineas_del_producto(self):
        self._configurar(mayor=True)
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 4}, {'producto_id': self.polo.id, 'cantidad': 2})
        self.assertEqual(venta.total, D('210.00'))

    def test_no_se_puede_forzar_por_mayor_si_el_negocio_no_lo_usa(self):
        self._configurar(mayor=False)
        with self.assertRaisesMessage(ValidationError, 'no tiene precio por mayor'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 2, 'por_mayor': True})


class RebajaEnCajaTests(BasePrecios):
    def test_precio_fijo_no_acepta_cambios(self):
        self._configurar(rebajas=False)
        with self.assertRaisesMessage(ValidationError, 'no se pueden cambiar'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 1, 'precio': '30', 'motivo': 'DANADO'})
        self.assertEqual(Venta.objects.count(), 0)
        self.polo.refresh_from_db()
        self.assertEqual(self.polo.stock_actual, 50)

    def test_rebaja_de_algunas_unidades_manchadas(self):
        """10 polos: 7 a precio normal y 3 manchados a S/ 30."""
        self._configurar(rebajas=True)
        venta = self._vender(
            {'producto_id': self.polo.id, 'cantidad': 7},
            {'producto_id': self.polo.id, 'cantidad': 3, 'precio': '30.00', 'motivo': 'DANADO', 'nota': 'mancha'},
        )
        self.assertEqual(venta.total, D('370.00'))
        rebajada = venta.detalles.get(tipo_precio=DetalleVenta.TipoPrecio.REBAJA)
        self.assertEqual((rebajada.motivo_rebaja, rebajada.nota_rebaja, rebajada.descuento), ('DANADO', 'mancha', D('30.00')))
        self.polo.refresh_from_db()
        self.assertEqual(self.polo.stock_actual, 40)

    def test_rebaja_sobre_precio_por_mayor(self):
        self._configurar(mayor=True, rebajas=True)
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 6, 'por_mayor': True, 'precio': '33', 'motivo': 'CLIENTE'})
        self.assertEqual(venta.total, D('198.00'))
        with self.assertRaisesMessage(ValidationError, 'solo se puede bajar'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 6, 'precio': '38', 'motivo': 'CLIENTE'})

    def test_no_se_puede_subir_el_precio_ni_dejarlo_en_cero(self):
        self._configurar(rebajas=True)
        with self.assertRaisesMessage(ValidationError, 'solo se puede bajar'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 1, 'precio': '45', 'motivo': 'CLIENTE'})
        with self.assertRaisesMessage(ValidationError, 'mayor a cero'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 1, 'precio': '0', 'motivo': 'CLIENTE'})

    def test_la_rebaja_necesita_motivo(self):
        self._configurar(rebajas=True)
        with self.assertRaisesMessage(ValidationError, 'motivo'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 1, 'precio': '30'})
        with self.assertRaisesMessage(ValidationError, 'Escribe el motivo'):
            self._vender({'producto_id': self.polo.id, 'cantidad': 1, 'precio': '30', 'motivo': 'OTRO'})

    def test_mismo_precio_no_cuenta_como_rebaja(self):
        self._configurar(rebajas=False)
        venta = self._vender({'producto_id': self.polo.id, 'cantidad': 1, 'precio': '40.00'})
        self.assertEqual(venta.detalles.get().tipo_precio, DetalleVenta.TipoPrecio.NORMAL)


@override_settings(STORAGES=ESTATICOS_SIMPLES)
class PantallasPreciosTests(BasePrecios):
    def _entrar(self, rol=Usuario.Rol.ADMINISTRADOR):
        self.client.force_login(Usuario.objects.create_user(username=f'u_{rol}', password='x', rol=rol))

    def test_caja_y_buscador_segun_configuracion(self):
        self._entrar()
        self._configurar(mayor=False, rebajas=False)
        html = self.client.get('/caja/punto-de-venta/').content.decode()
        self.assertIn('data-usa-mayor="0"', html)
        self.assertNotIn('pos-modal-precio', html)
        datos = self.client.get('/caja/api/productos/?q=polo').json()['resultados'][0]
        self.assertIsNone(datos['precio_mayor'])

        self._configurar(mayor=True, rebajas=True)
        html = self.client.get('/caja/punto-de-venta/').content.decode()
        self.assertIn('data-usa-mayor="1"', html)
        self.assertIn('pos-modal-precio', html)
        datos = self.client.get('/caja/api/productos/?q=polo').json()['resultados'][0]
        self.assertEqual((datos['precio_mayor'], datos['cantidad_mayor']), ('35.00', 6))

    def test_formulario_de_producto_muestra_precio_por_mayor_solo_si_se_usa(self):
        self._entrar()
        self._configurar(mayor=False)
        self.assertNotContains(self.client.get('/almacen/productos/nuevo/'), 'id_precio_mayor')
        self._configurar(mayor=True)
        self.assertContains(self.client.get('/almacen/productos/nuevo/'), 'id_precio_mayor')

    def test_precio_por_mayor_debe_ser_menor_y_con_cantidad(self):
        from almacen.forms import FormularioProducto
        self._configurar(mayor=True)
        base = {'nombre': 'Gorro', 'precio_compra': '5', 'precio_venta': '10', 'stock_minimo': '1',
                'unidad_medida': 'UND', 'afectacion_igv': 'GRAVADO', 'activo': 'on'}
        f = FormularioProducto(data={**base, 'precio_mayor': '12', 'cantidad_mayor': '6'}, empresa=self.empresa)
        self.assertIn('precio_mayor', f.errors)
        f = FormularioProducto(data={**base, 'precio_mayor': '8'}, empresa=self.empresa)
        self.assertIn('cantidad_mayor', f.errors)
        f = FormularioProducto(data={**base, 'precio_mayor': '8', 'cantidad_mayor': '6'}, empresa=self.empresa)
        self.assertTrue(f.is_valid(), f.errors)

    def test_reporte_de_rebajas(self):
        self._configurar(mayor=True, rebajas=True)
        self._vender({'producto_id': self.polo.id, 'cantidad': 3, 'precio': '30', 'motivo': 'DANADO'})
        self._vender({'producto_id': self.polo.id, 'cantidad': 6})
        self._entrar()
        r = self.client.get('/reportes/descuentos/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['resumen']['rebajas'], D('30.00'))
        self.assertEqual(r.context['resumen']['por_mayor'], D('30.00'))
        self.assertContains(r, 'Producto dañado o manchado')

    def test_reporte_solo_para_administrador(self):
        self._entrar(Usuario.Rol.CAJERO)
        self.assertEqual(self.client.get('/reportes/descuentos/').status_code, 403)
