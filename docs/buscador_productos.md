# Buscador de productos con autocompletado

Guía para entender y reutilizar el buscador de la caja y de *Ingresos y salidas* en otros proyectos.

Es un campo de texto que, mientras escribes, muestra una lista de productos **ordenada por parecido** con lo escrito. Es rápido, no muestra resultados desordenados y se puede usar solo con el teclado o con un lector de código de barras.

---

## 1. Qué problema resuelve

Un buscador "simple" (filtrar con `LIKE '%texto%'` y ordenar alfabéticamente) tiene tres problemas:

| Problema | Ejemplo | Cómo lo resuelve este buscador |
|---|---|---|
| **Orden poco útil** | Escribes `car` y sale *Azúcar* antes que *Carne* (alfabético). | El servidor ordena por **relevancia**: primero lo que *empieza* con lo escrito. |
| **Resultados desordenados** | Escribes rápido y una respuesta vieja llega tarde y pisa a la nueva. | Se **cancelan** las peticiones viejas y se descarta cualquier respuesta que ya no corresponde al texto actual. |
| **Lentitud** | Una petición por cada tecla, con 250 ms de espera. | Espera solo **120 ms**, **guarda** lo ya buscado (instantáneo al repetir) y pide pocos resultados. |

---

## 2. Piezas

```
┌───────────────────────────── Navegador ─────────────────────────────┐
│  <input>  ──escribe──▶  buscador_productos.js                         │
│                          · espera 120 ms                              │
│                          · ¿ya lo busqué? → usa el caché              │
│                          · cancela la petición anterior               │
│                          · GET /endpoint/?q=texto ─────────────┐      │
│  <div lista> ◀──dibuja── · ignora respuestas viejas            │      │
│                          · flechas / Enter / Esc               │      │
└────────────────────────────────────────────────────────────────┼──────┘
                                                                 ▼
┌────────────────────────────── Servidor ─────────────────────────────┐
│  vista JSON  ──▶  buscar_productos(queryset, texto)                  │
│                    · cada palabra debe coincidir (AND)               │
│                    · calcula "relevancia" (0 = mejor)                │
│                    · ordena por relevancia y devuelve 12             │
└──────────────────────────────────────────────────────────────────────┘
```

| Archivo | Rol |
|---|---|
| `almacen/busqueda.py` | Función `buscar_productos()`: filtra y ordena por parecido (backend). |
| `caja/views/ventas.py` → `buscar_productos_json` | Endpoint de la caja (solo productos con stock). |
| `almacen/views/productos.py` → `buscar_productos_almacen_json` | Endpoint de almacén (incluye productos sin stock). |
| `static/js/buscador_productos.js` | Componente reutilizable `crearBuscadorProductos()` (frontend). |
| `static/css/componentes.css` | Estilos `.pos-resultados*` de la lista. |

---

## 3. Backend: orden por parecido

### 3.1 Reglas

1. El texto se separa en palabras. **Cada palabra** debe aparecer en el nombre, código, variante o marca. Así `carne res` encuentra *Carne de Res*.
2. A cada producto se le asigna una **relevancia** (menor = más arriba):

| Relevancia | Condición | Ejemplo con `car` |
|---|---|---|
| 0 | Código exacto | Código `CAR` (lector de barras) |
| 1 | Nombre exacto | Producto llamado "Car" |
| 2 | Nombre **empieza** con el texto | **Car**ne de Res |
| 3 | Código empieza con el texto | Código **CAR**-001 |
| 4 | Nombre empieza con la primera palabra | (búsquedas de varias palabras) |
| 5 | Alguna palabra del nombre empieza con la primera palabra | Pan de **car**ne |
| 6 | Variante o marca empiezan con la primera palabra | Marca **Car**ozzi |
| 7 | Solo lo contiene en medio | Azú**car** |

3. Empates: orden alfabético. Se devuelven como máximo **12** resultados (suficiente para elegir y rápido de dibujar).

> **¿Por qué el nombre (2) va antes que el código (3)?** Las personas escriben nombres. Si el código coincide *exacto* igual gana (0), así que el lector de código de barras no se ve afectado.

### 3.2 Código (Django)

