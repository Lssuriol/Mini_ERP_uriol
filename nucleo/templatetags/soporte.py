"""Datos de contacto del soporte técnico (quien instala el sistema), para cualquier template."""

import re
from urllib.parse import quote

from django import template
from django.conf import settings

register = template.Library()


def _numero_whatsapp(texto):
    """Deja solo dígitos y agrega el código de Perú (51) a un celular de 9 dígitos."""
    digitos = re.sub(r'\D', '', texto or '')
    if len(digitos) == 9 and digitos.startswith('9'):
        digitos = '51' + digitos
    return digitos


def _numero_legible(digitos):
    if len(digitos) == 11 and digitos.startswith('51'):
        return f'+51 {digitos[2:5]} {digitos[5:8]} {digitos[8:]}'
    return f'+{digitos}' if digitos else ''


def datos_soporte(nombre_empresa=''):
    """Devuelve el contacto de soporte, o None si no está configurado."""
    whatsapp = _numero_whatsapp(getattr(settings, 'SOPORTE_WHATSAPP', ''))
    email = (getattr(settings, 'SOPORTE_EMAIL', '') or '').strip()
    if not whatsapp and not email:
        return None

    saludo = f'Hola, te escribo de {nombre_empresa}. ' if nombre_empresa else 'Hola. '
    mensaje = saludo + 'Necesito ayuda con el sistema: '
    asunto = f'Ayuda con el sistema - {nombre_empresa}' if nombre_empresa else 'Ayuda con el sistema'
    return {
        'nombre': (getattr(settings, 'SOPORTE_NOMBRE', '') or '').strip(),
        'horario': (getattr(settings, 'SOPORTE_HORARIO', '') or '').strip(),
        'telefono': _numero_legible(whatsapp),
        'telefono_url': f'tel:+{whatsapp}' if whatsapp else '',
        'whatsapp_url': f'https://wa.me/{whatsapp}?text={quote(mensaje)}' if whatsapp else '',
        'email': email,
        'email_url': f'mailto:{email}?subject={quote(asunto)}' if email else '',
    }


@register.simple_tag(takes_context=True)
def contacto_soporte(context):
    """Uso: {% load soporte %}{% contacto_soporte as soporte %}. No consulta la base de datos."""
    return datos_soporte(context.get('nombre_empresa') or '')
