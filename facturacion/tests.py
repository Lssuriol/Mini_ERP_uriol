"""
Pruebas de IGV (gravado / exonerado / inafecto, tasa configurable) y de la
nota de crédito al anular una venta.

Nunca se conecta a Nubefact: `urllib.request.urlopen` está simulado en todas
las pruebas y `caja.servicios.procesar_emision_electronica` también, para que
registrar una venta no intente emitir nada.
"""

import json
from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from almacen.models import AfectacionIGV, Producto
from caja.impuestos import desglosar, desglosar_venta
from caja.models import Venta
from caja.servicios import anular_venta, procesar_venta
from facturacion import proveedores
from facturacion.models import ComprobanteElectronico, NotaCreditoElectronica
from facturacion.proveedores import NubefactAdapter
from facturacion.servicios import emitir_nota_credito, procesar_emision_electronica
from nucleo.models import Empresa
from usuarios.models import Usuario

D = Decimal


class RespuestaFalsa:
    def __init__(self, datos):
        self._cuerpo = json.dumps(datos).encode('utf-8')

    def read(self):
        return self._cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class NubefactFalso:
    """Imita la API: guarda lo que se envía y responde según la operación."""

    def __init__(self, existentes=(), falla_red=False):
        self.enviados = []
        self.existentes = set(existentes)  # (tipo, serie, numero) que "ya existen"
        self.falla_red = falla_red

    def __call__(self, request, timeout=None):
        payload = json.loads(request.data.decode('utf-8'))
        self.enviados.append(payload)
        if self.falla_red:
            raise OSError('sin conexión')
        clave = (payload['tipo_de_comprobante'], payload['serie'], int(payload['numero']))
        if payload['operacion'] == 'consultar_comprobante':
            if clave in self.existentes:
                return RespuestaFalsa(self._aceptado(payload))
            return RespuestaFalsa({'errors': 'El documento no existe'})
        self.existentes.add(clave)
        return RespuestaFalsa(self._aceptado(payload))

    @staticmethod
    def _aceptado(payload):
        base = f"{payload['tipo_de_comprobante']}-{payload['serie']}-{payload['numero']}"
        return {
            'serie': payload['serie'], 'numero': payload['numero'],
            'enlace': f'https://nubefact.invalid/{base}',
            'enlace_del_xml': f'https://nubefact.invalid/{base}.xml',
            'enlace_del_cdr': f'https://nubefact.invalid/{base}.zip',
            'sunat_hash': 'hash', 'aceptada_por_sunat': True, 'sunat_description': 'Aceptada',
        }

    def generados(self):
        return [p for p in self.enviados if p['operacion'] == 'generar_comprobante']


@override_settings(BREVO_API_KEY='')
class BaseFacturacion(TestCase):
    def setUp(self):
        # Ninguna prueba debe salir a internet
        self.urlopen = mock.patch('urllib.request.urlopen', side_effect=AssertionError('urlopen sin simular'))
        self.urlopen.start()
        self.addCleanup(mock.patch.stopall)
        mock.patch('caja.servicios.procesar_emision_electronica').start()

        self.cajero = Usuario.objects.create_user(username='cajero', password='x', rol=Usuario.Rol.CAJERO)
        self.empresa = Empresa.actual()
        self.gravado = self._producto('G1', '11.80', AfectacionIGV.GRAVADO)
        self.exonerado = self._producto('E1', '5.00', AfectacionIGV.EXONERADO)
        self.inafecto = self._producto('I1', '3.00', AfectacionIGV.INAFECTO)

    def _producto(self, codigo, precio, afectacion):
        return Producto.objects.create(
            codigo=codigo, nombre=f'Producto {codigo}', precio_compra=D('1.00'), precio_venta=D(precio),
            stock_actual=50, afectacion_igv=afectacion,
        )

    def _vender(self, carrito=None, tipo=Venta.TipoComprobante.BOLETA, **extra):
        carrito = carrito or [
            {'producto_id': self.gravado.id, 'cantidad': 2},
            {'producto_id': self.exonerado.id, 'cantidad': 1},
            {'producto_id': self.inafecto.id, 'cantidad': 1},
        ]
        return procesar_venta(
            carrito=carrito, cajero=self.cajero, tipo_comprobante=tipo,
            metodo_pago=Venta.MetodoPago.EFECTIVO, **extra,
        )

    def _con_nubefact(self, falso):
        """Activa un token de prueba y dirige urlopen al Nubefact falso."""
        mock.patch.object(proveedores, 'NUBEFACT_TOKEN', 'token-de-prueba').start()
        mock.patch.object(proveedores, 'NUBEFACT_URL', 'https://nubefact.invalid/api').start()
        self.urlopen.stop()
        self.urlopen = mock.patch('urllib.request.urlopen', side_effect=falso)
        self.urlopen.start()

    def _aceptar(self, venta):
        serie, numero = venta.numero_comprobante.split('-')
        return ComprobanteElectronico.objects.create(
            venta=venta, estado_emision=ComprobanteElectronico.EstadoEmision.ACEPTADA,
            serie=serie, correlativo=int(numero),
        )


