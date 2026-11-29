from django.contrib import admin

from .models import Categoria, MovimientoInventario, Producto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'activa', 'cantidad_productos')
    search_fields = ('nombre',)

    @admin.display(description='Productos')
    def cantidad_productos(self, obj):
        return obj.productos.count()

    def delete_view(self, request, object_id, extra_context=None):
        extra_context = extra_context or {}
        categoria = self.get_object(request, object_id)
        if categoria:
            total = categoria.productos.count()
            if total:
                from django.contrib import messages
                messages.info(
                    request,
                    f'Sus {total} productos quedarán sin categoría.',
                )
        return super().delete_view(request, object_id, extra_context)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre', 'variante', 'categoria', 'precio_venta', 'stock_actual', 'activo')
    list_filter = ('categoria', 'activo')
    search_fields = ('codigo', 'nombre', 'variante', 'marca')
    list_select_related = ('categoria',)


@admin.register(MovimientoInventario)
class MovimientoInventarioAdmin(admin.ModelAdmin):
    list_display = ('producto', 'tipo_movimiento', 'cantidad', 'stock_resultante', 'usuario', 'fecha_creacion')
    list_filter = ('tipo_movimiento',)
    list_select_related = ('producto', 'usuario')
