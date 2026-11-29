import json
import urllib.request
import urllib.error
from django.conf import settings
from django.utils import timezone
from decimal import Decimal
from almacen.models import AfectacionIGV
from caja.impuestos import desglosar_venta
from caja.models import Venta

# Constantes de Nubefact
NUBEFACT_URL = getattr(settings, 'NUBEFACT_URL', '')
NUBEFACT_TOKEN = getattr(settings, 'NUBEFACT_TOKEN', '')

# Tipos de comprobante de Nubefact
TIPO_FACTURA = 1
TIPO_BOLETA = 2
TIPO_NOTA_CREDITO = 3

# "tipo_de_igv" de Nubefact para ventas normales (operación onerosa)
TIPO_DE_IGV = {
    AfectacionIGV.GRAVADO: "1",
    AfectacionIGV.EXONERADO: "8",
    AfectacionIGV.INAFECTO: "9",
}


def _monto(valor):
    """Nubefact espera los montos como texto; los totales en cero van vacíos."""
    return str(valor) if valor else ""


def tipo_nubefact(tipo_comprobante):
    return TIPO_FACTURA if tipo_comprobante == Venta.TipoComprobante.FACTURA else TIPO_BOLETA


class NubefactAdapter:
    """Adaptador para interactuar con la API de Nubefact."""

    def __init__(self):
        self.url = NUBEFACT_URL
        self.token = NUBEFACT_TOKEN

    # ------------------------------------------------------------------
    # Armado del JSON
    # ------------------------------------------------------------------

    def _items_y_totales(self, venta):
        """Ítems y totales con el mismo desglose de IGV que el ticket y la venta."""
        desglose = desglosar_venta(venta)
        factor = Decimal('1') + desglose.tasa_igv / Decimal('100')
        items = []
        for linea in desglose.lineas:
            detalle = linea.detalle
            precio = detalle.precio_unitario
            valor_unitario = precio / factor if linea.afectacion == AfectacionIGV.GRAVADO else precio
            items.append({
                "unidad_de_medida": "NIU",
                "codigo": detalle.producto.codigo,
                "descripcion": detalle.producto.nombre_completo,
                "cantidad": str(detalle.cantidad),
                "valor_unitario": str(valor_unitario.quantize(Decimal('0.0000000001'))),
                "precio_unitario": str(precio),
                "descuento": "",
                "subtotal": str(linea.valor),
                "tipo_de_igv": TIPO_DE_IGV.get(linea.afectacion, "1"),
                "igv": str(linea.igv),
                "total": str(linea.total),
                "anticipo_regularizacion": "false",
                "anticipo_documento_serie": "",
                "anticipo_documento_numero": ""
            })
        totales = {
            "porcentaje_de_igv": f"{desglose.tasa_igv:.2f}",
            "total_gravada": _monto(desglose.gravada),
            "total_inafecta": _monto(desglose.inafecta),
            "total_exonerada": _monto(desglose.exonerada),
            "total_igv": str(desglose.igv),
            "total": str(desglose.total),
        }
        return items, totales

    def _payload_base(self, venta, *, tipo_de_comprobante, serie, numero, fecha):
        items, totales = self._items_y_totales(venta)
        es_factura = venta.tipo_comprobante == Venta.TipoComprobante.FACTURA
        # Tipo documento cliente: 6 = RUC, 1 = DNI, - = Varios
        documento = venta.cliente_documento or ''
        if es_factura or len(documento) == 11:
            tipo_doc_cliente = 6
        else:
            tipo_doc_cliente = 1 if documento else '-'
        return {
            "operacion": "generar_comprobante",
            "tipo_de_comprobante": tipo_de_comprobante,
            "serie": serie,
            "numero": int(numero),
            "sunat_transaction": "1",
            "cliente_tipo_de_documento": tipo_doc_cliente,
            "cliente_numero_de_documento": venta.cliente_documento or "00000000",
            "cliente_denominacion": venta.cliente_nombre or "CLIENTE VARIOS",
            "cliente_direccion": "",
            "cliente_email": venta.cliente_email or "",
            "cliente_email_1": "",
            "cliente_email_2": "",
            "fecha_de_emision": timezone.localtime(fecha).strftime('%d-%m-%Y'),
            "fecha_de_vencimiento": "",
            "moneda": "1",
            "tipo_de_cambio": "",
            "porcentaje_de_igv": totales["porcentaje_de_igv"],
            "descuento_global": "",
            "total_descuento": "",
            "total_anticipo": "",
            "total_gravada": totales["total_gravada"],
            "total_inafecta": totales["total_inafecta"],
            "total_exonerada": totales["total_exonerada"],
            "total_igv": totales["total_igv"],
            "total_gratuita": "",
            "total_otros_cargos": "",
            "total": totales["total"],
            "percepcion_tipo": "",
            "percepcion_base_imponible": "",
            "total_percepcion": "",
            "total_incluido_percepcion": "",
            "detraccion": "false",
            "observaciones": "",
            "documento_que_se_modifica_tipo": "",
            "documento_que_se_modifica_serie": "",
            "documento_que_se_modifica_numero": "",
            "tipo_de_nota_de_credito": "",
            "tipo_de_nota_de_debito": "",
            "enviar_automaticamente_a_la_sunat": "true",
            "enviar_automaticamente_al_cliente": "false",
            "codigo_unico": "",
            "condiciones_de_pago": "",
            "medio_de_pago": "",
            "items": items
        }

    def _preparar_payload(self, comprobante_electronico):
        """Convierte la Venta de Django al formato JSON esperado por Nubefact."""
        venta = comprobante_electronico.venta
        serie, numero = venta.numero_comprobante.split('-')
        return self._payload_base(
            venta, tipo_de_comprobante=tipo_nubefact(venta.tipo_comprobante),
            serie=serie, numero=numero, fecha=venta.fecha_creacion,
        )

    def _preparar_payload_nota_credito(self, nota):
        """Nota de crédito tipo 01 (anulación de la operación) por el total de la venta."""
        venta = nota.venta
        serie_origen, numero_origen = venta.numero_comprobante.split('-')
        payload = self._payload_base(
            venta, tipo_de_comprobante=TIPO_NOTA_CREDITO,
            serie=nota.serie, numero=nota.numero, fecha=nota.fecha_creacion,
        )
        payload.update({
            "observaciones": (nota.motivo or "")[:250],
            "documento_que_se_modifica_tipo": tipo_nubefact(venta.tipo_comprobante),
            "documento_que_se_modifica_serie": serie_origen,
            "documento_que_se_modifica_numero": int(numero_origen),
            "tipo_de_nota_de_credito": int(nota.MOTIVO_ANULACION),
        })
        return payload

    # ------------------------------------------------------------------
    # Operaciones
    # ------------------------------------------------------------------

    def consultar_comprobante(self, serie, numero, tipo_comprobante):
        """
        Consulta en Nubefact si el comprobante ya existe.
        `tipo_comprobante` puede ser el tipo de la Venta o el número de Nubefact (1, 2, 3).
        """
        tipo = tipo_comprobante if isinstance(tipo_comprobante, int) else tipo_nubefact(tipo_comprobante)
        payload = {
            "operacion": "consultar_comprobante",
            "tipo_de_comprobante": tipo,
            "serie": serie,
            "numero": int(numero)
        }
        return self._ejecutar_peticion(payload)

    def _enviar_si_no_existe(self, serie, numero, tipo, armar_payload):
        """Idempotencia: si Nubefact ya tiene el documento, se devuelve ese; si no, se envía."""
        consulta_resp = self.consultar_comprobante(serie, numero, tipo)
        if consulta_resp.get('exito') and 'enlace' in (consulta_resp.get('data') or {}):
            return consulta_resp
        return self._ejecutar_peticion(armar_payload())

    def emitir_comprobante(self, comprobante_electronico):
        """
        Emite el comprobante y maneja idempotencia.
        Primero consulta si ya existe para no duplicar.
        """
        if not self.token:
            # Modo Simulado (Mock) si no hay token configurado
            return self._simular_respuesta(comprobante_electronico)

        venta = comprobante_electronico.venta
        serie, numero = venta.numero_comprobante.split('-')
        return self._enviar_si_no_existe(
            serie, numero, tipo_nubefact(venta.tipo_comprobante),
            lambda: self._preparar_payload(comprobante_electronico),
        )

    def emitir_nota_credito(self, nota):
        """Emite la nota de crédito de anulación, sin duplicarla si ya existe en Nubefact."""
        if not self.token:
            return self._simular_respuesta_nota(nota)
        return self._enviar_si_no_existe(
            nota.serie, nota.numero, TIPO_NOTA_CREDITO,
            lambda: self._preparar_payload_nota_credito(nota),
        )

    def _ejecutar_peticion(self, payload):
        """Ejecuta la petición HTTP a la API de Nubefact."""
        headers = {
            'Authorization': f'Token token="{self.token}"',
            'Content-Type': 'application/json',
        }

        req = urllib.request.Request(self.url, data=json.dumps(payload).encode('utf-8'), headers=headers)

        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                resp_data = json.loads(response.read().decode('utf-8'))

                # Nubefact retorna errors si hubo rechazo
                if 'errors' in resp_data:
                    return {'exito': False, 'data': resp_data, 'error': resp_data['errors']}

                return {'exito': True, 'data': resp_data}

        except urllib.error.HTTPError as e:
            try:
                error_data = json.loads(e.read().decode('utf-8'))
                return {'exito': False, 'data': error_data, 'error': error_data.get('errors', str(e))}
            except Exception:
                return {'exito': False, 'data': None, 'error': str(e)}
        except Exception as e:
            return {'exito': False, 'data': None, 'error': f"Error de red: {str(e)}"}

    def _simular_respuesta(self, comprobante_electronico):
        """Simula una respuesta exitosa de Nubefact para desarrollo."""
        import time
        time.sleep(1) # Simular latencia de red

        venta = comprobante_electronico.venta
        serie, numero = venta.numero_comprobante.split('-')

        return {
            'exito': True,
            'data': {
                'tipo_de_comprobante': tipo_nubefact(venta.tipo_comprobante),
                'serie': serie,
                'numero': numero,
                'enlace': f'https://demo.nubefact.com/pdf/{serie}-{numero}.pdf',
                'enlace_del_xml': f'https://demo.nubefact.com/xml/{serie}-{numero}.xml',
                'enlace_del_cdr': f'https://demo.nubefact.com/cdr/{serie}-{numero}.zip',
                'sunat_hash': 'xyz123hashsimulado=',
                'aceptada_por_sunat': True,
                'sunat_description': 'Aceptado simulado',
            }
        }

    def _simular_respuesta_nota(self, nota):
        """Simula la aceptación de una nota de crédito (sin token de Nubefact)."""
        numero = f'{nota.numero:06d}'
        return {
            'exito': True,
            'data': {
                'tipo_de_comprobante': TIPO_NOTA_CREDITO,
                'serie': nota.serie,
                'numero': nota.numero,
                'enlace': f'https://demo.nubefact.com/pdf/NC-{nota.serie}-{numero}.pdf',
                'enlace_del_xml': f'https://demo.nubefact.com/xml/NC-{nota.serie}-{numero}.xml',
                'enlace_del_cdr': f'https://demo.nubefact.com/cdr/NC-{nota.serie}-{numero}.zip',
                'sunat_hash': 'notasimulada=',
                'aceptada_por_sunat': True,
                'sunat_description': 'Nota de crédito aceptada (simulada)',
            }
        }