class DesgloseIGVTests(BaseFacturacion):
    def test_separa_cada_afectacion(self):
        d = desglosar([
            (None, D('23.60'), AfectacionIGV.GRAVADO),
            (None, D('5.00'), AfectacionIGV.EXONERADO),
            (None, D('3.00'), AfectacionIGV.INAFECTO),
        ], D('18'))
        self.assertEqual((d.gravada, d.exonerada, d.inafecta), (D('20.00'), D('5.00'), D('3.00')))
        self.assertEqual(d.igv, D('3.60'))
        self.assertEqual(d.total, D('31.60'))
        self.assertEqual(d.valor_sin_igv + d.igv, d.total)

    def test_tasa_reducida(self):
        d = desglosar([(None, D('11.00'), AfectacionIGV.GRAVADO)], D('10'))
        self.assertEqual((d.gravada, d.igv), (D('10.00'), D('1.00')))

    def test_venta_mixta_guarda_totales_consistentes(self):
        venta = self._vender()
        self.assertEqual(venta.tasa_igv, D('18.00'))
        self.assertEqual(venta.total, D('31.60'))
        self.assertEqual(venta.igv, D('3.60'))
        self.assertEqual(venta.subtotal, D('28.00'))  # 20 gravada + 5 exonerada + 3 inafecta
        afectaciones = set(venta.detalles.values_list('afectacion_igv', flat=True))
        self.assertEqual(afectaciones, {'GRAVADO', 'EXONERADO', 'INAFECTO'})

    def test_venta_usa_tasa_de_la_empresa_y_la_conserva(self):
        self.empresa.tasa_igv = D('10.00')
        self.empresa.save()
        venta = self._vender([{'producto_id': self.gravado.id, 'cantidad': 1}])
        self.assertEqual(venta.tasa_igv, D('10.00'))
        self.assertEqual(venta.igv, D('1.07'))  # 11.80 / 1.10 = 10.73
        # Si luego cambia la tasa, la venta ya registrada no cambia
        self.empresa.tasa_igv = D('18.00')
        self.empresa.save()
        self.assertEqual(desglosar_venta(venta).igv, D('1.07'))

    def test_el_cambio_de_afectacion_no_altera_ventas_pasadas(self):
        venta = self._vender([{'producto_id': self.gravado.id, 'cantidad': 1}])
        self.gravado.afectacion_igv = AfectacionIGV.EXONERADO
        self.gravado.save()
        self.assertEqual(desglosar_venta(venta).igv, D('1.80'))