```python
from django.db.models import Case, IntegerField, Q, Value, When


def buscar_productos(productos, termino, limite=12):
    """Filtra `productos` (un queryset) por `termino` y los ordena por parecido."""
    termino = (termino or '').strip()
    if not termino:
        return productos.order_by('nombre')[:limite]

    palabras = termino.split()
    for palabra in palabras:
        productos = productos.filter(
            Q(nombre__icontains=palabra) | Q(codigo__icontains=palabra)
            | Q(variante__icontains=palabra) | Q(marca__icontains=palabra)
        )

    primera = palabras[0]
    productos = productos.annotate(relevancia=Case(
        When(codigo__iexact=termino, then=Value(0)),
        When(nombre__iexact=termino, then=Value(1)),
        When(nombre__istartswith=termino, then=Value(2)),
        When(codigo__istartswith=termino, then=Value(3)),
        When(nombre__istartswith=primera, then=Value(4)),
        When(nombre__icontains=' ' + primera, then=Value(5)),
        When(Q(variante__istartswith=primera) | Q(marca__istartswith=primera), then=Value(6)),
        default=Value(7),
        output_field=IntegerField(),
    ))
    return productos.order_by('relevancia', 'nombre')[:limite]
```

La función recibe un **queryset ya filtrado**, así cada pantalla decide qué productos entran:

```python
# Caja: solo productos activos con stock
productos = Producto.objects.select_related('categoria').filter(activo=True, stock_actual__gt=0)
productos = buscar_productos(productos, request.GET.get('q', ''))

# Almacén: también los que no tienen stock (para registrar lo que llega)
productos = buscar_productos(Producto.objects.filter(activo=True), request.GET.get('q', ''))
```

> Si tus campos tienen otros nombres (`title`, `sku`, `brand`…), cambia solo esta función. Si no tienes `variante` o `marca`, quita esas líneas.

### 3.3 Equivalente en SQL (otros lenguajes)

```sql
SELECT *,
  CASE
    WHEN LOWER(codigo) = LOWER(:t)               THEN 0
    WHEN LOWER(nombre) = LOWER(:t)               THEN 1
    WHEN LOWER(nombre) LIKE LOWER(:t) || '%'     THEN 2
    WHEN LOWER(codigo) LIKE LOWER(:t) || '%'     THEN 3
    WHEN LOWER(nombre) LIKE LOWER(:p1) || '%'    THEN 4
    WHEN LOWER(nombre) LIKE '% ' || LOWER(:p1) || '%' THEN 5
    ELSE 7
  END AS relevancia
FROM productos
WHERE activo
  AND (LOWER(nombre) LIKE '%' || LOWER(:p1) || '%' OR LOWER(codigo) LIKE '%' || LOWER(:p1) || '%')
  -- repetir el AND (...) por cada palabra :p2, :p3...
ORDER BY relevancia, nombre
LIMIT 12;
```

Usa siempre parámetros (`:t`, `:p1`), nunca concatenes el texto del usuario en el SQL.

---

## 4. Contrato del endpoint (JSON)

**Petición:** `GET /tu/endpoint/?q=car`

**Respuesta:**

```json
{
  "resultados": [
    {
      "id": 16,
      "codigo": "CN0001",
      "nombre": "Carne de Res",
      "stock_actual": 17,
      "categoria": "Carnes",
      "imagen": "/media/productos/carne.jpg",
      "precio_venta": "22.00"
    }
  ]
}
```

| Campo | Obligatorio | Uso |
|---|---|---|
| `id` | Sí | Se entrega a tu función `alElegir`. |
| `codigo` | Sí | Se muestra y se usa para el Enter con código exacto. |
| `nombre` | Sí | Texto principal (se resaltan las coincidencias). |
| `stock_actual` | Sí | Se muestra en la línea de detalle. |
| `categoria` | No | Si viene, se muestra en la línea de detalle. |
| `imagen` | No | URL de la miniatura; si es `null` se muestra un ícono. |
| `precio_venta` | No | Solo se muestra con `mostrarPrecio: true`. |

Puedes agregar más campos: el objeto completo llega a `alElegir(producto)`.

---

## 5. Frontend: `crearBuscadorProductos()`

### 5.1 HTML mínimo

```html
<div style="position: relative;">
  <input type="text" id="buscador" class="campo-formulario"
         placeholder="Escribe el nombre o el código (usa ↑ ↓ y Enter para elegir)">
  <div id="resultados" style="display:none; position:absolute; top:100%; left:0; right:0;
                              background:#fff; z-index:100; margin-top:4px;"></div>
</div>

<script src="/static/js/buscador_productos.js"></script>
```

