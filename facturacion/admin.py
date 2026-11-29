from django.contrib import admin

from .models import ComprobanteElectronico, NotaCreditoElectronica

CAMPOS_RESPUESTA = ('external_id', 'errores_api', 'motivo_rechazo', 'hash_sunat', 'codigo_respuesta', 'enlace_pdf', 'enlace_xml', 'enlace_cdr')


@admin.register(ComprobanteElectronico)
class ComprobanteElectronicoAdmin(admin.ModelAdmin):
    list_display = ('venta', 'estado_emision', 'serie', 'correlativo', 'fecha_creacion')
    list_filter = ('estado_emision', 'correo_enviado')
    search_fields = ('venta__numero_comprobante', 'serie', 'codigo_respuesta')
    readonly_fields = CAMPOS_RESPUESTA


@admin.register(NotaCreditoElectronica)
class NotaCreditoElectronicaAdmin(admin.ModelAdmin):
    list_display = ('numero_completo', 'venta', 'estado_emision', 'fecha_creacion')
    list_filter = ('estado_emision',)
    search_fields = ('venta__numero_comprobante', 'serie', 'codigo_respuesta')
    readonly_fields = CAMPOS_RESPUESTA + ('serie', 'numero')