class PayloadNubefactTests(BaseFacturacion):
    def test_items_y_totales_por_afectacion(self):
        venta = self._vender()
        payload = NubefactAdapter()._preparar_payload(ComprobanteElectronico(venta=venta))
        tipos = {i['codigo']: i['tipo_de_igv'] for i in payload['items']}
        self.assertEqual(tipos, {'G1': '1', 'E1': '8', 'I1': '9'})
        self.assertEqual(payload['porcentaje_de_igv'], '18.00')
        self.assertEqual(payload['total_gravada'], '20.00')
        self.assertEqual(payload['total_exonerada'], '5.00')
        self.assertEqual(payload['total_inafecta'], '3.00')
        self.assertEqual(payload['total_igv'], '3.60')
        self.assertEqual(payload['total'], '31.60')
        # Los totales coinciden con la suma de los ítems y con la venta guardada
        self.assertEqual(sum(D(i['igv']) for i in payload['items']), venta.igv)
        self.assertEqual(sum(D(i['total']) for i in payload['items']), venta.total)
        exonerado = next(i for i in payload['items'] if i['codigo'] == 'E1')
        self.assertEqual((exonerado['igv'], exonerado['valor_unitario']), ('0.00', '5.0000000000'))

    def test_solo_gravados_deja_vacios_los_demas_totales(self):
        venta = self._vender([{'producto_id': self.gravado.id, 'cantidad': 1}])
        payload = NubefactAdapter()._preparar_payload(ComprobanteElectronico(venta=venta))
        self.assertEqual((payload['total_exonerada'], payload['total_inafecta']), ('', ''))
        self.assertEqual(payload['total_gravada'], '10.00')

    def test_tasa_reducida_en_payload(self):
        self.empresa.tasa_igv = D('10.00')
        self.empresa.save()
        venta = self._vender([{'producto_id': self.gravado.id, 'cantidad': 1}])
        payload = NubefactAdapter()._preparar_payload(ComprobanteElectronico(venta=venta))
        self.assertEqual(payload['porcentaje_de_igv'], '10.00')
        self.assertEqual(payload['total_igv'], '1.07')


