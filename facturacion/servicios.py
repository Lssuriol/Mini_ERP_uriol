import urllib.request
import urllib.error
import json
import base64
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.formats import number_format
from django.db import transaction
from django.db.models import Max
from caja.models import Venta
from facturacion.models import ComprobanteElectronico, NotaCreditoElectronica
from facturacion.proveedores import NubefactAdapter
from nucleo.context_processors import datos_empresa_contexto
from nucleo.models import Empresa
import logging

logger = logging.getLogger(__name__)

def procesar_emision_electronica(venta):
    """
    Función principal llamada desde Caja al terminar una venta.
    Crea el ComprobanteElectronico (si no existe) y llama a la API.
    """
    # No emitir Notas de Venta a SUNAT
    if venta.tipo_comprobante == 'NOTA_VENTA':
        return None

    # Una venta anulada que nunca llegó a SUNAT ya no debe enviarse
    if venta.estado == Venta.Estado.ANULADA:
        return ComprobanteElectronico.objects.filter(venta=venta).first()

    comprobante, _ = ComprobanteElectronico.objects.get_or_create(
        venta=venta,
        defaults={'estado_emision': ComprobanteElectronico.EstadoEmision.PENDIENTE}
    )

    if comprobante.aceptada:
        return comprobante # Ya fue procesado

    comprobante.estado_emision = ComprobanteElectronico.EstadoEmision.ENVIANDO
    comprobante.save(update_fields=['estado_emision'])

    adaptador = NubefactAdapter()
    resultado = adaptador.emitir_comprobante(comprobante)
    _guardar_resultado_comprobante(comprobante, resultado)

    # Enviar correo si fue aceptada y el cliente tiene correo
    if comprobante.aceptada and venta.cliente_email:
        try:
            enviar_correo_comprobante(comprobante)
        except Exception as e:
            logger.error(f"Error al enviar correo tras emitir comprobante: {e}")

    return comprobante


def _guardar_resultado_comprobante(comprobante, resultado):
    comprobante.aplicar_respuesta(resultado)
    if resultado['exito']:
        data = resultado['data']
        comprobante.serie = data.get('serie') or ''
        comprobante.correlativo = data.get('numero')
    comprobante.save()


# ---------------------------------------------------------------------------
# Anulación: nota de crédito
# ---------------------------------------------------------------------------

def _sincronizar_comprobante(comprobante):
    """
    Si el comprobante quedó Pendiente o con Error (por ejemplo, se cortó el
    internet justo al enviarlo), pregunta a Nubefact si en realidad sí llegó.
    """
    estados_dudosos = (
        ComprobanteElectronico.EstadoEmision.PENDIENTE,
        ComprobanteElectronico.EstadoEmision.ENVIANDO,
        ComprobanteElectronico.EstadoEmision.ERROR,
    )
    adaptador = NubefactAdapter()
    if comprobante.estado_emision not in estados_dudosos or not adaptador.token:
        return comprobante
    serie, numero = comprobante.venta.numero_comprobante.split('-')
    resultado = adaptador.consultar_comprobante(serie, numero, comprobante.venta.tipo_comprobante)
    if resultado.get('exito') and 'enlace' in (resultado.get('data') or {}):
        _guardar_resultado_comprobante(comprobante, resultado)
    return comprobante


def serie_nota_credito(venta):
    """
    Serie de la nota de crédito. Debe empezar con B (anula boletas) o F (anula
    facturas). Si no se configura una propia, se usa la misma serie del comprobante.
    """
    if venta.tipo_comprobante == Venta.TipoComprobante.FACTURA:
        configurada = getattr(settings, 'SERIE_NOTA_CREDITO_FACTURA', '')
    else:
        configurada = getattr(settings, 'SERIE_NOTA_CREDITO_BOLETA', '')
    return configurada or venta.numero_comprobante.split('-')[0]


def _siguiente_numero_nota(serie):
    ultimo = NotaCreditoElectronica.objects.filter(serie=serie).aggregate(Max('numero'))['numero__max']
    return (ultimo or 0) + 1