El contenedor debe estar **posicionado** (`position: absolute` dentro de un padre `relative`) para flotar sobre el resto. El script le agrega la clase `pos-resultados`.

### 5.2 Uso

```js
crearBuscadorProductos({
    campo: document.getElementById('buscador'),
    contenedor: document.getElementById('resultados'),
    url: '/almacen/productos/buscar-json/',
    enterDirecto: true,
    mostrarPrecio: false,
    textoSinResultados: 'No hay productos que coincidan con',
    alElegir: function (producto) {
        console.log('Elegido:', producto.id, producto.nombre);
    },
});
```

| Opción | Tipo | Por defecto | Qué hace |
|---|---|---|---|
| `campo` | elemento `<input>` | — | Donde se escribe. |
| `contenedor` | elemento `<div>` | — | Donde se dibuja la lista. |
| `url` | texto | — | Endpoint; se le agrega `?q=` (o `&q=` si ya tiene `?`). |
| `alElegir` | función | — | Se llama con el producto elegido (clic, Enter o lector). |
| `enterDirecto` | booleano | `false` | Con Enter, si hay **código exacto** o **un solo resultado**, lo elige sin mostrar la lista. Ideal para lectores de código de barras. |
| `mostrarPrecio` | booleano | `false` | Muestra `precio_venta` a la derecha. |
| `textoSinResultados` | texto | "No hay productos que coincidan con" | Mensaje cuando no hay coincidencias. |

Devuelve `{ buscar(texto), cerrar() }` por si necesitas abrir o cerrar la lista desde tu código.

### 5.3 Comportamiento

| Acción | Resultado |
|---|---|
| Escribir | Espera 120 ms sin teclear y busca. Si ese texto ya se buscó, muestra la lista al instante. |
| Clic en el campo | Muestra resultados del texto actual (o todos, si está vacío). |
| ↓ / ↑ | Mueve el resaltado (da la vuelta al llegar al final). |
| Enter con un resultado resaltado | Elige ese resultado. |
| Enter sin resaltado (`enterDirecto`) | Código exacto o único resultado → lo elige. Si no, abre la lista con el primero resaltado. |
| Esc | Cierra la lista. |
| Pasar el mouse | Resalta el resultado. |
| Clic en un resultado | Lo elige (usa `mousedown` para ganarle al `blur` del campo). |
| Salir del campo | Cierra la lista a los 150 ms. |

Si existe la función global `flashScanner(color)` (del lector por cámara), se llama en verde al acertar y en rojo si el Enter no encontró un único producto.

### 5.4 Cómo evita los resultados desordenados

Se combinan tres protecciones:

1. **Cancelación:** cada búsqueda nueva aborta la anterior con `AbortController`.
2. **Comprobación final:** antes de dibujar, verifica que el campo **todavía** tenga el mismo texto; si no, descarta la respuesta.
3. **Caché por texto:** las respuestas se guardan en `cache[texto]`, así borrar y volver a escribir no consulta al servidor.

```js
function buscar(termino) {
    obtenerResultados(termino).then(function (resultados) {
        if (resultados === null || campo.value.trim() !== termino) return; // respuesta vieja
        mostrar(termino, resultados);
    });
}
```

> El caché dura mientras la página esté abierta. Si en tu proyecto el stock cambia mucho sin recargar la página, vacía el caché después de cada venta o guarda solo unos segundos.

### 5.5 Seguridad y accesibilidad

- Todo texto del servidor pasa por `escaparHtml()` antes de insertarse; un nombre de producto no puede inyectar HTML ni scripts.
- El resaltado (`<mark>`) se aplica **después** de escapar, sobre texto seguro.
- Roles ARIA: el campo es `combobox`, la lista `listbox`, cada resultado `option` con `aria-selected`.
- `autocomplete="off"` evita que el navegador tape la lista con sus sugerencias.

---

## 6. Estilos

Clases usadas (están en `static/css/componentes.css`):