class NotaCreditoTests(BaseFacturacion):
    def test_anular_venta_aceptada_emite_nota_de_credito(self):
        falso = NubefactFalso()
        self._con_nubefact(falso)
        venta = self._vender(tipo=Venta.TipoComprobante.FACTURA,
                             cliente_nombre='Empresa SAC', cliente_documento='20123456789')
        self._aceptar(venta)

        anular_venta(venta=venta, usuario=self.cajero, motivo='Cliente se arrepintió')

        venta.refresh_from_db()
        self.assertEqual(venta.estado, Venta.Estado.ANULADA)
        self.gravado.refresh_from_db()
        self.assertEqual(self.gravado.stock_actual, 50)

        nota = venta.nota_credito
        self.assertTrue(nota.aceptada)
        self.assertEqual(nota.serie, venta.numero_comprobante.split('-')[0])
        self.assertEqual(nota.numero, 1)
        self.assertEqual(nota.enlace_pdf, f'https://nubefact.invalid/3-{nota.serie}-1')
        self.assertTrue(nota.enlace_xml.endswith('.xml'))
        self.assertTrue(nota.enlace_cdr.endswith('.zip'))

        [enviado] = falso.generados()
        self.assertEqual(enviado['tipo_de_comprobante'], 3)
        self.assertEqual(enviado['tipo_de_nota_de_credito'], 1)
        self.assertEqual(enviado['documento_que_se_modifica_tipo'], 1)
        self.assertEqual(enviado['documento_que_se_modifica_serie'], venta.numero_comprobante.split('-')[0])
        self.assertEqual(enviado['documento_que_se_modifica_numero'], int(venta.numero_comprobante.split('-')[1]))
        self.assertEqual(enviado['observaciones'], 'Cliente se arrepintió')
        self.assertEqual(enviado['total'], '31.60')
        self.assertEqual(enviado['total_exonerada'], '5.00')
        self.assertEqual(enviado['cliente_tipo_de_documento'], 6)

    def test_sin_internet_la_anulacion_se_guarda_y_luego_se_reintenta(self):
        falso = NubefactFalso(falla_red=True)
        self._con_nubefact(falso)
        venta = self._vender()
        self._aceptar(venta)

        anular_venta(venta=venta, usuario=self.cajero, motivo='Error de cobro')
        venta.refresh_from_db()
        self.assertEqual(venta.estado, Venta.Estado.ANULADA)
        nota = venta.nota_credito
        self.assertEqual(nota.estado_emision, NotaCreditoElectronica.EstadoEmision.ERROR)

        falso.falla_red = False
        nota_reintento = emitir_nota_credito(venta)
        self.assertEqual(nota_reintento.pk, nota.pk)
        self.assertEqual(nota_reintento.numero, nota.numero)  # mismo número, sin duplicar
        self.assertTrue(nota_reintento.aceptada)
        self.assertEqual(NotaCreditoElectronica.objects.count(), 1)

    def test_reintento_no_duplica_si_nubefact_ya_la_tenia(self):
        falso = NubefactFalso()
        self._con_nubefact(falso)
        venta = self._vender()
        self._aceptar(venta)
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        nota = venta.nota_credito
        nota.estado_emision = NotaCreditoElectronica.EstadoEmision.ERROR  # p. ej. se cortó la respuesta
        nota.save()

        emitir_nota_credito(venta)
        self.assertEqual(len(falso.generados()), 1)
        nota.refresh_from_db()
        self.assertTrue(nota.aceptada)

    def test_numeracion_correlativa_por_serie(self):
        self._con_nubefact(NubefactFalso())
        numeros = []
        for _ in range(2):
            venta = self._vender([{'producto_id': self.gravado.id, 'cantidad': 1}])
            self._aceptar(venta)
            anular_venta(venta=venta, usuario=self.cajero, motivo='x')
            numeros.append(venta.nota_credito.numero)
        self.assertEqual(numeros, [1, 2])

    @override_settings(SERIE_NOTA_CREDITO_BOLETA='BC01')
    def test_serie_propia_configurable(self):
        self._con_nubefact(NubefactFalso())
        venta = self._vender()
        self._aceptar(venta)
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        self.assertEqual(venta.nota_credito.numero_completo, 'BC01-000001')

    def test_comprobante_rechazado_no_genera_nota(self):
        falso = NubefactFalso()
        self._con_nubefact(falso)
        venta = self._vender()
        ComprobanteElectronico.objects.create(venta=venta, estado_emision=ComprobanteElectronico.EstadoEmision.RECHAZADA)
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        self.assertFalse(NotaCreditoElectronica.objects.exists())
        self.assertEqual(falso.enviados, [])

    def test_comprobante_con_error_que_si_llego_se_sincroniza_y_se_anula(self):
        venta = self._vender()
        serie, numero = venta.numero_comprobante.split('-')
        falso = NubefactFalso(existentes={(2, serie, int(numero))})
        self._con_nubefact(falso)
        comprobante = ComprobanteElectronico.objects.create(
            venta=venta, estado_emision=ComprobanteElectronico.EstadoEmision.ERROR)

        anular_venta(venta=venta, usuario=self.cajero, motivo='x')

        comprobante.refresh_from_db()
        self.assertTrue(comprobante.aceptada)
        self.assertTrue(venta.nota_credito.aceptada)

    def test_comprobante_con_error_que_no_llego_no_se_envia_despues(self):
        falso = NubefactFalso()
        self._con_nubefact(falso)
        venta = self._vender()
        ComprobanteElectronico.objects.create(venta=venta, estado_emision=ComprobanteElectronico.EstadoEmision.ERROR)
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        self.assertFalse(NotaCreditoElectronica.objects.exists())

        # Un reintento posterior no debe emitir la boleta de una venta anulada
        procesar_emision_electronica(venta)
        self.assertEqual(falso.generados(), [])

    def test_nota_de_venta_no_va_a_sunat(self):
        venta = self._vender([{'producto_id': self.gravado.id, 'cantidad': 1}], tipo=Venta.TipoComprobante.NOTA_VENTA)
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        self.assertFalse(NotaCreditoElectronica.objects.exists())

    def test_boleta_de_mas_de_700_sin_dni_no_se_registra(self):
        caro = self._producto('C1', '701.00', AfectacionIGV.GRAVADO)
        with self.assertRaisesMessage(ValidationError, 'DNI'):
            self._vender([{'producto_id': caro.id, 'cantidad': 1}])
        caro.refresh_from_db()
        self.assertEqual(caro.stock_actual, 50)
        self.assertFalse(Venta.objects.exists())
        with self.assertRaises(ValidationError):  # documento sin nombre
            self._vender([{'producto_id': caro.id, 'cantidad': 1}], cliente_documento='12345678')

    def test_boleta_de_mas_de_700_con_dni_si_se_registra(self):
        caro = self._producto('C1', '701.00', AfectacionIGV.GRAVADO)
        venta = self._vender([{'producto_id': caro.id, 'cantidad': 1}],
                             cliente_nombre='Ana Pérez', cliente_documento='12345678')
        self.assertEqual(venta.total, D('701.00'))

    def test_boleta_de_700_justos_no_pide_dni(self):
        tope = self._producto('T1', '700.00', AfectacionIGV.GRAVADO)
        self.assertEqual(self._vender([{'producto_id': tope.id, 'cantidad': 1}]).total, D('700.00'))

    def test_boleta_con_ruc_se_envia_como_ruc(self):
        venta = self._vender(cliente_nombre='Empresa SAC', cliente_documento='20123456789')
        payload = NubefactAdapter()._payload_base(venta, tipo_de_comprobante=2, serie='B001', numero=1, fecha=None)
        self.assertEqual(payload['cliente_tipo_de_documento'], 6)

    def test_sin_token_se_simula(self):
        # Sin token aunque el .env de la instalación tenga uno: nunca llamar a Nubefact en pruebas
        mock.patch.object(proveedores, 'NUBEFACT_TOKEN', '').start()
        venta = self._vender()
        self._aceptar(venta)
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        self.assertTrue(venta.nota_credito.aceptada)
        self.assertIn('demo.nubefact.com', venta.nota_credito.enlace_pdf)


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class PantallasTests(BaseFacturacion):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cajero)

    def test_ticket_muestra_desglose_y_tasa(self):
        venta = self._vender()
        html = self.client.get(f'/caja/ventas/{venta.id}/').content.decode()
        self.assertIn('Op. gravada:', html)
        self.assertIn('Op. exonerada:', html)
        self.assertIn('Op. inafecta:', html)
        self.assertIn('IGV (18%)', html)
        self.assertIn('S/ 31,60', html)  # el sitio muestra los montos con coma decimal

    def test_detalle_muestra_nota_y_boton_de_reintento(self):
        self._con_nubefact(NubefactFalso(falla_red=True))
        venta = self._vender()
        self._aceptar(venta)
        respuesta = self.client.post(f'/caja/ventas/{venta.id}/anular/', {'motivo_anulacion': 'Prueba'}, follow=True)
        html = respuesta.content.decode()
        self.assertIn('no llegó a SUNAT', html)
        self.assertIn('Reintentar anulación en SUNAT', html)

    def test_reintentar_emision_de_venta_anulada_se_rechaza(self):
        venta = self._vender()
        anular_venta(venta=venta, usuario=self.cajero, motivo='x')
        datos = self.client.post(f'/facturacion/api/reintentar/{venta.id}/').json()
        self.assertFalse(datos['exito'])
        self.assertFalse(ComprobanteElectronico.objects.filter(venta=venta).exists())

    def test_busqueda_del_pos_incluye_afectacion(self):
        datos = self.client.get('/caja/api/productos/?q=E1').json()
        self.assertTrue(any(r.get('afectacion_igv') == 'EXONERADO' for r in datos['resultados']))