def emitir_nota_credito(venta):
    """
    Anula ante SUNAT una boleta o factura ya aceptada, con una nota de crédito
    por "anulación de la operación" (por el total de la venta).

    Devuelve la NotaCreditoElectronica, o None si no hace falta (la venta nunca
    llegó a SUNAT). Se puede llamar varias veces: reintenta sin duplicar la nota.
    """
    if venta.tipo_comprobante not in (Venta.TipoComprobante.BOLETA, Venta.TipoComprobante.FACTURA):
        return None
    if venta.estado != Venta.Estado.ANULADA:
        raise ValueError('Solo se emite nota de crédito para ventas anuladas.')

    comprobante = ComprobanteElectronico.objects.filter(venta=venta).first()
    if comprobante is None:
        return None
    _sincronizar_comprobante(comprobante)
    if not comprobante.aceptada:
        return None

    with transaction.atomic():
        nota = NotaCreditoElectronica.objects.select_for_update().filter(venta=venta).first()
        if nota is None:
            serie = serie_nota_credito(venta)
            nota = NotaCreditoElectronica.objects.create(
                venta=venta,
                serie=serie,
                numero=_siguiente_numero_nota(serie),
                motivo=venta.motivo_anulacion or 'Anulación de la operación',
            )

    if nota.aceptada:
        return nota

    nota.estado_emision = NotaCreditoElectronica.EstadoEmision.ENVIANDO
    nota.save(update_fields=['estado_emision'])

    resultado = NubefactAdapter().emitir_nota_credito(nota)
    nota.aplicar_respuesta(resultado)
    nota.save()
    if not nota.aceptada:
        logger.warning('Nota de crédito %s no aceptada: %s', nota.numero_completo, nota.motivo_rechazo)
    return nota


# ---------------------------------------------------------------------------
# Envío de correo con Brevo API
# ---------------------------------------------------------------------------

def _url_absoluta_logo(empresa):
    """
    Los correos solo muestran imágenes con dirección completa (https://...).
    Si el logo está en la nube ya la tiene; si está en el servidor se arma con URL_SITIO.
    """
    if not empresa.logo:
        return ''
    try:
        url = empresa.logo.url
    except Exception:
        return ''
    if url.startswith('http'):
        return url
    sitio = getattr(settings, 'URL_SITIO', '').rstrip('/')
    return f'{sitio}{url}' if sitio else ''


def _soles(valor):
    return 'S/ ' + number_format(valor, 2, force_grouping=True)


def _construir_html_correo(comprobante):
    """Genera el correo con el nombre, logo, colores y datos de contacto de la empresa."""
    venta = comprobante.venta
    empresa = Empresa.actual()
    contexto = {
        **datos_empresa_contexto(),
        'logo_url': _url_absoluta_logo(empresa),
        'color_principal': empresa.color_principal,
        'color_acento': empresa.color_acento,
        'texto_sobre_principal': empresa.texto_sobre_principal,
        'texto_sobre_acento': empresa.texto_sobre_acento,
        # Para textos con el color de la marca: si es muy claro se usa un tono oscuro legible
        'color_marca_texto': empresa.color_principal if empresa.texto_sobre_principal == '#ffffff' else '#101828',
        'telefono_empresa': empresa.telefono,
        'email_empresa': empresa.email,
        'cliente_nombre': venta.cliente_nombre or 'Cliente',
        'cliente_documento': venta.cliente_documento or '',
        'fecha_venta': timezone.localtime(venta.fecha_creacion).strftime('%d/%m/%Y %H:%M'),
        'tipo_comprobante': venta.get_tipo_comprobante_display(),
        'numero_comprobante': venta.numero_comprobante,
        'productos': [
            {'nombre': d.producto.nombre_completo, 'cantidad': d.cantidad, 'subtotal': _soles(d.subtotal_linea)}
            for d in venta.detalles.select_related('producto')
        ],
        'subtotal': _soles(venta.subtotal),
        'igv': _soles(venta.igv),
        'tasa_igv': venta.tasa_igv_texto,
        'total': _soles(venta.total),
        'enlace_pdf': comprobante.enlace_pdf,
        'enlace_xml': comprobante.enlace_xml,
    }
    return render_to_string('facturacion/email_comprobante.html', contexto)