| Clase | Elemento |
|---|---|
| `.pos-resultados` | Contenedor de la lista (borde, sombra, scroll). |
| `.pos-resultados__item` | Cada resultado (fila con foto, texto y precio). |
| `.pos-resultados__item--activo` | Resultado resaltado con el teclado o el mouse. |
| `.pos-resultados__imagen` / `--vacia` | Miniatura de 40×40 / ícono sin foto. |
| `.pos-resultados__texto` | Bloque de nombre y detalle. |
| `.pos-resultados__nombre` / `__meta` | Nombre / línea "código · categoría · stock". |
| `.pos-resultados__precio` | Precio a la derecha. |
| `.pos-resultados__vacio` | Mensaje "no hay resultados". |
| `mark` (dentro del nombre/meta) | Letras que coinciden: negrita y subrayado de color. |

Estilos mínimos para otro proyecto:

```css
.pos-resultados { border: 1px solid #e4e7ec; border-radius: 6px; box-shadow: 0 12px 32px rgba(16,24,40,.14); max-height: 340px; overflow-y: auto; }
.pos-resultados__item { display: flex; align-items: center; gap: 10px; padding: 9px 16px; border-bottom: 1px solid #e4e7ec; cursor: pointer; }
.pos-resultados__item--activo, .pos-resultados__item:hover { background: #eef2f7; box-shadow: inset 3px 0 0 #10243e; }
.pos-resultados__imagen { width: 40px; height: 40px; object-fit: cover; border-radius: 6px; flex-shrink: 0; }
.pos-resultados__texto { flex-grow: 1; min-width: 0; }
.pos-resultados__nombre { font-weight: 600; }
.pos-resultados__meta { font-size: 12.5px; color: #475467; }
.pos-resultados__precio { font-weight: 600; white-space: nowrap; }
.pos-resultados__vacio { padding: 14px 16px; color: #475467; }
.pos-resultados mark { background: none; color: inherit; font-weight: 800; text-decoration: underline; text-underline-offset: 3px; }
```

---

## 7. Llevarlo a otro proyecto (pasos)

1. **Backend:** copia `buscar_productos()` y ajusta los nombres de campos a tu modelo.
2. **Endpoint:** crea una vista que reciba `?q=`, llame a la función y responda el JSON de la sección 4. Protégela con login si los datos son privados.
3. **Frontend:** copia `static/js/buscador_productos.js` (no depende de librerías).
4. **HTML:** agrega el `<input>` y el `<div>` contenedor (sección 5.1).
5. **Inicializa:** llama a `crearBuscadorProductos({...})` con tu `alElegir`.
6. **Estilos:** copia las clases de la sección 6 o adáptalas a tu diseño.
7. **Prueba** con la lista de la sección 9.

**No es solo para productos:** sirve para clientes, proveedores, etc. Solo cambia los campos de la función de búsqueda y devuelve objetos con `id`, `codigo` y `nombre` (puedes poner el DNI o RUC en `codigo`).

---

## 8. Mejoras posibles

| Mejora | Cuándo conviene | Cómo |
|---|---|---|
| Ignorar tildes (`azucar` → *Azúcar*) | Usuarios que escriben sin tildes | PostgreSQL: extensión `unaccent` y lookup `nombre__unaccent__icontains`. O guarda un campo `nombre_busqueda` normalizado. |
| Tolerar errores de tipeo (`carme` → *Carne*) | Catálogos grandes | PostgreSQL `pg_trgm` + `TrigramSimilarity`. |
| Catálogos muy grandes (100 000+) | Búsquedas lentas | Índices en `codigo` y `nombre` (o índices trigram), o un motor como Meilisearch. |
| Guardar resultados en el servidor | Mucho tráfico | Caché corta (30–60 s) por texto con `django.core.cache`. |
| "Lo más vendido primero" | Empates frecuentes | Agregar un tercer criterio de orden: `-unidades_vendidas`. |

---

## 9. Lista de pruebas

- [ ] Escribir `car` muestra *Carne* antes que *Azúcar*.
- [ ] Escribir dos palabras (`carne res`) encuentra el producto.
- [ ] Escribir muy rápido y borrar: la lista final corresponde al texto final.
- [ ] Borrar y volver a escribir lo mismo: la lista aparece al instante (caché).
- [ ] ↓ ↑ mueven el resaltado y Enter elige el resaltado.
- [ ] Código exacto + Enter (o lector de barras) elige el producto sin abrir la lista.
- [ ] Esc cierra la lista; salir del campo también.
- [ ] Un producto con `<b>` en el nombre se muestra como texto, no como HTML.
- [ ] Sin resultados: aparece el mensaje "No hay productos que coincidan con…".
- [ ] Sin conexión: aparece "No se pudo buscar. Revisa tu conexión."
