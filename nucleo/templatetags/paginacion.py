"""Ayudas de plantilla para paginar listas largas sin perder los filtros."""

from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def url_pagina(context, numero):
    """Devuelve '?...&page=N' conservando la búsqueda y los filtros actuales."""
    parametros = context['request'].GET.copy()
    parametros['page'] = numero
    return '?' + parametros.urlencode()