def enviar_correo_comprobante(comprobante, forzar_reenvio=False):
    """
    Envía el comprobante electrónico por correo al cliente usando la API de Brevo.
    
    Descarga el PDF y XML de Nubefact, los codifica en base64 y los envía
    como adjuntos via POST https://api.brevo.com/v3/smtp/email.
    
    Args:
        comprobante: instancia de ComprobanteElectronico
        forzar_reenvio: si True, reenvía aunque ya se haya enviado antes
        
    Returns:
        dict con claves 'exito' (bool) y 'mensaje' (str)
    """
    venta = comprobante.venta
    
    # Validaciones previas
    if not venta.cliente_email:
        return {'exito': False, 'mensaje': 'La venta no tiene correo del cliente registrado.'}
    
    if comprobante.estado_emision != ComprobanteElectronico.EstadoEmision.ACEPTADA:
        return {'exito': False, 'mensaje': 'El comprobante no ha sido aceptado por SUNAT.'}
    
    if comprobante.correo_enviado and not forzar_reenvio:
        return {'exito': True, 'mensaje': 'El correo ya fue enviado anteriormente.'}
    
    api_key = getattr(settings, 'BREVO_API_KEY', '')
    if not api_key:
        return {'exito': False, 'mensaje': 'La API Key de Brevo no está configurada.'}
    
    # Construir el payload para Brevo
    empresa = Empresa.actual()
    sender_email = getattr(settings, 'BREVO_SENDER_EMAIL', '')
    # El remitente siempre lleva el nombre configurado en "Configuración"
    sender_name = empresa.nombre_mostrado

    payload = {
        'sender': {
            'name': sender_name,
            'email': sender_email,
        },
        'to': [{
            'email': venta.cliente_email,
            'name': venta.cliente_nombre or 'Cliente',
        }],
        'subject': f'{venta.get_tipo_comprobante_display()} {venta.numero_comprobante} - {sender_name}',
        'htmlContent': _construir_html_correo(comprobante),
    }
    # Si la empresa tiene correo de contacto, las respuestas del cliente llegan ahí
    if empresa.email:
        payload['replyTo'] = {'email': empresa.email, 'name': sender_name}
    
    # Enviar via API REST de Brevo
    url_brevo = 'https://api.brevo.com/v3/smtp/email'
    headers = {
        'api-key': api_key,
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }
    
    try:
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(url_brevo, data=data, headers=headers, method='POST')
        
        with urllib.request.urlopen(req, timeout=30) as response:
            status = response.status
            resp_body = response.read().decode('utf-8')
        
        if status in (200, 201):
            comprobante.marcar_como_enviado_por_correo()
            logger.info(f"Correo enviado exitosamente para {venta.numero_comprobante} a {venta.cliente_email}")
            return {'exito': True, 'mensaje': f'Correo enviado correctamente a {venta.cliente_email}.'}
        else:
            error_msg = f'Brevo respondió con estado {status}: {resp_body}'
            logger.error(error_msg)
            return {'exito': False, 'mensaje': error_msg}
            
    except urllib.error.HTTPError as e:
        error_body = ''
        try:
            error_body = e.read().decode('utf-8')
        except Exception:
            pass
        error_msg = f'Error HTTP {e.code} de Brevo: {error_body}'
        logger.error(error_msg)
        return {'exito': False, 'mensaje': error_msg}
    except urllib.error.URLError as e:
        error_msg = f'Error de conexión con Brevo: {e.reason}'
        logger.error(error_msg)
        return {'exito': False, 'mensaje': error_msg}
    except Exception as e:
        error_msg = f'Error inesperado al enviar correo: {str(e)}'
        logger.error(error_msg)
        return {'exito': False, 'mensaje': error_msg}
